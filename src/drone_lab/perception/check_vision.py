"""Juzga una sesión de percepción con su carpeta de resultados y la telemetría del vuelo.

Solo cuentan las detecciones hechas durante la patrulla. Al despegar y aterrizar, la sombra del
propio dron se ve enorme y puede colar detecciones falsas que inflarían los aciertos.
"""

import argparse
import json
import sys
from pathlib import Path

from drone_lab.control.check_flight import Results, report
from drone_lab.control.telemetry_log import TelemetryTrack

CAMERA_HZ = 15        # la que pide simulation/models/x500_mono_cam/model.sdf
MIN_FRAMES = 20       # frames con cada clase para creer que se ha visto de verdad
MAX_FALSE_RATIO = 0.01


def during_patrol(lines: list[dict], track: TelemetryTrack) -> list[dict]:
    rows = [(line, track.at(line["time_utc"])) for line in lines]
    return [line for line, row in rows if row and row["phase"] == "patrol"]


def check(metrics: dict, lines: list[dict], folder: Path, empty_world: bool) -> Results:
    processed = metrics["frames_processed"]
    results: Results = [("hay imágenes suficientes (> 30 s)", processed > 30 * CAMERA_HZ, f"{processed} frames")]
    if empty_world:
        # Control negativo: sin nada que detectar, todo lo detectado es falso.
        ratio = len(lines) / max(1, processed)
        return [*results, ("sin falsas detecciones (<= 1 %)", ratio <= MAX_FALSE_RATIO,
                           f"{len(lines)} de {processed} frames")]

    p95 = metrics["received_to_detected_ms"]["p95"]
    results += [
        ("la cámara mantiene su ritmo", metrics["camera_fps"] >= 0.9 * CAMERA_HZ,
         f"{metrics['camera_fps']} de {CAMERA_HZ} FPS"),
        ("se procesa casi todo (>= 95 %)", processed >= 0.95 * metrics["frames_received"],
         f"{processed} de {metrics['frames_received']} frames"),
        ("detecta antes del siguiente frame (p95)", p95 < 1000 / CAMERA_HZ,
         f"{p95} ms, límite {1000 / CAMERA_HZ:.0f} ms"),
    ]
    for label in ("persona", "vehiculo"):
        with_label = [line for line in lines if any(d["label"] == label for d in line["detections"])]
        images = [line["image"] for line in with_label if line["image"] and (folder / line["image"]).is_file()]
        results.append((f"detecta: {label}", len(with_label) >= MIN_FRAMES and bool(images),
                        f"{len(with_label)} frames, {len(images)} guardados"))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("telemetry", type=Path, help="CSV del mismo vuelo")
    parser.add_argument("--empty-world", action="store_true", help="no debe detectar nada")
    args = parser.parse_args()
    metrics = json.loads((args.folder / "metrics.json").read_text(encoding="utf-8"))
    lines = [json.loads(line) for line in
             (args.folder / "detections.jsonl").read_text(encoding="utf-8").splitlines()]
    patrol = during_patrol(lines, TelemetryTrack(args.telemetry))
    print(f"[INFO] {len(patrol)} frames con detecciones en patrulla, {len(lines) - len(patrol)} fuera de ella")
    return report(check(metrics, patrol, args.folder, args.empty_world))


if __name__ == "__main__":
    sys.exit(main())
