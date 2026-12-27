"""Pasa YOLO por un vídeo grabado, a su velocidad real, y lo enseña en el navegador.

Si la detección no llega a todos los fotogramas se los salta, como haría en vuelo: nunca se retrasa.
Naranja: persona aceptada con el umbral de las misiones. Gris: YOLO duda (entre 40 % y ese umbral).
"""

import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2

from .detector import MIN_CONFIDENCE, YoloDetector, annotate, confident

MAX_SKIP_S = 0.5  # con más retraso (disco lento, arranque), el vídeo se frena en vez de quedarse en negro
DOUBTFUL = {label: 0.4 for label in MIN_CONFIDENCE}
GRAY = {label: (190, 190, 190) for label in MIN_CONFIDENCE}
PAGE = """<!doctype html><meta charset="utf-8"><title>Detección en vídeo real</title>
<style>body{{margin:0;background:#111;color:#ddd;font:16px sans-serif;text-align:center}}
img{{max-width:100%;max-height:88vh}}input{{width:80%}}</style>
<img src="/stream"><br>
<input type="range" min="0" max="{duration}" value="{start}" oninput="t.textContent=this.value+' s'"
 onchange="fetch('/seek?'+this.value)"> <span id="t">ir a…</span>
<p>Naranja: persona aceptada (70 % o más). Azul: vehículo. Gris: dudosa (40-70 %).</p>"""


class Player(threading.Thread):
    def __init__(self, video: Path, weights: Path, start: float) -> None:
        super().__init__(daemon=True)
        self._capture = cv2.VideoCapture(str(video))
        self._fps = self._capture.get(cv2.CAP_PROP_FPS)
        frames = self._capture.get(cv2.CAP_PROP_FRAME_COUNT)
        if not self._capture.isOpened() or not self._fps or not frames:
            raise SystemExit(f"No se puede abrir el vídeo {video}")
        self.duration = frames / self._fps
        self._detector = YoloDetector(weights, 960, DOUBTFUL)
        self.seek_to: float | None = start
        self.jpeg = b""
        self.ready = threading.Condition()

    def run(self) -> None:
        origin, done, rate = 0.0, 0, 0.0
        previous = time.monotonic()
        while True:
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
            sure = confident(found)
            image = annotate(image, [d for d in found if d not in sure], GRAY)
            image = cv2.resize(annotate(image, sure), (1280, 720), interpolation=cv2.INTER_AREA)
            now = time.monotonic()
            rate = 0.9 * rate + 0.1 / max(now - previous, 1e-3)
            previous = now
            text = f"{done / self._fps:5.1f} s   YOLO {took_ms:.0f} ms   {rate:.0f} img/s"
            cv2.putText(image, text, (12, 708), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 4)
            cv2.putText(image, text, (12, 708), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)
            jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
            with self.ready:
                self.jpeg = jpeg
                self.ready.notify_all()


def make_handler(player: Player, start: float) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            path, _, query = self.path.partition("?")
            if path == "/":
                self._send("text/html; charset=utf-8",
                           PAGE.format(duration=int(player.duration), start=int(start)).encode())
            elif path == "/seek":
                try:
                    player.seek_to = float(query)
                except ValueError:
                    return self.send_error(400)
                self._send("text/plain", b"ok")
            elif path == "/stream":
                self._stream()
            else:
                self.send_error(404)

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
                while True:
                    with player.ready:
                        player.ready.wait()
                        jpeg = player.jpeg
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                                     + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")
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
    ThreadingHTTPServer(("0.0.0.0", 8090), make_handler(player, args.start)).serve_forever()


if __name__ == "__main__":
    main()
