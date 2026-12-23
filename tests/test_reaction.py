"""Reacción en vuelo: elección del punto de vista, paradas y cesión del mando. Sin simulador."""

import asyncio
import json
import math
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from drone_lab.autonomy.check_reaction import check_stops, check_takeover
from drone_lab.autonomy.reaction import Inspector, plan_view
from drone_lab.control.geo import to_latlon
from drone_lab.control.interface import DroneState
from drone_lab.control.patrol import follow_route
from drone_lab.control.route import find_problems, load_route
from drone_lab.control.telemetry_log import TelemetryTrack
from drone_lab.events.geolocate import centered_distance_m, locate
from drone_lab.perception.feed import DetectionFeed, FeedSender

FILE = load_route(Path("missions/perimetro.toml"))
ROUTE = replace(FILE, react=replace(FILE.react, observe_s=0.5))
HOME = (47.4, 8.5)
CENTER = [620, 320, 660, 400]


def test_centered_distance_matches_the_camera():
    pose = {"latitude_deg": HOME[0], "longitude_deg": HOME[1], "relative_altitude_m": 12.0,
            "yaw_deg": 0, "pitch_deg": 0, "roll_deg": 0}
    assert locate("persona", CENTER, pose, HOME)[0] == pytest.approx(centered_distance_m("persona", 12), abs=0.01)


def test_view_looks_at_the_target_from_the_right_distance():
    view = plan_view("persona", (20, 5), (20, -15), (20, 20), ROUTE)
    assert math.dist(view.point, (20, 5)) == pytest.approx(centered_distance_m("persona", 12))
    assert view.point[0] == pytest.approx(20) and view.point[1] < 5
    assert view.yaw_deg == pytest.approx(90)  # el objeto queda al este


@pytest.mark.parametrize("target, drone, reason", [
    ((20, 20), (20, -20), "demasiado lejos por ahora"),
    ((20, 20), (20, 20), "justo debajo"),
    ((20, 20), (25, 27), "obligaría a retroceder fuera de la geovalla"),
])
def test_no_view_when_it_is_not_safe_or_useful(target, drone, reason):
    assert plan_view("vehiculo", target, drone, (20, 20), ROUTE) is None, reason


def test_view_must_leave_a_safe_way_back():
    # Valla en U: del punto de vista a casa se cruzaría la muesca, aunque ir hasta él sea seguro.
    fence = [(-10, -60), (60, -60), (60, -10), (10, -10), (10, 10), (60, 10), (60, 60), (-10, 60)]
    notch = replace(ROUTE, limits=replace(ROUTE.limits, fence=fence))
    assert plan_view("persona", (45, 40), (45, 20), (45, 50), ROUTE) is None
    assert plan_view("persona", (45, 40), (45, 20), (45, 50), notch) is None
    wide = replace(ROUTE, limits=replace(ROUTE.limits, fence=[(-60, -60), (60, -60), (60, 60), (-60, 60)]))
    assert plan_view("persona", (45, 40), (45, 20), (45, 50), wide) is not None


@pytest.mark.parametrize("change", [{"labels": ("gato",)}, {"observe_s": 0}, {"max_detour_m": 100}, {"max_stops": -1}])
def test_bad_reaction_settings_are_rejected(change):
    assert any("react" in p for p in find_problems(replace(ROUTE, react=replace(ROUTE.react, **change))))


class FakeDrone:
    """Llega al instante a donde se le pide. `on_go_to` permite provocar algo a mitad de parada."""

    def __init__(self, on_go_to=None):
        latitude, longitude = to_latlon(HOME, (20, -15))
        self.state = DroneState(latitude, longitude, 12.0, 0, 0, 0, 90.0, 0.0, 0.0, 90.0, "MISSION", "IN_AIR", True, 1)
        self.orders, self._on_go_to = [], on_go_to

    @property
    def in_control(self):
        return self.state.flight_mode in ("MISSION", "HOLD")

    async def go_to(self, point, altitude_m, yaw_deg):
        self.orders.append("go_to")
        self.state.latitude_deg, self.state.longitude_deg = to_latlon(HOME, point)
        self.state.yaw_deg, self.state.flight_mode = yaw_deg, "HOLD"
        if self._on_go_to:
            self._on_go_to(self)
        return self.in_control

    async def hold(self, seconds):
        await asyncio.sleep(seconds)

    async def resume_route(self):
        if self.in_control:
            self.orders.append("resume")
            self.state.flight_mode = "MISSION"

    async def wait_route_end(self, timeout_s, interrupt=None):
        for _ in range(20):
            if self.state.flight_mode == "RETURN_TO_LAUNCH":
                return False
            if interrupt and interrupt():
                return None
            await asyncio.sleep(0.05)
        return True


class Phase:
    phase = "patrol"


def fly(tmp_path, drone, boxes=(CENTER,), route=ROUTE):
    """Patrulla corta con un simulacro de cámara que siempre ve lo mismo en el centro de la imagen."""
    async def run():
        track, feed = TelemetryTrack(), DetectionFeed()
        # Primero el dron se aleja de casa: hasta entonces el rumbo no es de fiar.
        inspector = Inspector(drone, route, 1, feed, track, tmp_path / "stops.jsonl")
        inspector._home = inspector._finder._home = HOME
        # Un objeto fijo en el mundo, 13,46 m al este del punto en el que empieza el dron.
        async def camera():
            while True:
                state = drone.state
                pose = {k: getattr(state, k) for k in ("latitude_deg", "longitude_deg", "relative_altitude_m",
                                                       "yaw_deg", "pitch_deg", "roll_deg")}
                now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
                track.append({"time_utc": now, **pose})
                line = {"time_utc": now, "image": None, "detections": [
                    {"label": "persona", "confidence": 0.9, "box": list(b)} for b in boxes]}
                feed.datagram_received(json.dumps(line).encode(), ("", 0))
                await asyncio.sleep(0.02)
        task = asyncio.create_task(camera())
        try:
            return await follow_route(drone, Phase(), inspector, 30)
        finally:
            task.cancel()
    completed = asyncio.run(run())
    lines = (tmp_path / "stops.jsonl").read_text(encoding="utf-8").splitlines()
    return completed, [json.loads(line) for line in lines]


def test_stops_once_confirms_and_resumes(tmp_path):
    drone = FakeDrone()
    completed, stops = fly(tmp_path, drone)
    assert completed and drone.orders == ["go_to", "resume"]
    assert len(stops) == 1 and stops[0]["confirmed"] and stops[0]["arrived"]
    assert (stops[0]["north_m"], stops[0]["east_m"]) == pytest.approx((20, -1.5), abs=0.1)


def test_nothing_seen_nothing_ordered(tmp_path):
    drone = FakeDrone()
    assert fly(tmp_path, drone, boxes=()) == (True, []) and drone.orders == []


def test_px4_taking_over_ends_the_reaction(tmp_path):
    drone = FakeDrone(lambda d: setattr(d.state, "flight_mode", "RETURN_TO_LAUNCH"))
    completed, stops = fly(tmp_path, drone)
    assert completed is False and drone.orders == ["go_to"]  # ni reanuda ni vuelve a mandar
    assert not stops[0]["confirmed"]


@pytest.mark.parametrize("prepare, route", [
    (lambda d: setattr(d.state, "battery_percent", 34.0), ROUTE),          # reserva para volver
    (lambda d: setattr(d.state, "flight_mode", "POSCTL"), ROUTE),          # pilota una persona
    (lambda d: None, replace(ROUTE, react=replace(ROUTE.react, max_stops=0))),
    (lambda d: None, replace(ROUTE, react=replace(ROUTE.react, labels=("vehiculo",)))),
])
def test_reasons_not_to_stop(tmp_path, prepare, route):
    drone = FakeDrone()
    prepare(drone)
    _, stops = fly(tmp_path, drone, route=route)
    assert stops == [] and drone.orders == []


def test_feed_travels_over_udp():
    async def run():
        feed = DetectionFeed()
        await feed.open()
        FeedSender().send({"detections": []})
        await asyncio.sleep(0.1)
        feed.close()
        return feed
    feed = asyncio.run(run())
    assert feed.frames == 1 and feed.pending[0] == {"detections": []} and feed.silence_s < 1


def stop(north, east, **changes):
    now = time.time()
    return {"observe_start_s": now - 600, "observe_end_s": now + 600, "label": "persona", "north_m": north,
            "east_m": east, "arrived": True, "confirmed": True, **changes}


def hovering(yaw):
    now = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    return [{"latitude_deg": "47.4", "longitude_deg": "8.5", "yaw_deg": str(yaw), "time_utc": now}]


@pytest.mark.parametrize("yaw, stops, reason", [
    (0, [stop(13, 0)], None),
    (0, [], "cada objeto"),
    (0, [stop(13, 0), stop(13, 0)], "una sola"),
    (0, [stop(13, 0), stop(30, 0)], "la nada"),
    (40, [stop(13, 0)], "mira"),
    (0, [stop(13, 0, confirmed=False)], "confirma"),
])
def test_judge_of_stops(yaw, stops, reason):
    failed = [name for name, ok, _ in check_stops(hovering(yaw), stops, {"persona_1": ("persona", 13, 0)}) if not ok]
    assert failed == [] if reason is None else any(reason in name for name in failed)


def test_judge_catches_a_program_that_fights_px4():
    def row(mode, phase="inspect"):
        return {"flight_mode": mode, "phase": phase, "armed": "True"}
    rtl = row("RETURN_TO_LAUNCH", "return")
    good = [row("HOLD"), row("RETURN_TO_LAUNCH"), rtl]
    assert all(ok for _, ok, _ in check_takeover(good))
    assert not all(ok for _, ok, _ in check_takeover([*good, row("MISSION"), rtl]))
