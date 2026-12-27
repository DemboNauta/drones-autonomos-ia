"""Reúne todo lo que se sabe de una misión terminada: vuelo y eventos."""

import json
import math
from dataclasses import dataclass
from pathlib import Path

from drone_lab.control.geo import Point, to_latlon, to_offset
from drone_lab.control.route import Route
from drone_lab.control.telemetry_log import TelemetryTrack

from .finder import EventFinder, seconds
from .tracker import SAME_OBJECT_M, Event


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
    inspections: list[dict]    # paradas del hito 5; vacía si se voló sin reacción

    @property
    def completed(self) -> bool:
        return self.landed and self.points_reached >= self.points_total

    @property
    def duration_s(self) -> float:
        return seconds(self.ended_utc) - seconds(self.started_utc)

    @property
    def distance_m(self) -> float:
        return sum(math.dist(a, b) for a, b in zip(self.track, self.track[1:]))

    def inspection(self, event: Event) -> dict | None:
        """La parada que se hizo ante este evento, o None. Si hubo varias, la mejor."""
        def places(stop: dict) -> list[Point]:
            followed = [(n, e) for _, n, e in stop.get("follow", {}).get("track", [])]
            return [(stop["north_m"], stop["east_m"]), *followed]

        stops = [i for i in self.inspections if i["label"] == event.label
                 and any(math.dist(p, event.position) <= SAME_OBJECT_M for p in places(i))]
        return max(stops, key=lambda i: ("follow" in i, i["confirmed"]), default=None)

    def latlon(self, event: Event) -> Point:
        return to_latlon(self.home, event.position)


def find_events(lines: list[dict], telemetry: TelemetryTrack, home: Point) -> tuple[list[Event], int]:
    """Eventos de una misión ya terminada, y cuántas detecciones no se pudieron situar."""
    finder = EventFinder(telemetry, home)
    for line in lines:
        finder.add(line)
    return finder.events, finder.unlocated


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
    stops = folder / "telemetry.inspections.jsonl"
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
        inspections=[json.loads(line) for line in stops.read_text(encoding="utf-8").splitlines()]
        if stops.is_file() else [],
    )
