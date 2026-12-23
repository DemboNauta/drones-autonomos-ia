"""De detecciones sueltas a eventos, imagen a imagen. Lo usan el parte (en tierra) y la reacción (en vuelo)."""

import math
from datetime import datetime

from drone_lab.control.geo import Point, to_offset
from drone_lab.control.telemetry_log import TelemetryTrack

from .geolocate import locate
from .tracker import Event, EventTracker, Observation

# Al despegar, el rumbo sale solo de la brújula, y en este simulador falla 6 o 7 grados: a 20 m, más de
# 2 m de error. Al avanzar, PX4 lo corrige comparándolo con el GPS. Hasta entonces no se sitúa nada.
HEADING_SETTLED_M = 5.0


def seconds(time_utc: str) -> float:
    return datetime.fromisoformat(time_utc).timestamp()


class EventFinder:
    """Cruza cada imagen con la posición del dron en ese instante."""

    def __init__(self, telemetry: TelemetryTrack, home: Point) -> None:
        self._telemetry = telemetry
        self._home = home
        self._tracker = EventTracker()
        self._heading_ok = False
        self.unlocated = 0  # detecciones descartadas por no poder situarlas con garantías

    def add(self, line: dict) -> None:
        pose = self._telemetry.pose_at(line["time_utc"])
        if pose:
            drone = to_offset(self._home, (pose["latitude_deg"], pose["longitude_deg"]))
            self._heading_ok = self._heading_ok or math.hypot(*drone) > HEADING_SETTLED_M
        seen = []
        for d in line["detections"]:
            position = locate(d["label"], d["box"], pose, self._home) if pose and self._heading_ok else None
            if position is None:
                self.unlocated += 1
                continue
            seen.append((d["label"], Observation(
                line["time_utc"], seconds(line["time_utc"]), position, math.dist(drone, position),
                d["confidence"], tuple(d["box"]), line["image"])))
        self._tracker.add(seen)

    @property
    def events(self) -> list[Event]:
        return self._tracker.events
