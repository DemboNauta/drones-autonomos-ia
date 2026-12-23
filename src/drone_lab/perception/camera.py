"""Recibe imágenes de la cámara simulada por gz-transport, la mensajería de Gazebo."""

import threading
import time
from dataclasses import dataclass

import numpy as np
from gz.msgs10.image_pb2 import Image
from gz.transport13 import Node


class CameraError(RuntimeError):
    """No hay cámara, o dejó de enviar imágenes."""


@dataclass(frozen=True)
class Frame:
    image: np.ndarray      # alto x ancho x 3, en BGR: el orden de color que usa OpenCV
    sim_time_s: float      # instante de captura, en el reloj del simulador
    received_at: float     # instante de llegada, en segundos Unix


class GazeboCamera:
    """Guarda solo la imagen más reciente.

    Si el detector va más lento que la cámara, se saltan imágenes. Una cola las conservaría
    todas, pero cada vez miraríamos más al pasado: mal asunto en un dron que se mueve.
    """

    def __init__(self) -> None:
        self._node = Node()
        self._ready = threading.Condition()
        self._latest: tuple[Image, float] | None = None
        self.reset_counters()

    def reset_counters(self) -> None:
        with self._ready:
            self._latest = None
            self.received = 0
            self.first_at: float | None = None
            self.last_at: float | None = None

    def open(self, timeout_s: float = 30) -> str:
        """Busca el topic de la cámara y se suscribe. Gazebo solo dibuja si alguien escucha."""
        end = time.monotonic() + timeout_s
        while time.monotonic() < end:
            topics = [t for t in self._node.topic_list() if t.endswith("/camera/image")]
            if topics:
                self._node.subscribe(Image, topics[0], self._on_image)
                return topics[0]
            time.sleep(0.5)
        raise CameraError(f"No aparece ninguna cámara en Gazebo tras {timeout_s:.0f} s")

    def read(self, timeout_s: float = 5) -> Frame:
        """Espera una imagen nueva y la devuelve; nunca repite la misma."""
        with self._ready:
            if not self._ready.wait_for(lambda: self._latest is not None, timeout_s):
                raise CameraError(f"{timeout_s:.0f} s sin recibir imágenes")
            message, received_at = self._latest
            self._latest = None
        rgb = np.frombuffer(message.data, np.uint8).reshape(message.height, message.width, 3)
        sim_time_s = message.header.stamp.sec + message.header.stamp.nsec / 1e9
        return Frame(np.ascontiguousarray(rgb[..., ::-1]), sim_time_s, received_at)

    def _on_image(self, message: Image) -> None:
        # La llama Gazebo desde otro hilo: debe ser breve.
        now = time.time()
        with self._ready:
            self._latest = (message, now)
            self.received += 1
            self.first_at = self.first_at or now
            self.last_at = now
            self._ready.notify()
