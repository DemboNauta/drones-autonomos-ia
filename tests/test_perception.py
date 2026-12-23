"""Percepción sin simulador ni GPU. Necesita la imagen drone-lab-perception."""

import json
import threading
import time

import pytest

np = pytest.importorskip("numpy", reason="solo en la imagen de percepción")
pytest.importorskip("ultralytics", reason="solo en la imagen de percepción")

from gz.msgs10.image_pb2 import Image

from drone_lab.perception.camera import CameraError, GazeboCamera
from drone_lab.perception.check_vision import check
from drone_lab.perception.detector import Detection, annotate, confident, merge_duplicates
from drone_lab.perception.watch import Output, watch

PERSON = Detection("persona", "person", 0.9, (10, 5, 30, 40))
CAR = Detection("vehiculo", "car", 0.8, (50, 50, 90, 80))


def gz_image(red, stamp=1):
    message = Image(width=4, height=2, data=bytes([red, 0, 7]) * 8)
    message.header.stamp.sec = stamp
    return message


def test_camera_converts_to_bgr_and_keeps_only_latest():
    camera = GazeboCamera()
    camera._on_image(gz_image(10))
    camera._on_image(gz_image(200, stamp=2))
    frame = camera.read()
    assert frame.image.shape == (2, 4, 3)
    assert frame.image[0, 0].tolist() == [7, 0, 200]  # azul, verde, rojo; y la más reciente
    assert (frame.sim_time_s, camera.received) == (2, 2)


def test_camera_never_repeats_a_frame():
    camera = GazeboCamera()
    camera._on_image(gz_image(1))
    camera.read()
    with pytest.raises(CameraError):
        camera.read(timeout_s=0.05)


def test_annotate_leaves_original_untouched():
    image = np.zeros((100, 100, 3), np.uint8)
    assert annotate(image, [PERSON]).any() and not image.any()


def test_drone_shadow_is_not_a_person():
    shadow = Detection("persona", "person", 0.68, (585, 600, 621, 632))
    assert confident([shadow, PERSON, CAR]) == [PERSON, CAR]


def test_same_vehicle_as_car_and_truck_counts_once():
    truck = Detection("vehiculo", "truck", 0.43, (396, 354, 520, 483))
    car = Detection("vehiculo", "car", 0.42, (396, 353, 520, 482))
    half = Detection("vehiculo", "car", 0.41, (430, 400, 520, 483))  # solo medio coche
    neighbour = Detection("vehiculo", "car", 0.9, (500, 354, 620, 483))
    driver = Detection("persona", "person", 0.5, (396, 354, 520, 483))  # otra etiqueta: se conserva
    assert merge_duplicates([car, truck, half, neighbour, driver]) == [neighbour, driver, truck]


class FakeCamera(GazeboCamera):
    """Entrega imágenes a 50 FPS desde otro hilo, como Gazebo."""

    def open(self):
        def feed():
            for i in range(200):
                self._on_image(gz_image(i % 255, stamp=i))
                time.sleep(0.02)
        threading.Thread(target=feed, daemon=True).start()
        return "falsa"


class FakeDetector:
    def __init__(self, seconds):
        self.seconds = seconds

    def detect(self, image):
        time.sleep(self.seconds)
        return [PERSON, CAR]


def test_slow_detector_skips_frames_instead_of_lagging(tmp_path, monkeypatch):
    monkeypatch.setattr("drone_lab.perception.watch.model_alone_fps", lambda *_: 0.0)
    output = Output(tmp_path)
    metrics = watch(FakeCamera(), FakeDetector(0.06), output, threading.Event(), seconds=1)
    output.close(metrics)
    assert metrics["frames_processed"] < metrics["frames_received"] * 0.6
    # Lo que importa: el retraso no crece. Una espera (20 ms) más una detección (60 ms), con holgura.
    assert metrics["received_to_detected_ms"]["p95"] < 120
    lines = [json.loads(line) for line in (tmp_path / "detections.jsonl").read_text().splitlines()]
    assert len(lines) == metrics["frames_processed"]
    assert (tmp_path / lines[0]["image"]).is_file() and lines[1]["image"] is None


GOOD = {"frames_processed": 1000, "frames_received": 1005, "camera_fps": 14.9,
        "received_to_detected_ms": {"p50": 15, "p95": 25}}


def session(tmp_path, labels=("persona", "vehiculo"), frames=30):
    (tmp_path / "a.jpg").touch()
    return [{"image": "a.jpg", "detections": [{"label": label} for label in labels]}] * frames


def failed(metrics, lines, folder, empty=False):
    return [name for name, passed, _ in check(metrics, lines, folder, empty) if not passed]


def test_good_session_passes(tmp_path):
    assert failed(GOOD, session(tmp_path), tmp_path) == []


@pytest.mark.parametrize("change, labels, reason", [
    ({"camera_fps": 9}, ("persona", "vehiculo"), "ritmo"),
    ({"frames_processed": 700}, ("persona", "vehiculo"), "casi todo"),
    ({"received_to_detected_ms": {"p95": 90}}, ("persona", "vehiculo"), "siguiente frame"),
    ({}, ("persona",), "vehiculo"),
    ({}, ("vehiculo",), "persona"),
])
def test_bad_sessions_fail(tmp_path, change, labels, reason):
    assert any(reason in name for name in failed(GOOD | change, session(tmp_path, labels), tmp_path))


def test_empty_world_rejects_false_detections(tmp_path):
    assert failed(GOOD, [], tmp_path, empty=True) == []
    assert failed(GOOD, session(tmp_path), tmp_path, empty=True)
