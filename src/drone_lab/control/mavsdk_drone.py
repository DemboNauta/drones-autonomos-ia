"""Implementación de `Drone` sobre MAVSDK, que habla MAVLink con PX4."""

import asyncio
import logging
import signal
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from mavsdk_grpc import System
from mavsdk_grpc.action import ActionError

from .interface import DroneError, DroneState

log = logging.getLogger(__name__)

# Sin posición nueva durante este tiempo damos el enlace por perdido.
LINK_TIMEOUT_S = 3.0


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
                self._watch_battery, self._watch_mode, self._watch_landed,
                self._watch_armed, self._watch_health,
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
        log.info("Sensores y posición listos")

    async def takeoff(self, altitude_m: float, timeout_s: float = 45) -> None:
        try:
            await self._system.action.set_takeoff_altitude(altitude_m)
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

    async def land(self, timeout_s: float = 60) -> None:
        try:
            await self._system.action.land()
        except ActionError as error:
            raise DroneError(f"PX4 rechazó el aterrizaje: {error}") from error
        log.info("Aterrizando")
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
            self._last_position_at = time.monotonic()

    async def _watch_velocity(self) -> None:
        async for v in self._system.telemetry.velocity_ned():
            self.state.north_m_s, self.state.east_m_s, self.state.down_m_s = (
                v.north_m_s, v.east_m_s, v.down_m_s)

    async def _watch_heading(self) -> None:
        async for h in self._system.telemetry.heading():
            self.state.yaw_deg = h.heading_deg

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

    async def _watch_health(self) -> None:
        async for h in self._system.telemetry.health():
            self.state.ready_to_fly = (
                h.is_global_position_ok and h.is_home_position_ok and h.is_armable)
