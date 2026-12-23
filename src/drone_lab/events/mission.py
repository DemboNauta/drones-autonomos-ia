"""Reúne todo lo que se sabe de una misión terminada: vuelo y eventos."""

import json
import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from drone_lab.control.geo import Point, to_latlon, to_offset
from drone_lab.control.route import Route
from drone_lab.control.telemetry_log import TelemetryTrack

from .geolocate import locate
from .tracker import Event, EventTracker, Observation


# Al despegar, el rumbo sale solo de la brújula, y en este simulador falla 6 o 7 grados: a 20 m, más de
# 2 m de error. Al avanzar, PX4 lo corrige comparándolo con el GPS. Hasta entonces no se sitúa nada.
HEADING_SETTLED_M = 5.0


@dataclass
class Mission:
    name: str
    route: Route
    started_utc: str
    ended_utc: str
    home: Point                # latitud, longitud
    track: list[Point]         # recorrido, en metros desde casa
    max_altitude_m: float
    battery_start: float
    battery_end: float
    points_reached: int
    points_total: int
    landed: bool
    events: list[Event]
    unlocated: int             # detecciones cortadas, lejanas, a baja altura o con rumbo aún dudoso

    @property
    def completed(self) -> bool:
        return self.landed and self.points_reached >= self.points_total

    @property
    def duration_s(self) -> float:
        return _seconds(self.ended_utc) - _seconds(self.started_utc)

    @property
    def distance_m(self) -> float:
        return sum(math.dist(a, b) for a, b in zip(self.track, self.track[1:]))

    def latlon(self, event: Event) -> Point:
        return to_latlon(self.home, event.position)


def _seconds(time_utc: str) -> float:
    return datetime.fromisoformat(time_utc).timestamp()


def find_events(lines: list[dict], telemetry: TelemetryTrack, home: Point) -> tuple[list[Event], int]:
    """Cruza cada imagen con la posición del dron en ese instante. Devuelve eventos y descartes."""
    tracker, unlocated, heading_ok = EventTracker(), 0, False
    for line in lines:
        pose = telemetry.pose_at(line["time_utc"])
        if pose:
            drone = to_offset(home, (pose["latitude_deg"], pose["longitude_deg"]))
            heading_ok = heading_ok or math.hypot(*drone) > HEADING_SETTLED_M
        seen = []
        for d in line["detections"]:
            position = locate(d["label"], d["box"], pose, home) if pose and heading_ok else None
            if position is None:
                unlocated += 1
                continue
            seen.append((d["label"], Observation(
                line["time_utc"], _seconds(line["time_utc"]), position, math.dist(drone, position),
                d["confidence"], tuple(d["box"]), line["image"])))
        tracker.add(seen)
    return tracker.events, unlocated


def load_mission(folder: Path, route: Route, laps: int) -> Mission:
    """Lee telemetry.csv y detections.jsonl de la carpeta. ValueError si no hubo vuelo."""
    telemetry = TelemetryTrack(folder / "telemetry.csv")
    flown = [r for r in telemetry.rows if r["armed"] == "True"]
    if not flown:
        raise ValueError(f"{folder}: el dron no llegó a armar, no hay misión que contar")
    detections = (folder / "detections.jsonl").read_text(encoding="utf-8").splitlines()
    # Casa = donde estaba al armar.
    home = (float(flown[0]["latitude_deg"]), float(flown[0]["longitude_deg"]))
    events, unlocated = find_events([json.loads(line) for line in detections], telemetry, home)
    last = telemetry.rows[-1]
    batteries = [float(r["battery_percent"]) for r in flown if r["battery_percent"]]
    return Mission(
        name=folder.name,
        route=route,
        started_utc=flown[0]["time_utc"],
        ended_utc=flown[-1]["time_utc"],
        home=home,
        track=[to_offset(home, (float(r["latitude_deg"]), float(r["longitude_deg"]))) for r in flown],
        max_altitude_m=max(float(r["relative_altitude_m"]) for r in flown),
        battery_start=batteries[0],
        battery_end=batteries[-1],
        points_reached=max((int(r["waypoint"]) for r in flown if r["waypoint"]), default=0),
        points_total=len(route.path(laps)),
        landed=last["landed_state"] == "ON_GROUND" and last["armed"] == "False",
        events=events,
        unlocated=unlocated,
    )
