"""Hito 3: vigila por la cámara, guarda lo detectado y mide el rendimiento."""

import argparse
import json
import logging
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np

from .camera import CameraError, Frame, GazeboCamera
from .feed import FeedSender
from .detector import MIN_CONFIDENCE, Detection, YoloDetector, annotate

log = logging.getLogger("vision")

SAVE_EVERY_S = 1.0  # como mucho un frame anotado por segundo, para no llenar el disco


class Output:
    """Carpeta de resultados (detections.jsonl, frames/ y metrics.json) y envío en vivo al control."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder
        (folder / "frames").mkdir(parents=True, exist_ok=True)
        self._file = (folder / "detections.jsonl").open("w", encoding="utf-8")
        self._feed = FeedSender()
        self._last_save = 0.0
        self.saved = 0

    def write(self, frame: Frame, detections: list[Detection]) -> None:
        name = None
        if detections and frame.received_at - self._last_save >= SAVE_EVERY_S:
            name = f"frames/{self.saved:04d}.jpg"
            cv2.imwrite(str(self._folder / name), annotate(frame.image, detections))
            self._last_save = frame.received_at
            self.saved += 1
        line = {
            "time_utc": datetime.fromtimestamp(frame.received_at, timezone.utc).isoformat(timespec="milliseconds"),
            "sim_time_s": round(frame.sim_time_s, 3),
            "image": name,
            "detections": [{"label": d.label, "class": d.coco_class,
                            "confidence": round(d.confidence, 3), "box": d.box} for d in detections],
        }
        self._feed.send(line)  # todas, también las vacías: hacen de latido
        if not detections:
            return
        self._file.write(json.dumps(line) + "\n")
        self._file.flush()

    def close(self, metrics: dict) -> None:
        self._file.close()
        (self._folder / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")


def milliseconds(values: list[float]) -> dict[str, float]:
    """Mediana y p95. La media escondería los tirones, que son lo que molesta."""
    return {"p50": round(float(np.percentile(values, 50)) * 1000, 1),
            "p95": round(float(np.percentile(values, 95)) * 1000, 1)}


def model_alone_fps(detector: YoloDetector, image: np.ndarray, repeats: int = 100) -> float:
    """Techo de velocidad del modelo, sin esperar a la cámara."""
    for _ in range(10):  # las primeras pasadas preparan la GPU y no cuentan
        detector.detect(image)
    start = time.perf_counter()
    for _ in range(repeats):
        detector.detect(image)
    return round(repeats / (time.perf_counter() - start), 1)


def watch(camera: GazeboCamera, detector: YoloDetector, output: Output,
          stop: threading.Event, seconds: float | None) -> dict:
    log.info("Cámara: %s", camera.open())
    alone_fps = model_alone_fps(detector, camera.read(timeout_s=20).image)
    camera.reset_counters()  # descarta lo llegado durante el calentamiento

    inference, total = [], []
    seen = {"persona": 0, "vehiculo": 0}
    log.info("Vigilando")
    end = time.monotonic() + seconds if seconds else float("inf")
    while not stop.is_set() and time.monotonic() < end:
        frame = camera.read()
        start = time.perf_counter()
        detections = detector.detect(frame.image)
        inference.append(time.perf_counter() - start)
        total.append(time.time() - frame.received_at)  # incluye la espera hasta ser atendida
        for label in {d.label for d in detections}:
            seen[label] += 1
        output.write(frame, detections)

    elapsed = camera.last_at - camera.first_at
    return {
        "camera_fps": round((camera.received - 1) / elapsed, 1),
        "processed_fps": round((len(total) - 1) / elapsed, 1),
        "model_alone_fps": alone_fps,
        "frames_received": camera.received,
        "frames_processed": len(total),
        "inference_ms": milliseconds(inference),
        "received_to_detected_ms": milliseconds(total),
        "frames_with": seen,
        "annotated_frames": output.saved,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="carpeta de resultados")
    parser.add_argument("--weights", type=Path, default=Path("simulation/assets/yolo26m.pt"))
    parser.add_argument("--image-size", type=int, default=960, help="lado al que YOLO escala la imagen")
    parser.add_argument("--seconds", type=float, help="por defecto, hasta Ctrl+C")
    args = parser.parse_args()
    if not args.weights.is_file():  # si falta, Ultralytics intentaría descargarlo por su cuenta
        parser.error(f"no existe {args.weights}; ejecuta scripts/fetch-assets.ps1")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    stop = threading.Event()
    # SIGTERM es lo que envía `docker stop`. Con ambos se cierra bien y se guardan las métricas.
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())

    folder = args.out or Path("data") / f"vision-{datetime.now():%Y%m%d-%H%M%S}"
    try:
        detector = YoloDetector(args.weights, args.image_size)
        output = Output(folder)
        metrics = watch(GazeboCamera(), detector, output, stop, args.seconds)
    except CameraError as error:
        log.error("%s", error)
        return 1
    metrics |= {"weights": args.weights.name, "image_size": args.image_size, "min_confidence": MIN_CONFIDENCE}
    output.close(metrics)
    print(json.dumps(metrics, indent=2))
    log.info("Resultados: %s", folder)
    return 0


if __name__ == "__main__":
    sys.exit(main())
