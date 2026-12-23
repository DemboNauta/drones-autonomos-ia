"""Eventos: posición, agrupación, base de datos y parte. Sin simulador."""

import math
import sqlite3
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from drone_lab.control.geo import to_latlon
from drone_lab.control.route import load_route
from drone_lab.control.telemetry_log import TelemetryTrack
from drone_lab.events.check_events import check, real_objects
from drone_lab.events.geolocate import HALF_HEIGHT_M, Camera, body_to_world, locate
from drone_lab.events.mission import Mission, find_events
from drone_lab.events.report import to_html, to_markdown
from drone_lab.events.store import save
from drone_lab.events.tracker import Event, EventTracker, Observation

HOME = (47.4, 8.5)
CAMERA = Camera()


def pose(north=0.0, east=0.0, altitude=12.0, yaw=0.0, pitch=0.0, roll=0.0):
    latitude, longitude = to_latlon(HOME, (north, east))
    return {"latitude_deg": latitude, "longitude_deg": longitude, "relative_altitude_m": altitude,
            "yaw_deg": yaw, "pitch_deg": pitch, "roll_deg": roll}


def project(label, target, p, drone):
    """Camino inverso de locate(): del mundo a un recuadro centrado en el objeto."""
    down = p["relative_altitude_m"] + CAMERA.height_above_home_m - HALF_HEIGHT_M[label]
    world = (target[0] - drone[0], target[1] - drone[1], down)
    angles = [math.radians(p[a]) for a in ("roll_deg", "pitch_deg", "yaw_deg")]
    # La inversa de una rotación es su traspuesta.
    axes = [body_to_world(axis, *angles) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
    x, y, z = (sum(a * b for a, b in zip(axis, world)) for axis in axes)
    tilt = CAMERA.tilt_down_rad
    depth = x * math.cos(tilt) + z * math.sin(tilt)
    focal = CAMERA.width / 2 / math.tan(CAMERA.horizontal_fov_rad / 2)
    u = CAMERA.width / 2 + focal * y / depth
    v = CAMERA.height / 2 + focal * (-x * math.sin(tilt) + z * math.cos(tilt)) / depth
    return [u - 20, v - 40, u + 20, v + 40]


def test_camera_matches_the_simulated_one():
    sensor = ET.parse("simulation/models/x500_mono_cam/model.sdf").find(".//link[@name='camera_link']")
    assert float(sensor.findtext("pose").split()[4]) == CAMERA.tilt_down_rad
    assert float(sensor.findtext(".//horizontal_fov")) == CAMERA.horizontal_fov_rad
    assert int(sensor.findtext(".//width")) == CAMERA.width
    assert int(sensor.findtext(".//height")) == CAMERA.height


def test_image_center_looks_ahead_and_down():
    # A mano: 11,34 m de caída con la cámara 0,70 rad hacia abajo.
    north, east = locate("persona", [620, 320, 660, 400], pose(), HOME)
    assert north == pytest.approx((12 + 0.24 - 0.9) / math.tan(0.70), abs=0.01)
    assert east == pytest.approx(0, abs=0.01)


def test_signs_of_each_rotation():
    center = [620, 320, 660, 400]
    ahead = locate("persona", center, pose(), HOME)[0]
    assert locate("persona", center, pose(yaw=90), HOME)[1] == pytest.approx(ahead, abs=0.01)  # mira al este
    assert locate("persona", center, pose(pitch=10), HOME)[0] > ahead + 3    # morro arriba: ve más lejos
    assert locate("persona", center, pose(roll=10), HOME)[1] < -1            # inclinado a la derecha: ve a la izquierda


@pytest.mark.parametrize("angles", [
    {}, {"yaw": 135}, {"yaw": 300, "pitch": 12}, {"yaw": 80, "roll": -15}, {"yaw": 210, "pitch": -8, "roll": 9}])
def test_locate_undoes_projection(angles):
    p = pose(5, -3, **angles)
    yaw = math.radians(p["yaw_deg"])
    target = (5 + 13 * math.cos(yaw), -3 + 13 * math.sin(yaw))
    assert locate("persona", project("persona", target, p, (5, -3)), p, HOME) == pytest.approx(target, abs=0.05)


@pytest.mark.parametrize("box, p", [
    ([0, 300, 40, 380], pose()),                       # cortado por el borde
    ([620, 320, 660, 400], pose(altitude=2)),          # demasiado bajo
    ([620, 320, 660, 400], pose(pitch=60)),            # mira al cielo
    ([620, 320, 660, 400], pose(pitch=35)),            # casi al horizonte
])
def test_unreliable_positions_are_rejected(box, p):
    assert locate("persona", box, p, HOME) is None


def seen(label, position, second, distance=15.0, image=None):
    time = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=second)
    return label, Observation(time.isoformat(timespec="milliseconds"), time.timestamp(), position, distance, 0.9,
                              (100, 100, 200, 200), image)


def track(frames):
    tracker = EventTracker()
    for frame in frames:
        tracker.add(frame)
    return tracker.events


def test_many_frames_of_one_object_are_one_event():
    events = track([[seen("vehiculo", (10 + i % 2, 5), i / 15)] for i in range(80)])
    assert len(events) == 1 and len(events[0].observations) == 80 and events[0].sightings == 1


def test_coming_back_is_a_second_sighting_not_a_second_event():
    events = track([[seen("persona", (10, 5), t)] for t in (0, 1, 2, 60, 61, 62)])
    assert len(events) == 1 and events[0].sightings == 2


def test_different_objects_stay_apart():
    frame = lambda t: [seen("persona", (10, 5), t), seen("persona", (10, 8), t), seen("vehiculo", (10, 5), t)]
    assert len(track([frame(t) for t in range(6)])) == 3  # a 3 m, pero en la misma imagen


def test_one_double_detection_does_not_split_the_event():
    frames = [[seen("vehiculo", (10, 5), t)] for t in range(10)]
    frames.append([seen("vehiculo", (10, 5), 10), seen("vehiculo", (10.8, 5), 10)])
    frames += [[seen("vehiculo", (10.8, 5), t)] for t in range(11, 20)]
    events = track(frames)
    assert len(events) == 1 and len(events[0].observations) == 21


def test_a_walking_person_is_one_event():
    assert len(track([[seen("persona", (i * 0.5, 0), i / 3)] for i in range(60)])) == 1


def test_brief_errors_are_not_events():
    assert track([[seen("persona", (10, 5), t)] for t in range(4)]) == []


def test_position_trusts_the_closest_views():
    far = [[seen("vehiculo", (12.5, 5), t, distance=30)] for t in range(30)]
    near = [[seen("vehiculo", (10, 5), 30 + t, distance=8)] for t in range(12)]
    assert track(far + near)[0].position == (10, 5)


def telemetry(tmp_path, rows):
    path = tmp_path / "telemetry.csv"
    names = ["time_utc", *pose()]
    path.write_text("\n".join([",".join(names), *(",".join(str(r[n]) for n in names) for r in rows)]), encoding="utf-8")
    return TelemetryTrack(path)


def test_pose_is_interpolated_across_north(tmp_path):
    rows = [{"time_utc": "2026-01-01T10:00:00.000+00:00", **pose(altitude=10, yaw=358)},
            {"time_utc": "2026-01-01T10:00:00.100+00:00", **pose(altitude=12, yaw=4)}]
    result = telemetry(tmp_path, rows).pose_at("2026-01-01T10:00:00.050+00:00")
    assert result["relative_altitude_m"] == pytest.approx(11)
    assert math.cos(math.radians(result["yaw_deg"] - 1)) == pytest.approx(1)  # 1 grado, no 181
    assert telemetry(tmp_path, rows).pose_at("2026-01-01T10:00:01+00:00") is None


def test_nothing_is_located_until_heading_settles(tmp_path):
    stamp = "2026-01-01T10:00:{:06.3f}+00:00".format
    rows = [{"time_utc": stamp(i / 10), **pose(north=max(0, i / 10 - 2) * 5)} for i in range(50)]
    line = lambda t: {"time_utc": stamp(t), "image": None, "detections": [
        {"label": "persona", "confidence": 0.9, "box": [620, 320, 660, 400]}]}
    track_ = telemetry(tmp_path, rows)
    assert find_events([line(0.05 + i / 10) for i in range(15)], track_, HOME) == ([], 15)
    assert len(find_events([line(3.5 + i / 100) for i in range(15)], track_, HOME)[0]) == 1


def mission(events, reached=5, inspections=()):
    return Mission("prueba", load_route(Path("missions/perimetro.toml")), "2026-01-01T10:00:00.000+00:00",
                   "2026-01-01T10:01:30.000+00:00", HOME, [(0, 0), (20, 0), (0, 0)], 12.1, 100, 90, reached, 5,
                   True, events, 0, list(inspections))


def make_event(label, position, image="a.jpg"):
    return Event(label, [seen(label, position, t, image=image)[1] for t in range(6)])


OBJECTS = {"persona_1": ("persona", 20.0, 3.0), "vehiculo_1": ("vehiculo", 4.0, 21.0)}
GOOD = [("persona", (20.3, 3.2)), ("vehiculo", (4.5, 20.5))]


def judge(tmp_path, found, objects=OBJECTS, reached=5, image="a.jpg"):
    """Recorre el camino completo: guardar, escribir el parte y juzgar lo guardado."""
    (tmp_path / "a.jpg").write_bytes(b"jpg")
    m = mission([make_event(label, position, image) for label, position in found], reached)
    save(m, tmp_path / "m.db")
    save(m, tmp_path / "m.db")  # repetir no duplica
    (tmp_path / "report.md").write_text(to_markdown(m), encoding="utf-8")
    (tmp_path / "report.html").write_text(to_html(m, tmp_path), encoding="utf-8")
    with closing(sqlite3.connect(tmp_path / "m.db")) as db:
        db.row_factory = sqlite3.Row
        (row,) = db.execute("SELECT * FROM missions").fetchall()
        events = db.execute("SELECT * FROM events").fetchall()
    assert len(events) == len(found)
    return [name for name, passed, _ in check(objects, row, events, tmp_path) if not passed]


def test_good_mission_passes(tmp_path):
    assert judge(tmp_path, GOOD) == []
    assert judge(tmp_path, [], objects={}) == []


@pytest.mark.parametrize("change, reason", [
    ({"found": GOOD[:1]}, "todos los objetos"),
    ({"found": [*GOOD, ("persona", (19.5, 3))]}, "un solo evento"),
    ({"found": [*GOOD, ("persona", (0, 0))]}, "ningún evento"),
    ({"found": GOOD, "reached": 3}, "completada"),
    ({"found": GOOD, "image": None}, "captura"),
    ({"found": GOOD, "objects": {}}, "ningún evento"),
])
def test_bad_missions_fail(tmp_path, change, reason):
    assert any(reason in name for name in judge(tmp_path, **change))


def test_inspections_reach_the_report_and_an_old_database(tmp_path):
    events = track([[seen("persona", (10, 5), t / 15), seen("vehiculo", (-8, 3), t / 15)] for t in range(9)])
    stop = {"label": "persona", "north_m": 10.4, "east_m": 5, "confirmed": True}
    m, path = mission(events, inspections=[stop]), tmp_path / "old.db"
    save(m, path)
    with closing(sqlite3.connect(path)) as db:  # como la dejaba el hito 4
        db.execute("ALTER TABLE events DROP COLUMN inspected")
        db.commit()
    save(m, path)
    with closing(sqlite3.connect(path)) as db:
        assert dict(db.execute("SELECT label, inspected FROM events")) == {"persona": 1, "vehiculo": None}
    text = to_markdown(m)
    assert "| Confirmado |" in text and "| No |" in text and "| Paradas para inspeccionar | 1 |" in text


def test_report_does_not_hide_an_interrupted_mission(tmp_path):
    text = to_markdown(mission([], reached=2))
    assert "Interrumpida en el punto 2 de 5" in text and "Completada" not in text


def test_real_objects_come_from_the_world():
    objects = real_objects(Path("simulation/worlds/patrulla.sdf"))
    assert len(objects) == 7 and objects["vehiculo_1"] == ("vehiculo", 4.0, 21.0)
