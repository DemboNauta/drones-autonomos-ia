"""Enlace en vivo percepción -> control: un mensaje UDP con JSON por cada imagen procesada.

UDP no espera ni reintenta: si nadie escucha, la percepción ni se entera, y si se pierde un mensaje
llega otro enseguida. Se envían también las imágenes sin detecciones: así, el silencio significa
"la percepción ha muerto" y no "no hay nada que ver".

Este módulo no importa ni YOLO ni Gazebo: la imagen de control no los tiene.
"""

import asyncio
import json
import socket
import time
from collections import deque

# Los contenedores comparten la red del simulador, así que localhost es el mismo para todos.
ADDRESS = ("127.0.0.1", 47001)


class FeedSender:
    def __init__(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, line: dict) -> None:
        self._socket.sendto(json.dumps(line).encode(), ADDRESS)


class DetectionFeed(asyncio.DatagramProtocol):
    """Lado que escucha. Guarda las imágenes recibidas hasta que alguien las recoge de `pending`."""

    def __init__(self) -> None:
        self.pending: deque[dict] = deque(maxlen=150)  # 10 s a 15 FPS; lo más viejo ya no sirve
        self.frames = 0
        self._last_at = time.monotonic()
        self._transport: asyncio.DatagramTransport | None = None

    async def open(self) -> None:
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(lambda: self, local_addr=ADDRESS)

    def datagram_received(self, data: bytes, _: tuple) -> None:
        self.pending.append(json.loads(data))
        self.frames += 1
        self._last_at = time.monotonic()

    @property
    def silence_s(self) -> float:
        return time.monotonic() - self._last_at

    def close(self) -> None:
        if self._transport:
            self._transport.close()
