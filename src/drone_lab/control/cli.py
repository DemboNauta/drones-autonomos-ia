"""Envoltorio común de los programas de vuelo: logs y códigos de salida."""

import asyncio
import logging
from collections.abc import Coroutine
from pathlib import Path

from .interface import DroneError

log = logging.getLogger("flight")

OK, FAILED, CUT_SHORT, CANCELLED = 0, 1, 2, 130


def run_flight(flight: Coroutine[None, None, bool], csv_path: Path) -> int:
    """Ejecuta un vuelo que devuelve True si completó su misión."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    try:
        completed = asyncio.run(flight)
    except DroneError as error:
        log.error("Misión fallida: %s", error)
        return FAILED
    except KeyboardInterrupt:
        log.warning("Cancelado por el usuario. Telemetría: %s", csv_path)
        return CANCELLED
    if not completed:
        log.warning("PX4 interrumpió la misión y aterrizó. Telemetría: %s", csv_path)
        return CUT_SHORT
    log.info("Vuelo completado. Telemetría: %s", csv_path)
    return OK
