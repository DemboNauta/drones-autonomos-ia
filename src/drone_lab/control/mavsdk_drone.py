"""Implementación de `Drone` sobre MAVSDK, que habla MAVLink con PX4."""

import asyncio
import logging
import math
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from mavsdk_grpc import System
from mavsdk_grpc.action import ActionError
from mavsdk_grpc.geofence import FenceType, GeofenceData, GeofenceError, Polygon
from mavsdk_grpc.geofence import Point as FencePoint
from mavsdk_grpc.mission import MissionError, MissionItem, MissionPlan
from mavsdk_grpc.offboard import OffboardError, PositionGlobalYaw
from mavsdk_grpc.param import ParamError

from .geo import Point, to_latlon, to_offset
from .interface import DroneError, DroneState
from .route import Limits

log = logging.getLogger(__name__)

# Sin posición nueva durante este tiempo damos el enlace por perdido.
LINK_TIMEOUT_S = 3.0

# PX4 relee sus parámetros como mucho una vez por segundo. Si se despega antes, usa los viejos.
PARAMS_SETTLE_S = 1.5

# Modos en los que PX4 ya está llevando el dron al suelo.
GOING_DOWN = ("RETURN_TO_LAUNCH", "LAND")

# Modos en los que este programa puede dar órdenes. En cualquier otro manda PX4 o un piloto.
OURS = ("MISSION", "HOLD", "OFFBOARD")


@contextmanager
def _sigint_blocked_for_children() -> Iterator[None]:
    """Los procesos creados aquí dentro no reciben Ctrl+C.

    Ctrl+C llega a todos los procesos de la terminal, también a `mavsdk_server`, el
    ayudante que lanza MAVSDK. Si muriese, no quedaría nadie para mandar aterrizar.
    Un hijo hereda la máscara de señales de su padre: la bloqueamos mientras nace.
    Si se pulsa Ctrl+C durante este tramo, Python lo recibe al salir de él.
    """
    previous = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGINT})
    try:
        yield
    finally:
        signal.pthread_sigmask(signal.SIG_SETMASK, previous)


class MavsdkDrone:
    def __init__(self, address: str = "udpin://0.0.0.0:14540") -> None:
        # udpin = esperamos a que PX4 nos hable; él envía a este puerto.
        self._address = address
        self._system = System()
        self._tasks: list[asyncio.Task] = []
        self._last_position_at: float | None = None
        self._home: Point | None = None  # latitud, longitud
        self._home_amsl_m = 0.0          # altura de casa sobre el nivel del mar
        self._route: list[Point] = []
        self._route_active = False
        self._at_last_point = False
        self._tracking = False
        self.state = DroneState()

    async def connect(self, timeout_s: float = 30) -> None:
        try:
            async with asyncio.timeout(timeout_s):
                with _sigint_blocked_for_children():
                    await self._system.connect(system_address=self._address)
                async for connection in self._system.core.connection_state():
                    if connection.is_connected:
                        break
        except TimeoutError:
            raise DroneError(f"PX4 no responde en {self._address} tras {timeout_s:.0f} s") from None
        # Una tarea por flujo de telemetría; todas escriben en self.state.
        self._tasks = [
            asyncio.create_task(stream())
            for stream in (
                self._watch_position, self._watch_velocity, self._watch_heading,
                self._watch_attitude,
                self._watch_battery, self._watch_mode, self._watch_landed,
                self._watch_armed, self._watch_health, self._watch_mission, self._watch_messages,
            )
        ]
        log.info("Conectado a PX4")

    async def wait_ready(self, timeout_s: float = 60) -> None:
        # PX4 no deja armar hasta que GPS, sensores y estimador convergen.
        await self._wait_for(
            lambda s: s.armed is not None and (s.armed or s.ready_to_fly),
            timeout_s, "listo para volar",
        )
        if self.state.armed:
            raise DroneError("El dron ya está armado: otro programa lo controla o quedó en el aire")
        self._home = (self.state.latitude_deg, self.state.longitude_deg)
        log.info("Sensores y posición listos")

    async def apply_limits(self, limits: Limits) -> None:
        """Entrega los límites a PX4, que los hace cumplir aunque este programa muera."""
        integers = {
            "GF_ACTION": 3,        # al salir de la geovalla: volver a casa (por defecto solo se detiene)
            "COM_LOW_BAT_ACT": 3,  # batería crítica: volver; emergencia: aterrizar
            "NAV_DLL_ACT": 2,      # sin enlace: volver
            "COM_OBL_RC_ACT": 3,   # en Offboard y sin consignas (programa muerto): volver
        }
        floats = {
            "GF_MAX_VER_DIST": limits.max_altitude_m,
            "RTL_RETURN_ALT": limits.return_altitude_m,
            "BAT_LOW_THR": (limits.battery_return_percent + 10) / 100,  # solo avisa
            "BAT_CRIT_THR": limits.battery_return_percent / 100,
            "BAT_EMERGEN_THR": limits.battery_land_percent / 100,
        }
        fence = Polygon([FencePoint(*to_latlon(self._home, p)) for p in limits.fence], FenceType.INCLUSION)
        try:
            for name, value in integers.items():
                await self._system.param.set_param_int(name, value)
            for name, value in floats.items():
                await self._system.param.set_param_float(name, value)
            # Releer: un límite que creemos puesto y no lo está es peor que no tenerlo.
            for name, value in integers.items():
                self._check_param(name, value, await self._system.param.get_param_int(name))
            for name, value in floats.items():
                self._check_param(name, value, await self._system.param.get_param_float(name))
            await self._system.geofence.upload_geofence(GeofenceData([fence], []))
        except (ParamError, GeofenceError) as error:
            raise DroneError(f"PX4 no aceptó los límites: {error}") from error
        log.info("Límites activos: geovalla de %d lados, techo %.0f m, volver con %.0f %% de batería",
                 len(limits.fence), limits.max_altitude_m, limits.battery_return_percent)

    @staticmethod
    def _check_param(name: str, wanted: float, actual: float) -> None:
        if abs(wanted - actual) > 1e-3:
            raise DroneError(f"{name} vale {actual}, se pidió {wanted}")

    async def takeoff(self, altitude_m: float, timeout_s: float = 45) -> None:
        try:
            await self._system.action.set_takeoff_altitude(altitude_m)
            await asyncio.sleep(PARAMS_SETTLE_S)
            await self._system.action.arm()
            log.info("Motores armados; despegando a %.1f m", altitude_m)
            await self._system.action.takeoff()
        except ActionError as error:
            raise DroneError(f"PX4 rechazó el despegue: {error}") from error
        # La orden vuelve al ser aceptada, no al completarse: hay que comprobarlo.
        await self._wait_for(
            lambda s: s.relative_altitude_m is not None
            and s.relative_altitude_m >= altitude_m - 0.5,
            timeout_s, f"altura de {altitude_m:.1f} m",
        )
        log.info("Altura alcanzada: %.1f m", self.state.relative_altitude_m)

    async def upload_route(
        self, points: list[Point], altitude_m: float, speed_m_s: float, hold_s: float
    ) -> None:
        """Sube la ruta en tierra: PX4 la valida mientras despega, y si es mala no se arma."""
        nan = float("nan")  # "sin preferencia" en MAVSDK
        items = [
            MissionItem(
                *to_latlon(self._home, point), altitude_m, speed_m_s,
                False,  # se detiene en cada punto en vez de recortar la esquina
                nan, nan, MissionItem.CameraAction.NONE, hold_s, nan,
                1.0,    # radio en metros para dar el punto por alcanzado
                nan, nan, MissionItem.VehicleAction.NONE,
            )
            for point in points
        ]
        self._route = points
        try:
            await self._system.mission.set_return_to_launch_after_mission(True)
            await self._system.mission.upload_mission(MissionPlan(items))
        except MissionError as error:
            raise DroneError(f"PX4 rechazó la ruta: {error}") from error

    async def start_route(self) -> None:
        """Inicia la ruta subida. A partir de aquí la vuela PX4, no este programa."""
        try:
            self.state.waypoint = 0
            self._route_active = True
            self._at_last_point = False
            await self._system.mission.start_mission()
        except MissionError as error:
            raise DroneError(f"PX4 no inició la ruta: {error}") from error

    @property
    def in_control(self) -> bool:
        return self.state.armed is True and self.state.flight_mode in OURS

    async def go_to(self, point: Point, altitude_m: float, yaw_deg: float,
                    interrupt: Callable[[], bool] | None = None, timeout_s: float = 20) -> bool:
        """Deja la ruta en pausa, va a un punto y se queda mirando a `yaw_deg`. True si llegó.

        Si `interrupt` dice que sí a medio camino, devuelve False para que se le dé otro destino.
        """
        if not self.in_control:
            return False
        try:
            # Esta orden pide la altura sobre el nivel del mar, no sobre el despegue.
            await self._system.action.goto_location(
                *to_latlon(self._home, point), self._home_amsl_m + altitude_m, yaw_deg)
        except ActionError as error:
            raise DroneError(f"PX4 rechazó ir a [{point[0]:.1f}, {point[1]:.1f}]: {error}") from error

        def arrived(s: DroneState) -> bool:
            here = to_offset(self._home, (s.latitude_deg, s.longitude_deg))
            turn = (s.yaw_deg - yaw_deg + 180) % 360 - 180
            return (s.flight_mode == "HOLD" and math.dist(here, point) < 1 and abs(turn) < 5
                    and math.hypot(s.north_m_s, s.east_m_s) < 0.5)

        end = time.monotonic() + timeout_s
        # No llegar a tiempo (viento, por ejemplo) no es motivo para abortar la misión.
        await self._wait_for(lambda s: arrived(s) or not self.in_control or time.monotonic() > end
                             or (interrupt is not None and interrupt()),
                             timeout_s + 5, "llegada al punto")
        return self.in_control and arrived(self.state)

    async def track(self, point: Point, altitude_m: float, yaw_deg: float) -> bool:
        """Consigna de seguimiento: llamar varias veces por segundo. False si ya no mandamos.

        Usa el modo Offboard. MAVSDK repite la última consigna aunque dejemos de llamar, así que se
        manda una posición y no una velocidad: si este programa se atasca, el dron se queda en ese
        punto en vez de seguir avanzando.
        """
        if not self.in_control or (self._tracking and self.state.flight_mode != "OFFBOARD"):
            return False
        offboard = self._system.offboard
        try:
            await offboard.set_position_global(PositionGlobalYaw(
                *to_latlon(self._home, point), altitude_m, yaw_deg, PositionGlobalYaw.AltitudeType.REL_HOME))
            if not self._tracking:
                await offboard.start()  # PX4 solo lo acepta si ya hay una consigna
                await self._wait_for(lambda s: s.flight_mode not in ("HOLD", "MISSION"), 5, "modo Offboard")
                self._tracking = True
        except OffboardError as error:
            raise DroneError(f"PX4 rechazó el seguimiento: {error}") from error
        return self.state.flight_mode == "OFFBOARD"

    async def stop_tracking(self) -> None:
        """Se queda quieto donde esté. Si PX4 ya había tomado el control, no manda nada."""
        self._tracking = False
        if self.state.flight_mode != "OFFBOARD":
            return
        try:
            await self._system.offboard.stop()
        except OffboardError as error:
            raise DroneError(f"PX4 no salió de Offboard: {error}") from error
        await self._wait_for(lambda s: s.flight_mode != "OFFBOARD", 5, "fin del seguimiento")

    async def resume_route(self) -> None:
        """Continúa hacia el punto que tocaba. Si PX4 tomó el control entretanto, no hace nada."""
        if not self.in_control:
            return
        try:
            await self._system.mission.start_mission()
        except MissionError as error:
            raise DroneError(f"PX4 no reanudó la ruta: {error}") from error
        await self._wait_for(lambda s: s.flight_mode != "HOLD", 5, "reanudar la ruta")
        log.info("Ruta reanudada hacia el punto %d", self.state.waypoint + 1)

    async def wait_route_end(
        self, timeout_s: float, interrupt: Callable[[], bool] | None = None
    ) -> bool | None:
        """True si recorrió todos los puntos; False si PX4 la cortó por seguridad.

        Con `interrupt`, devuelve None en cuanto esa función diga que hay algo que hacer antes.
        """
        def ended(s: DroneState) -> bool:
            self._at_last_point = self._at_last_point or self._stopped_at_last_point(s)
            return s.waypoint >= len(self._route) or s.flight_mode in GOING_DOWN or s.armed is False

        interrupted = False

        def finished(s: DroneState) -> bool:
            nonlocal interrupted
            if ended(s):
                return True
            interrupted = interrupt is not None and interrupt()
            return interrupted

        await self._wait_for(finished, timeout_s, "fin de la ruta")
        if interrupted:
            return None
        self._route_active = False
        if self._at_last_point:
            self.state.waypoint = len(self._route)
        completed = self.state.waypoint >= len(self._route)
        if not completed:
            log.warning("PX4 cortó la ruta en el punto %d de %d (modo %s, batería %.0f %%)",
                        self.state.waypoint, len(self._route), self.state.flight_mode,
                        self.state.battery_percent)
        return completed

    def _stopped_at_last_point(self, s: DroneState) -> bool:
        """Solo le falta el último punto, y está parado encima.

        El contador de PX4 no basta: al acabar vuelve a casa solo, y ese cambio de modo puede llegar
        antes que el aviso del último punto. Parecería que cortó la ruta por seguridad.
        """
        if s.flight_mode != "MISSION" or s.waypoint != len(self._route) - 1:
            return False
        here = to_offset(self._home, (s.latitude_deg, s.longitude_deg))
        return math.dist(here, self._route[-1]) < 1 and math.hypot(s.north_m_s, s.east_m_s) < 0.5

    async def return_home(self, timeout_s: float = 120) -> None:
        self._route_active = False
        # Si PX4 ya baja por su cuenta, no se le discute: podría ser batería de emergencia.
        if self.state.flight_mode not in GOING_DOWN:
            try:
                await self._system.action.return_to_launch()
            except ActionError as error:
                raise DroneError(f"PX4 rechazó volver a casa: {error}") from error
        log.info("Volviendo a casa")
        await self._wait_landed(timeout_s)

    async def land(self, timeout_s: float = 60) -> None:
        try:
            await self._system.action.land()
        except ActionError as error:
            raise DroneError(f"PX4 rechazó el aterrizaje: {error}") from error
        log.info("Aterrizando")
        await self._wait_landed(timeout_s)

    async def _wait_landed(self, timeout_s: float) -> None:
        # PX4 desarma solo cuando detecta el suelo: es la prueba de que terminó.
        await self._wait_for(
            lambda s: s.landed_state == "ON_GROUND" and s.armed is False,
            timeout_s, "en tierra y desarmado",
        )
        log.info("En tierra y desarmado")

    async def hold(self, seconds: float) -> None:
        """Se mantiene en el sitio (PX4 pasa a HOLD tras despegar) vigilando el enlace."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self._check_link()
            await asyncio.sleep(0.1)

    async def close(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    async def _wait_for(
        self, condition: Callable[[DroneState], bool], timeout_s: float, what: str
    ) -> None:
        end = time.monotonic() + timeout_s
        while not condition(self.state):
            if time.monotonic() > end:
                raise DroneError(f"Tiempo agotado ({timeout_s:.0f} s) esperando: {what}. {self.state}")
            self._check_link()
            await asyncio.sleep(0.1)

    def _check_link(self) -> None:
        # Una tarea de telemetría caída dejaría el estado congelado en silencio.
        for task in self._tasks:
            if task.done() and not task.cancelled():
                raise DroneError("Se cortó un flujo de telemetría") from task.exception()
        if self._last_position_at is None:
            return  # recién conectados; de esto ya se ocupan los timeouts
        silence = time.monotonic() - self._last_position_at
        if silence > LINK_TIMEOUT_S:
            raise DroneError(f"Enlace perdido: {silence:.1f} s sin recibir posición")

    # --- Flujos de telemetría ---

    async def _watch_position(self) -> None:
        async for p in self._system.telemetry.position():
            self.state.latitude_deg = p.latitude_deg
            self.state.longitude_deg = p.longitude_deg
            self.state.relative_altitude_m = p.relative_altitude_m
            self._home_amsl_m = p.absolute_altitude_m - p.relative_altitude_m
            self._last_position_at = time.monotonic()

    async def _watch_velocity(self) -> None:
        async for v in self._system.telemetry.velocity_ned():
            self.state.north_m_s, self.state.east_m_s, self.state.down_m_s = (
                v.north_m_s, v.east_m_s, v.down_m_s)

    async def _watch_heading(self) -> None:
        async for h in self._system.telemetry.heading():
            self.state.yaw_deg = h.heading_deg

    async def _watch_attitude(self) -> None:
        async for a in self._system.telemetry.attitude_euler():
            self.state.pitch_deg, self.state.roll_deg = a.pitch_deg, a.roll_deg

    async def _watch_battery(self) -> None:
        async for b in self._system.telemetry.battery():
            self.state.battery_percent = b.remaining_percent

    async def _watch_mode(self) -> None:
        async for mode in self._system.telemetry.flight_mode():
            self.state.flight_mode = mode.name

    async def _watch_landed(self) -> None:
        async for landed in self._system.telemetry.landed_state():
            self.state.landed_state = landed.name

    async def _watch_armed(self) -> None:
        async for armed in self._system.telemetry.armed():
            self.state.armed = armed

    async def _watch_mission(self) -> None:
        async for progress in self._system.mission.mission_progress():
            # Solo cuenta durante la ruta. Tras un aterrizaje de emergencia PX4 la da por
            # terminada, y MAVSDK pasaría a decir que se alcanzaron todos los puntos.
            if self._route_active:
                self.state.waypoint = progress.current

    async def _watch_messages(self) -> None:
        # Los avisos de PX4 explican por qué actúa: "geofence violation", "battery critical"...
        async for message in self._system.telemetry.status_text():
            log.info("PX4 dice [%s]: %s", message.type.name, message.text.strip())

    async def _watch_health(self) -> None:
        async for h in self._system.telemetry.health():
            self.state.ready_to_fly = (
                h.is_global_position_ok and h.is_home_position_ok and h.is_armable)
