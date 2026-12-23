"""Guarda el estado del dron en CSV a ritmo fijo."""

import asyncio
import csv
import time
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from .interface import DroneState

COLUMNS = ["time_utc", "elapsed_s", "phase", *(f.name for f in fields(DroneState))]


class TelemetryLog:
    """Uso: `async with TelemetryLog(ruta, drone.state) as log: log.phase = "hover"`."""

    def __init__(self, path: Path, state: DroneState, rate_hz: float = 10) -> None:
        self.path = path
        self.phase = "init"  # etiqueta cada fila con la fase de la misión
        self._state = state
        self._period_s = 1 / rate_hz

    async def __aenter__(self) -> "TelemetryLog":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._file = self.path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, COLUMNS)
        self._writer.writeheader()
        self._start = time.monotonic()
        self._task = asyncio.create_task(self._run())
        return self

    async def __aexit__(self, *_: object) -> None:
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
        self._write_row()  # estado final, aunque caiga entre dos muestras
        self._file.close()

    async def _run(self) -> None:
        while True:
            self._write_row()
            self._file.flush()  # si algo se cuelga, lo volado queda en disco
            await asyncio.sleep(self._period_s)

    def _write_row(self) -> None:
        self._writer.writerow({
            "time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "elapsed_s": round(time.monotonic() - self._start, 3),
            "phase": self.phase,
            **asdict(self._state),
        })
