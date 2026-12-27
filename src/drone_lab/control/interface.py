"""Contrato entre las misiones y el dron.

Las misiones dependen de `Drone`, nunca de MAVSDK. Por eso más adelante se podrá
añadir una implementación con ROS 2, o exponer estas mismas órdenes por MCP, sin
tocar las misiones.
"""

from dataclasses import dataclass
from collections.abc import Callable
from typing import Protocol

from .geo import Point
from .route import Limits


class DroneError(RuntimeError):
    """El dron no hizo lo que se le pidió, o se perdió la comunicación."""


@dataclass
class DroneState:
    """Última telemetría conocida. `None` significa "aún no recibido"."""

    latitude_deg: float | None = None
    longitude_deg: float | None = None
    relative_altitude_m: float | None = None  # respecto al punto de despegue
    north_m_s: float | None = None
    east_m_s: float | None = None
    down_m_s: float | None = None             # positivo = bajando
    yaw_deg: float | None = None
    pitch_deg: float | None = None            # cabeceo; positivo = morro arriba
    roll_deg: float | None = None             # alabeo; positivo = inclinado a la derecha
    battery_percent: float | None = None      # 0-100
    flight_mode: str | None = None
    landed_state: str | None = None
    armed: bool | None = None
    waypoint: int | None = None               # puntos de la ruta ya alcanzados
    ready_to_fly: bool = False


class Drone(Protocol):
    state: DroneState

    @property
    def in_control(self) -> bool: ...
    async def connect(self) -> None: ...
    async def wait_ready(self) -> None: ...
    async def takeoff(self, altitude_m: float) -> None: ...
    async def apply_limits(self, limits: Limits) -> None: ...
    async def hold(self, seconds: float) -> None: ...
    async def upload_route(
        self, points: list[Point], altitude_m: float, speed_m_s: float, hold_s: float) -> None: ...
    async def start_route(self) -> None: ...
    async def wait_route_end(
        self, timeout_s: float, interrupt: Callable[[], bool] | None = None) -> bool | None: ...
    async def go_to(self, point: Point, altitude_m: float, yaw_deg: float,
                    interrupt: Callable[[], bool] | None = None) -> bool: ...
    async def track(self, point: Point, altitude_m: float, yaw_deg: float) -> bool: ...
    async def stop_tracking(self) -> None: ...
    async def resume_route(self) -> None: ...
    async def return_home(self) -> None: ...
    async def land(self) -> None: ...
    async def close(self) -> None: ...
