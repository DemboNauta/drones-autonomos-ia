"""Pasa YOLO por un vídeo grabado, a su velocidad real, y lo enseña en el navegador.

Si la detección no llega a todos los fotogramas se los salta, como haría en vuelo: nunca se retrasa.
Personas y vehículos usan los umbrales de las misiones; en gris, lo que YOLO ve sin llegar al suyo.
Los animales solo se detectan aquí: las misiones no reaccionan a ellos.
"""

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from .detector import COLORS, LABELS, MIN_CONFIDENCE, YoloDetector, annotate, confident

MAX_SKIP_S = 0.5  # con más retraso (disco lento, arranque), el vídeo se frena en vez de quedarse en negro
# Pájaro, gato, perro, caballo y vaca, juntos: desde el aire YOLO acierta más en que es un animal que en
# cuál. Sin ovejas, porque confunde con ellas los almendros en flor.
VIDEO_LABELS = LABELS | dict.fromkeys((14, 15, 16, 17, 19), "animal")
SURE = MIN_CONFIDENCE | {"animal": 0.5}
DOUBTFUL = {"persona": 0.4, "vehiculo": 0.4, "animal": 0.25}
VIDEO_COLORS = COLORS | {"animal": (122, 220, 109)}
GRAY = dict.fromkeys(SURE, (190, 190, 190))
PAGE = Path(__file__).with_suffix(".html")


class Player(threading.Thread):
    def __init__(self, video: Path, weights: Path, start: float) -> None:
        super().__init__(daemon=True)
        self._capture = cv2.VideoCapture(str(video))
        self._fps = self._capture.get(cv2.CAP_PROP_FPS)
        frames = self._capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not self._capture.isOpened() or not self._fps or not frames:
            raise SystemExit(f"No se puede abrir el vídeo {video}")
        self.duration = frames / self._fps
        self._detector = YoloDetector(weights, 960, DOUBTFUL, VIDEO_LABELS)
        self.seek_to: float | None = start
        self.paused = False
        self.jpeg = b""
        self.state = {"name": video.name, "duration": round(self.duration, 1), "second": start, "yolo_ms": 0,
                      "rate": 0, "people": 0, "vehicles": 0, "animals": 0, "doubtful": 0}
        self.ready = threading.Condition()

    def run(self) -> None:
        origin, done, rate = 0.0, 0, 0.0
        previous = time.monotonic()
        while True:
            if self.paused and self.seek_to is None:
                time.sleep(0.05)  # en pausa no se lee ni se detecta nada
                origin = time.monotonic() - done / self._fps
                continue
            if self.seek_to is not None:
                second, self.seek_to = min(max(self.seek_to, 0.0), self.duration - 1), None
                self._capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
                done, origin = int(second * self._fps), time.monotonic() - second
            # Fotograma que toca ahora: se descartan los que ya han pasado.
            late = time.monotonic() - origin - done / self._fps - MAX_SKIP_S
            origin += max(0.0, late)
            target = max(int((time.monotonic() - origin) * self._fps), done + 1)
            alive = True
            while alive and done < target:
                alive = self._capture.grab()
                done += 1
            ok, image = self._capture.retrieve() if alive else (False, None)
            if not ok:
                self.seek_to = 0.0  # fin: vuelve a empezar
                continue
            time.sleep(max(0.0, origin + done / self._fps - time.monotonic()))

            begin = time.monotonic()
            found = self._detector.detect(image)
            took_ms = (time.monotonic() - begin) * 1000
            sure = confident(found, SURE)
            image = annotate(image, [d for d in found if d not in sure], GRAY)
            image = cv2.resize(annotate(image, sure, VIDEO_COLORS), (1280, 720), interpolation=cv2.INTER_AREA)
            now = time.monotonic()
            rate = 0.9 * rate + 0.1 / max(now - previous, 1e-3)
            previous = now
            self.state = self.state | {
                "second": round(done / self._fps, 1), "yolo_ms": round(took_ms), "rate": round(rate),
                "people": sum(d.label == "persona" for d in sure),
                "vehicles": sum(d.label == "vehiculo" for d in sure),
                "animals": sum(d.label == "animal" for d in sure), "doubtful": len(found) - len(sure)}
            jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
            with self.ready:
                self.jpeg = jpeg
                self.ready.notify_all()


def make_handler(player: Player) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path = self.path.partition("?")[0]
            if path == "/":
                self._send("text/html; charset=utf-8", PAGE.read_bytes())
            elif path == "/state":
                state = player.state | {"paused": player.paused, "ready": bool(player.jpeg)}
                self._send("application/json", json.dumps(state).encode())
            elif path == "/stream":
                self._stream()
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            path, _, query = self.path.partition("?")
            if path == "/pause":
                player.paused = not player.paused
            elif path == "/seek":
                try:
                    player.seek_to = float(query)
                except ValueError:
                    return self.send_error(400)
            else:
                return self.send_error(404)
            self._send("text/plain", b"ok")

        def _send(self, kind: str, body: bytes) -> None:
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _stream(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.end_headers()
            try:
                self.wfile.write(b"--frame\r\n")
                jpeg = b""
                while True:
                    with player.ready:
                        # Sin imagen nueva (pausa) repite la última: el navegador no pinta una hasta que
                        # empieza la siguiente, y se quedaría una por detrás.
                        player.ready.wait_for(lambda: player.jpeg is not jpeg, timeout=0.3)
                        jpeg = player.jpeg
                    if not jpeg:
                        continue
                    self.wfile.write(b"Content-Type: image/jpeg\r\nContent-Length: " + str(len(jpeg)).encode()
                                     + b"\r\n\r\n" + jpeg + b"\r\n--frame\r\n")
            except (BrokenPipeError, ConnectionResetError):
                pass  # se cerró la pestaña

        def log_message(self, *_: object) -> None:
            pass

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("--weights", type=Path, default=Path("simulation/assets/yolo26m.pt"))
    parser.add_argument("--start", type=float, default=0.0, help="segundo por el que empezar")
    args = parser.parse_args()
    player = Player(args.video, args.weights, args.start)
    player.start()
    ThreadingHTTPServer(("0.0.0.0", 8090), make_handler(player)).serve_forever()


if __name__ == "__main__":
    main()
