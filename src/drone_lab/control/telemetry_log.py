"""Guarda el estado del dron en CSV a ritmo fijo, y lo vuelve a leer."""

import asyncio
import bisect
import csv
import time
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path

from .interface import DroneState

POSE = ("latitude_deg", "longitude_deg", "relative_altitude_m", "yaw_deg", "pitch_deg", "roll_deg")
EMPTY = (None, "")  # sin dato, en memoria y en el CSV. Un 0.0 sí es un dato.
COLUMNS = ["time_utc", "elapsed_s", "phase", *(f.name for f in fields(DroneState))]


class TelemetryLog:
    """Uso: `async with TelemetryLog(ruta, drone.state) as log: log.phase = "hover"`."""

    def __init__(self, path: Path, state: DroneState, rate_hz: float = 10) -> None:
        self.path = path
        self.phase = "init"  # etiqueta cada fila con la fase de la misión
        self._state = state
        self._period_s = 1 / rate_hz
        self.track = TelemetryTrack()  # lo mismo, en memoria, para consultarlo en vuelo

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
        row = {
            "time_utc": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "elapsed_s": round(time.monotonic() - self._start, 3),
            "phase": self.phase,
            **asdict(self._state),
        }
        self._writer.writerow(row)
        self.track.append(row)


class TelemetryTrack:
    """Telemetría de un CSV, o de un vuelo en marcha, para saber cómo estaba el dron en un instante."""

    def __init__(self, path: Path | None = None) -> None:
        self.rows: list[dict] = []
        self._times: list[float] = []
        if path:
            with path.open(encoding="utf-8") as file:
                for row in csv.DictReader(file):
                    self.append(row)

    def append(self, row: dict) -> None:
        if row["relative_altitude_m"] not in EMPTY:
            self.rows.append(row)
            self._times.append(datetime.fromisoformat(row["time_utc"]).timestamp())

    @property
    def last_s(self) -> float:
        """Instante de la última fila, en segundos Unix."""
        return self._times[-1] if self._times else 0.0

    def pose_at(self, time_utc: str) -> dict[str, float] | None:
        """Posición y orientación en ese instante, interpolando entre las dos filas vecinas.

        A 10 Hz, la fila más cercana puede diferir 50 ms: girando deprisa son varios grados.
        """
        wanted = datetime.fromisoformat(time_utc).timestamp()
        i = bisect.bisect(self._times, wanted)
        if not 0 < i < len(self.rows) or self._times[i] - self._times[i - 1] > 0.5:
            return None
        before, after = self.rows[i - 1], self.rows[i]
        if any(row[name] in EMPTY for row in (before, after) for name in POSE):
            return None
        ratio = (wanted - self._times[i - 1]) / (self._times[i] - self._times[i - 1])
        pose = {}
        for name in POSE:
            start, change = float(before[name]), float(after[name]) - float(before[name])
            if name == "yaw_deg":
                change = (change + 180) % 360 - 180  # de 359 a 1 grados hay 2, no 358
            pose[name] = start + ratio * change
        return pose

    def at(self, time_utc: str, tolerance_s: float = 0.5) -> dict[str, str] | None:
        """Fila más cercana, o None si no hay ninguna suficientemente próxima."""
        wanted = datetime.fromisoformat(time_utc).timestamp()
        i = bisect.bisect(self._times, wanted)
        near = min(range(max(0, i - 1), min(len(self.rows), i + 1)),
                   key=lambda k: abs(self._times[k] - wanted), default=None)
        if near is None or abs(self._times[near] - wanted) > tolerance_s:
            return None
        return self.rows[near]
