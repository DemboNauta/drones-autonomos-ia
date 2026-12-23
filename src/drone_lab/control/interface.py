"""Contrato entre las misiones y el dron.

Las misiones dependen de `Drone`, nunca de MAVSDK. Por eso más adelante se podrá
añadir una implementación con ROS 2, o exponer estas mismas órdenes por MCP, sin
tocar las misiones.
"""

from dataclasses import dataclass
from typing import Protocol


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
    battery_percent: float | None = None      # 0-100
    flight_mode: str | None = None
    landed_state: str | None = None
    armed: bool | None = None
    ready_to_fly: bool = False


class Drone(Protocol):
    state: DroneState

    async def connect(self) -> None: ...
    async def wait_ready(self) -> None: ...
    async def takeoff(self, altitude_m: float) -> None: ...
    async def land(self) -> None: ...
    async def close(self) -> None: ...
