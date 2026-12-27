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
from drone_lab.autonomy.check_follow import check as check_follow
from drone_lab.autonomy.check_follow import sim_clock, walker
from drone_lab.autonomy.reaction import Inspector, limit_step, plan_view
from drone_lab.control.geo import to_latlon, to_offset
from drone_lab.control.interface import DroneState
from drone_lab.control.patrol import follow_route
from drone_lab.control.route import find_problems, load_route
from drone_lab.control.telemetry_log import TelemetryTrack
from drone_lab.events.tracker import EventTracker
from drone_lab.events.geolocate import centered_distance_m, locate
from drone_lab.perception.feed import DetectionFeed, FeedSender
from test_events import project, seen, track

FILE = load_route(Path("missions/perimetro.toml"))
ROUTE = replace(FILE, react=replace(FILE.react, observe_s=1.0, follow_s=1.5))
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


@pytest.fixture(autouse=True)
def short_observation(monkeypatch):
    monkeypatch.setattr("drone_lab.autonomy.reaction.MIN_OBSERVE_S", 0.5)


class FakeDrone:
    """Llega al instante a donde se le pide. `on_go_to` permite provocar algo a mitad de parada."""

    def __init__(self, on_go_to=None):
        latitude, longitude = to_latlon(HOME, (20, -15))
        self.state = DroneState(latitude, longitude, 12.0, 0, 0, 0, 90.0, 0.0, 0.0, 90.0, "MISSION", "IN_AIR", True, 1)
        self.orders, self._on_go_to, self.on_track = [], on_go_to, None

    @property
    def in_control(self):
        return self.state.flight_mode in ("MISSION", "HOLD", "OFFBOARD")

    async def go_to(self, point, altitude_m, yaw_deg, interrupt=None):
        self.orders.append("go_to")
        self.state.latitude_deg, self.state.longitude_deg = to_latlon(HOME, point)
        self.state.yaw_deg, self.state.flight_mode = yaw_deg, "HOLD"
        if self._on_go_to:
            self._on_go_to(self)
        return self.in_control

    async def hold(self, seconds):
        await asyncio.sleep(seconds)

    async def track(self, point, altitude_m, yaw_deg):
        if not self.in_control:
            return False
        self.state.latitude_deg, self.state.longitude_deg = to_latlon(HOME, point)
        self.state.yaw_deg, self.state.flight_mode = yaw_deg, "OFFBOARD"
        if self.orders[-1] != "track":
            self.orders.append("track")
        if self.on_track:
            self.on_track(self)
        return self.in_control

    async def stop_tracking(self):
        if self.state.flight_mode == "OFFBOARD":
            self.orders.append("stop")
            self.state.flight_mode = "HOLD"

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


def fly(tmp_path, drone, boxes=(CENTER,), route=ROUTE, walker=None):
    """Patrulla corta con un simulacro de cámara que siempre ve lo mismo en el centro de la imagen.

    Con `walker`, ve a una persona que está en walker(segundos), o a nadie si devuelve None.
    """
    async def run():
        track, feed, began = TelemetryTrack(), DetectionFeed(), time.time()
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
                seen = boxes
                if walker:
                    target = walker(time.time() - began)
                    here = to_offset(HOME, (state.latitude_deg, state.longitude_deg))
                    seen = [project("persona", target, pose, here)] if target else []
                line = {"time_utc": now, "image": None, "detections": [
                    {"label": "persona", "confidence": 0.9, "box": list(b)} for b in seen]}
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


# --- Hito 6: seguir a lo que se mueve


def walk(second):
    return 19.0 + 1.2 * second, -2.0  # hacia el norte, a paso de persona


def test_velocity_ignores_noise_and_measures_a_walk():
    walking = track([[seen("persona", (1.2 * t / 15 + 0.2 * (-1) ** t, 3), t / 15)] for t in range(30)])[0]
    assert walking.velocity(0) == pytest.approx((1.2, 0), abs=0.05)
    still = track([[seen("persona", (5 + 0.2 * (-1) ** t, 3), t / 15)] for t in range(30)])[0]
    assert math.hypot(*still.velocity(0)) < 0.1
    assert still.velocity(1e12) == (0, 0)  # sin observaciones recientes no se inventa nada


def test_walking_past_an_old_event_keeps_the_same_identity():
    """Fallo visto en vuelo: a la segunda vuelta del círculo, el evento antiguo se quedaba las detecciones."""
    old = [[seen("persona", (0.6, 0), t / 15)] for t in range(8)]
    path = [[seen("persona", (12 - 1.2 * t / 15, 0), 20 + t / 15)] for t in range(300)]  # pasa por (0,6, 0)
    tracker = EventTracker()
    for frame in old + path[:15]:
        tracker.add(frame)
    number = min(tracker.events[-1].numbers)
    for frame in path[15:]:
        tracker.add(frame)
        event = next(e for e in tracker.events if number in e.numbers)
        assert math.dist(event.latest, frame[0][1].position) < 0.5


def test_moving_target_is_followed_and_then_the_route_goes_on(tmp_path):
    drone = FakeDrone()
    completed, stops = fly(tmp_path, drone, walker=walk)
    assert completed and drone.orders == ["go_to", "track", "stop", "resume"]
    follow = stops[0]["follow"]
    assert stops[0]["moving"] and follow["reason"] == "tiempo" and follow["seen"] >= 0.8 * follow["frames"]
    assert follow["track"][-1][1] - follow["track"][0][1] == pytest.approx(1.2, abs=0.5)  # 1 s entre ambos


def test_approach_is_corrected_when_the_target_walks_away(tmp_path):
    """Dron lento: tarda en llegar y, mientras, la persona se va."""
    class SlowDrone(FakeDrone):
        async def go_to(self, point, altitude_m, yaw_deg, interrupt=None):
            self.state.flight_mode = "HOLD"
            self.orders.append("go_to")
            for _ in range(60):
                if interrupt():
                    return False
                await asyncio.sleep(0.05)
            return await FakeDrone.go_to(self, point, altitude_m, yaw_deg)

    drone = SlowDrone()
    _, stops = fly(tmp_path, drone, walker=lambda t: (19 + 1.2 * min(t, 4), -2))  # al final se para
    assert drone.orders.count("go_to") >= 3 and stops[0]["arrived"] and stops[0]["confirmed"]


def test_walker_that_reappears_far_away_is_still_the_target(tmp_path):
    """Se pierde de vista en el acercamiento y vuelve a verse 6 m más allá: un evento nuevo, la misma persona."""
    class TurningDrone(FakeDrone):
        lost = False

        async def go_to(self, point, altitude_m, yaw_deg, interrupt=None):
            if "go_to" not in self.orders:
                self.lost = True
                await asyncio.sleep(1)
                self.lost = False
            self.orders.append("go_to")
            self.state.flight_mode = "HOLD"
            for _ in range(20):
                if interrupt():
                    return False
                await asyncio.sleep(0.05)
            return await FakeDrone.go_to(self, point, altitude_m, yaw_deg)

    drone, jumped = TurningDrone(), []

    def person(t):
        if drone.lost:
            jumped.append(t)
            return None
        return (walk(t)[0] + (5 if jumped else 0), -2.0)

    _, stops = fly(tmp_path, drone, walker=person)
    assert len(stops) == 1 and stops[0]["moving"] and "follow" in stops[0]


def test_losing_the_target_ends_the_follow(tmp_path, monkeypatch):
    monkeypatch.setattr("drone_lab.autonomy.reaction.LOST_S", 0.3)
    drone = FakeDrone()
    completed, stops = fly(tmp_path, drone, walker=lambda t: walk(t) if t < 1 else None)
    assert completed and stops[0]["follow"]["reason"] == "perdido" and drone.orders[-2:] == ["stop", "resume"]


def test_px4_taking_over_ends_the_follow(tmp_path):
    drone = FakeDrone()
    drone.on_track = lambda d: setattr(d.state, "flight_mode", "RETURN_TO_LAUNCH")
    completed, stops = fly(tmp_path, drone, walker=walk)
    assert completed is False and drone.orders == ["go_to", "track"]  # ni "stop" ni "resume"
    assert "mando" in stops[0]["follow"]["reason"]


@pytest.mark.parametrize("change", [{"follow_s": 0}, {"max_follows": 0}])
def test_follow_can_be_disabled(tmp_path, change):
    drone = FakeDrone()
    _, stops = fly(tmp_path, drone, walker=walk, route=replace(ROUTE, react=replace(ROUTE.react, **change)))
    assert "follow" not in stops[0] and "track" not in drone.orders


def test_steps_are_limited():
    assert limit_step((0, 0), (30, 40), 5) == pytest.approx((3, 4))
    assert limit_step((0, 0), (1, 1), 5) == (1, 1) and limit_step((2, 2), (2, 2), 5) == (2, 2)


def test_true_position_matches_the_simulator():
    # Leído de Gazebo (dynamic_pose/info) con el mundo en marcha: x = este, y = norte.
    position = walker(Path("simulation/worlds/seguimiento.sdf"))
    assert position(8.268) == pytest.approx((12.568, 7.599), abs=0.02)
    assert position(17.64) == pytest.approx((8.809, -2.036), abs=0.02)


def followed(yaw=0.0, drift=0.0, near=0.0, seconds=30, frames=100, still_moving=False):
    """Persona quieta en (13,46, 0) y dron parado en casa: basta para comprobar cada criterio."""
    start = datetime.now(timezone.utc).timestamp() - 10
    follow = {"start_s": start, "end_s": start + seconds, "reason": "tiempo", "frames": 100, "seen": frames,
              "track": [[start, 13.46, drift], [start + 1, 13.46, drift]]}
    stops = [stop(13.46, 0, moving=True, follow=follow), stop(-20, 5, moving=still_moving)]
    rows = [{**r, "flight_mode": "OFFBOARD"} for r in hovering(yaw)]
    return check_follow(rows, stops, lambda _: (13.46 - near, 0.0), 12, {"persona_2": ("persona", -20, 5)})


@pytest.mark.parametrize("change, reason", [
    ({}, None), ({"yaw": 40}, "apunta"), ({"drift": 5}, "dónde está"), ({"near": 1.9}, None), ({"seconds": 5}, "al menos"),
    ({"frames": 30}, "vista"), ({"still_moving": True}, "quieto")])
def test_judge_of_follows(change, reason):
    failed = [name for name, ok, _ in followed(**change) if not ok]
    assert failed == [] if reason is None else len(failed) == 1 and reason in failed[0]


def test_clocks_are_matched():
    clock = sim_clock([{"time_utc": "2026-01-01T10:00:00+00:00", "sim_time_s": 7.0}])
    assert clock(datetime(2026, 1, 1, 10, 0, 2, tzinfo=timezone.utc).timestamp()) == pytest.approx(9)
