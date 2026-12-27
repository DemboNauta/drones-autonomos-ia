"""Detección de personas y vehículos con YOLO."""

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

# YOLO viene entrenado con las 80 clases de COCO. Nos quedamos con estas y las agrupamos.
LABELS = {0: "persona", 2: "vehiculo", 3: "vehiculo", 5: "vehiculo", 7: "vehiculo"}
# Ajustado en este simulador: YOLO da hasta 0,68 de "persona" a la sombra del propio dron, y 0,80
# o más a las personas que se ven enteras. Con otra cámara u otro escenario hay que volver a medir.
MIN_CONFIDENCE = {"persona": 0.7, "vehiculo": 0.4}
COLORS = {"persona": (60, 170, 255), "vehiculo": (255, 170, 60)}  # BGR


@dataclass(frozen=True)
class Detection:
    label: str                        # "persona" o "vehiculo"
    coco_class: str                   # clase original: "person", "car", "truck"...
    confidence: float                 # 0-1
    box: tuple[int, int, int, int]    # x1, y1, x2, y2 en píxeles


class YoloDetector:
    def __init__(self, weights: Path, image_size: int, min_confidence: dict[str, float] = MIN_CONFIDENCE,
                 labels: dict[int, str] = LABELS) -> None:
        self._model = YOLO(weights)
        self._min_confidence = min_confidence
        self._labels = labels
        # quantize=16: números de 16 bits, más rápido en GPU y sin diferencia práctica al detectar.
        self._options = dict(conf=min(min_confidence.values()), imgsz=image_size, classes=list(labels),
                             device=0, quantize=16, verbose=False)

    def detect(self, image: np.ndarray) -> list[Detection]:
        result = self._model.predict(image, **self._options)[0]
        detections = [
            Detection(self._labels[int(c)], result.names[int(c)], float(conf), tuple(int(v) for v in box))
            for box, conf, c in zip(result.boxes.xyxy.tolist(), result.boxes.conf.tolist(),
                                    result.boxes.cls.tolist())
        ]
        return merge_duplicates(confident(detections, self._min_confidence))


def confident(detections: list[Detection], min_confidence: dict[str, float] = MIN_CONFIDENCE) -> list[Detection]:
    return [d for d in detections if d.confidence >= min_confidence[d.label]]


def overlap(a: Detection, b: Detection) -> float:
    """Qué parte del recuadro más pequeño queda dentro del otro, de 0 a 1.

    No se usa IoU (superficie común entre total) porque puntúa bajo cuando un recuadro abarca el
    coche entero y otro solo medio: así se coló un vehículo duplicado.
    """
    width = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])
    height = min(a.box[3], b.box[3]) - max(a.box[1], b.box[1])
    if width <= 0 or height <= 0:
        return 0.0
    area_a, area_b = ((d.box[2] - d.box[0]) * (d.box[3] - d.box[1]) for d in (a, b))
    return width * height / min(area_a, area_b)


def merge_duplicates(detections: list[Detection], max_overlap: float = 0.8) -> list[Detection]:
    """YOLO puede dar el mismo vehículo como "car" y "truck" a la vez: queda la más segura."""
    kept: list[Detection] = []
    for d in sorted(detections, key=lambda d: d.confidence, reverse=True):
        if all(d.label != k.label or overlap(d, k) < max_overlap for k in kept):
            kept.append(d)
    return kept


def annotate(image: np.ndarray, detections: list[Detection], colors: dict = COLORS) -> np.ndarray:
    output = image.copy()
    for d in detections:
        x1, y1, x2, y2 = d.box
        cv2.rectangle(output, (x1, y1), (x2, y2), colors[d.label], 2)
        text = f"{d.label} {d.confidence:.0%}"
        (width, height), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
        top = max(y1, height + 10)  # que la etiqueta no se salga por arriba
        cv2.rectangle(output, (x1, top - height - 10), (x1 + width + 6, top), colors[d.label], -1)
        cv2.putText(output, text, (x1 + 3, top - 5), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (20, 20, 20), 2)
    return output
