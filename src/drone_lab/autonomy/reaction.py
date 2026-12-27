"""Al confirmar un evento en plena patrulla, acercarse, mirarlo de frente y seguir la ruta (hito 5).

Si lo que hay delante se mueve, además lo sigue un rato (hito 6).

Quién manda: PX4 siempre puede cortar (batería, geovalla, enlace, o un piloto). Aquí se comprueba el
modo antes de cada orden y, si PX4 ha tomado el control, no se le manda nada más.
"""

import json
import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path

from drone_lab.control.geo import Point, to_offset
from drone_lab.control.interface import Drone
from drone_lab.control.route import Route, leg_is_safe
from drone_lab.control.telemetry_log import TelemetryTrack
from drone_lab.events.finder import EventFinder, seconds
from drone_lab.events.geolocate import centered_distance_m
from drone_lab.events.tracker import SAME_OBJECT_M, Event
from drone_lab.perception.feed import DetectionFeed

log = logging.getLogger(__name__)

FEED_TIMEOUT_S = 3.0
# Reserva sobre el umbral de retorno. PX4 informa de su modo una vez por segundo: sin margen, una orden
# nuestra podría salir justo después de que decida volver, y se la anularía.
BATTERY_RESERVE_PERCENT = 10
CONFIRMED_RATIO = 0.5  # parado delante, debe verse al menos en la mitad de las imágenes

REPLAN_M, REPLAN_DEG = 2.0, 8.0  # cuánto debe cambiar el punto de vista para corregirlo de camino
APPROACH_S = 30.0                # como mucho, para no perseguir sin fin antes de observar
FRESH_S = 0.7                    # visto hace menos: sigue en la imagen
WALK_M_S = 2.0                   # para buscar a quien se perdió de vista: algo más que ir andando
MIN_OBSERVE_S = 2.0              # tiempo mínimo para distinguir movimiento de error de medida

MOVING_M_S = 0.5         # más despacio puede ser error de medida
VELOCITY_WINDOW_S = 1.5  # más corta da tirones; más larga reacciona tarde a un giro
LEAD_S = 1.0             # lo que tarda el dron, más o menos, en alcanzar su consigna
LOST_S = 3.0             # sin verlo este tiempo, se deja de seguir
MAX_STEP_M = 5.0         # la velocidad del dron crece con la distancia a la consigna: esto la limita


@dataclass(frozen=True)
class View:
    point: Point      # dónde ponerse
    yaw_deg: float    # hacia dónde mirar


def plan_view(label: str, target: Point, drone: Point, next_waypoint: Point, route: Route) -> View | None:
    """Sitio desde el que el objeto queda centrado en la imagen, o None si no se puede ir ahora.

    Se avanza o retrocede en línea recta respecto al objeto, sin cambiar de altura. Tienen que ser
    seguros los tres tramos posibles: ir, seguir después la ruta y volver directo a casa.
    """
    away = (drone[0] - target[0], drone[1] - target[1])
    distance = math.hypot(*away)
    if distance < 1:
        return None  # justo encima: no hay dirección desde la que mirar
    wanted = centered_distance_m(label, route.altitude_m)
    if abs(distance - wanted) > route.react.max_detour_m:
        return None  # aún lejos; si la ruta se acerca, ya le llegará el turno
    point = (target[0] + away[0] / distance * wanted, target[1] + away[1] / distance * wanted)
    legs = ((drone, point), (point, next_waypoint), (point, (0.0, 0.0)))
    if not all(leg_is_safe(a, b, route.limits.fence) for a, b in legs):
        return None
    return View(point, math.degrees(math.atan2(-away[1], -away[0])) % 360)


def limit_step(start: Point, end: Point, longest_m: float) -> Point:
    """Punto en la misma dirección, pero como mucho a esa distancia."""
    distance = math.dist(start, end)
    ratio = min(1.0, longest_m / distance) if distance else 0.0
    return tuple(a + (b - a) * ratio for a, b in zip(start, end))


@dataclass(frozen=True)
class Attended:
    label: str
    number: int
    position: Point | None  # None si se movía: dónde estaba no sirve para reconocerlo


def _age(event: Event) -> float:
    """Segundos desde que se vio por última vez."""
    return time.time() - event.observations[-1].time_s


class Inspector:
    """Escucha a la percepción, elige qué merece una parada y la ejecuta."""

    def __init__(self, drone: Drone, route: Route, laps: int, feed: DetectionFeed,
                 telemetry: TelemetryTrack, output: Path) -> None:
        self._drone = drone
        self._route = route
        self._path = route.path(laps)
        self._feed = feed
        self._telemetry = telemetry
        self._home = (drone.state.latitude_deg, drone.state.longitude_deg)
        self._finder = EventFinder(telemetry, self._home)
        self._events: list[Event] = []
        self._attended: list[Attended] = []
        self._follows = 0
        self._stops = 0
        self._chain: list[int] = []  # eventos de la parada en curso; el último es el actual
        self._feed_lost = False
        self._output = output
        output.write_text("", encoding="utf-8")  # existe aunque no haya paradas

    def update(self) -> None:
        """Procesa las imágenes recibidas."""
        lost = self._feed.silence_s > FEED_TIMEOUT_S
        if lost and not self._feed_lost:
            log.warning("La percepción no responde: se patrulla a ciegas, sin reaccionar")
        self._feed_lost = lost
        changed = False
        # Cada imagen espera a que haya telemetría posterior: la pose se interpola entre dos muestras.
        while self._feed.pending and seconds(self._feed.pending[0]["time_utc"]) < self._telemetry.last_s:
            line = self._feed.pending.popleft()
            self._finder.add(line)
            changed = changed or bool(line["detections"])
        if changed:
            self._events = self._finder.events

    def next_target(self) -> tuple[Event, View] | None:
        """El evento sin atender más cercano al que se pueda ir ahora mismo."""
        self.update()
        state, react = self._drone.state, self._route.react
        if self._stops >= react.max_stops or state.waypoint >= len(self._path) or not self._battery_ok():
            return None
        drone = self._position()
        options = []
        for event in self._events:
            # Mientras se ve, dónde está ahora; si no, la mejor estimación que quedó.
            position = event.latest if _age(event) < LOST_S else event.position
            if event.label not in react.labels or self._is_attended(event):
                continue
            view = plan_view(event.label, position, drone, self._path[state.waypoint], self._route)
            if view:
                options.append((math.dist(drone, position), event, view))
        if not options:
            return None
        return min(options, key=lambda option: option[0])[1:]

    def should_interrupt(self) -> bool:
        # Se actualiza siempre, para no acumular imágenes; se interrumpe solo una ruta en marcha.
        return self.next_target() is not None and self._drone.state.flight_mode == "MISSION"

    async def inspect_pending(self) -> None:
        """Atiende todos los eventos a mano antes de volver a la ruta."""
        while self._drone.in_control and (target := self.next_target()):
            await self._inspect(*target)

    async def _inspect(self, event: Event, view: View) -> None:
        label, self._chain = event.label, [min(event.numbers)]
        log.info("Inspeccionando %s en [%.1f, %.1f]", label, *event.position)
        arrived = await self._approach(view)
        start, first_frame = time.time(), self._feed.frames
        end = time.monotonic() + self._route.react.observe_s
        while self._drone.in_control and time.monotonic() < end:
            await self._drone.hold(0.2)
            self._reacquire()
            # Si ya está claro que se mueve, cada segundo de espera lo acerca al borde de la imagen.
            if self._is_moving(start):
                break
        observed_until, frames = time.time(), self._feed.frames - first_frame

        # Quieto, de cerca y durante unos segundos: ahora sí se distingue a quien se mueve.
        event = self._target() or event
        seen = sum(o.time_s >= start for o in event.observations)
        confirmed = self._drone.in_control and frames > 0 and seen >= CONFIRMED_RATIO * frames
        moving = confirmed and self._is_moving(start)
        log.info("%s %s: visto en %d de %d imágenes%s", label, "confirmado" if confirmed else "SIN confirmar",
                 seen, frames, ", en movimiento" if moving else "")
        record = {"observe_start_s": round(start, 3), "observe_end_s": round(observed_until, 3),
                  "label": label, "arrived": arrived, "frames": frames, "seen": seen, "confirmed": confirmed,
                  "moving": moving}
        if moving and self._route.react.follow_s > 0 and self._follows < self._route.react.max_follows:
            self._follows += 1
            record["follow"] = await self._follow()
            event = self._target() or event
        north, east = event.latest if moving else event.position
        # Si se movía, los eventos por los que se pasó antes de alcanzarlo eran él mismo. Si está quieto,
        # eran otros objetos, y siguen pendientes.
        numbers = self._chain if moving else self._chain[-1:]
        self._attended += [Attended(label, n, None if moving else (north, east)) for n in numbers]
        self._stops += 1
        record |= {"north_m": round(north, 2), "east_m": round(east, 2)}
        with self._output.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record) + "\n")

    async def _approach(self, view: View) -> bool:
        """Va al punto de vista, y lo corrige por el camino si el objeto ya no está donde estaba."""
        better = view

        def outdated() -> bool:
            nonlocal better
            self._reacquire()
            event = self._target()
            better = event and _age(event) < FRESH_S and plan_view(event.label, event.latest, self._position(),
                                                             self._path[self._drone.state.waypoint], self._route)
            return bool(better) and (
                math.dist(better.point, view.point) > REPLAN_M
                or abs((better.yaw_deg - view.yaw_deg + 180) % 360 - 180) > REPLAN_DEG)

        end = time.monotonic() + APPROACH_S
        while not await self._drone.go_to(view.point, self._route.altitude_m, view.yaw_deg, outdated):
            if not self._drone.in_control or not outdated() or time.monotonic() > end:
                return False
            view = better
        return True

    def _target(self) -> Event | None:
        return next((e for e in self._events if self._chain[-1] in e.numbers), None)

    def _reacquire(self) -> None:
        """Procesa lo recibido y, si el objetivo ya no se ve, busca si es otro evento reciente.

        Al girar, el dron pierde de vista unos segundos a quien camina. Cuando reaparece está a más de
        4 m, y el agrupador, con razón, lo cuenta como nuevo.
        """
        self.update()
        target = self._target()
        if target is None or _age(target) < FRESH_S:
            return
        reach = SAME_OBJECT_M + WALK_M_S * _age(target)
        options = [e for e in self._events if e.label == target.label and _age(e) < FRESH_S
                   and not self._is_attended(e) and math.dist(e.latest, target.latest) <= reach]
        if options:
            self._chain.append(min(min(options, key=lambda e: math.dist(e.latest, target.latest)).numbers))

    def _is_moving(self, since_s: float) -> bool:
        """Solo con el dron parado: en marcha, el error de posición parecería movimiento."""
        event = self._target()
        times = [o.time_s for o in event.observations if o.time_s >= since_s] if event else []
        return bool(times) and times[-1] - times[0] >= MIN_OBSERVE_S \
            and math.hypot(*event.velocity(since_s)) > MOVING_M_S

    async def _follow(self) -> dict:
        """Mantiene al objeto centrado mientras se mueve. Devuelve cómo fue."""
        react, start = self._route.react, time.time()
        log.info("Siguiendo al objeto, %.0f s como mucho", react.follow_s)
        first_frame, point, track = self._feed.frames, self._position(), []
        while True:
            self._reacquire()
            now = time.time()
            event = self._target()
            if event is None or now - event.observations[-1].time_s > LOST_S:
                reason = "perdido"
            elif now - start > react.follow_s:
                reason = "tiempo"
            elif not self._battery_ok():
                reason = "batería"
            else:
                reason = None
            if reason:
                break
            # Lo que se sabe es de hace un instante, y el dron tarda en llegar: se apunta a donde estará.
            velocity = event.velocity(now - VELOCITY_WINDOW_S)
            age = now - event.observations[-1].time_s
            target = tuple(p + v * age for p, v in zip(event.latest, velocity))
            ahead = tuple(p + v * LEAD_S for p, v in zip(target, velocity))
            drone = self._position()
            view = plan_view(event.label, ahead, drone, self._path[self._drone.state.waypoint], self._route)
            if view:
                point = limit_step(drone, view.point, MAX_STEP_M)
            # Sin sitio seguro (junto a la geovalla), espera en el último bueno y solo gira.
            yaw = math.degrees(math.atan2(target[1] - drone[1], target[0] - drone[0])) % 360
            if not await self._drone.track(point, self._route.altitude_m, yaw):
                reason = "PX4 o un piloto tomaron el mando"
                break
            if not track or now - track[-1][0] >= 0.5:
                track.append([round(now, 3), round(target[0], 2), round(target[1], 2)])
            await self._drone.hold(0.1)
        await self._drone.stop_tracking()
        seen = sum(o.time_s >= start for o in event.observations) if event else 0
        log.info("Fin del seguimiento (%s) a los %.0f s", reason, time.time() - start)
        return {"start_s": round(start, 3), "end_s": round(time.time(), 3), "reason": reason,
                "frames": self._feed.frames - first_frame, "seen": seen, "track": track}

    def _battery_ok(self) -> bool:
        """Queda reserva sobre el umbral en el que PX4 decide volver."""
        return self._drone.state.battery_percent > self._route.limits.battery_return_percent + BATTERY_RESERVE_PERCENT

    def _is_attended(self, event: Event) -> bool:
        return any(a.number in event.numbers or (event.label == a.label and a.position is not None
                                                and math.dist(event.position, a.position) <= SAME_OBJECT_M)
                   for a in self._attended)

    def _position(self) -> Point:
        return to_offset(self._home, (self._drone.state.latitude_deg, self._drone.state.longitude_deg))
