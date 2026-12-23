"""Hito 5: al confirmar un evento en plena patrulla, acercarse, mirarlo de frente y seguir la ruta.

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
        self._attended: list[tuple[str, Point]] = []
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
        if (len(self._attended) >= react.max_stops or state.waypoint >= len(self._path)
                or state.battery_percent <= self._route.limits.battery_return_percent + BATTERY_RESERVE_PERCENT):
            return None
        drone = self._position()
        options = []
        for event in self._events:
            position = event.position
            if event.label not in react.labels or self._is_attended(event.label, position):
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
        label, target = event.label, event.position
        log.info("Inspeccionando %s en [%.1f, %.1f]", label, *target)
        arrived = await self._drone.go_to(view.point, self._route.altitude_m, view.yaw_deg)
        start, first_frame = time.time(), self._feed.frames
        end = time.monotonic() + self._route.react.observe_s
        while self._drone.in_control and time.monotonic() < end:
            await self._drone.hold(0.2)
            self.update()
        frames = self._feed.frames - first_frame

        # De cerca y parado, la posición es mejor que la que motivó la parada: queda la nueva.
        found = min((e for e in self._events if e.label == label),
                    key=lambda e: math.dist(e.position, target), default=None)
        seen = 0
        if found and math.dist(found.position, target) <= SAME_OBJECT_M:
            seen = sum(o.time_s >= start for o in found.observations)
            target = found.position
        self._attended.append((label, target))
        confirmed = self._drone.in_control and frames > 0 and seen >= CONFIRMED_RATIO * frames
        log.info("%s %s: visto en %d de %d imágenes", label, "confirmado" if confirmed else "SIN confirmar",
                 seen, frames)
        with self._output.open("a", encoding="utf-8") as file:
            file.write(json.dumps({
                "observe_start_s": round(start, 3), "observe_end_s": round(time.time(), 3),
                "label": label, "north_m": round(target[0], 2), "east_m": round(target[1], 2),
                "arrived": arrived, "frames": frames, "seen": seen, "confirmed": confirmed,
            }) + "\n")

    def _is_attended(self, label: str, position: Point) -> bool:
        return any(label == l and math.dist(position, p) <= SAME_OBJECT_M for l, p in self._attended)

    def _position(self) -> Point:
        return to_offset(self._home, (self._drone.state.latitude_deg, self._drone.state.longitude_deg))
