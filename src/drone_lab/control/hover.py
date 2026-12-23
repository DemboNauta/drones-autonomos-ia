"""Hito 1: despegar, mantenerse en el aire y aterrizar, registrando telemetría."""

import argparse
import asyncio
import logging
import sys
from datetime import datetime
from pathlib import Path

from .interface import DroneError
from .mavsdk_drone import MavsdkDrone
from .telemetry_log import TelemetryLog

log = logging.getLogger("hover")


async def fly(altitude_m: float, hover_s: float, csv_path: Path) -> None:
    drone = MavsdkDrone()
    try:
        await drone.connect()
        async with TelemetryLog(csv_path, drone.state) as telemetry:
            telemetry.phase = "preflight"
            await drone.wait_ready()
            try:
                telemetry.phase = "takeoff"
                await drone.takeoff(altitude_m)
                telemetry.phase = "hover"
                log.info("Manteniendo posición %.0f s", hover_s)
                await drone.hold(hover_s)
            except DroneError as error:
                # Se anota ya: si luego falla el aterrizaje, taparía la causa original.
                log.error("Vuelo interrumpido: %s", error)
                raise
            finally:
                # También si algo falla o se pulsa Ctrl+C: nunca dejarlo en el aire.
                if drone.state.armed:
                    telemetry.phase = "land"
                    await drone.land()
            telemetry.phase = "done"
    finally:
        await drone.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--altitude", type=float, default=10, help="metros (2-50)")
    parser.add_argument("--hover", type=float, default=20, help="segundos en el aire")
    parser.add_argument("--csv", type=Path, help="ruta del CSV de telemetría")
    args = parser.parse_args()
    if not 2 <= args.altitude <= 50:
        parser.error("--altitude debe estar entre 2 y 50 m")
    if not 0 < args.hover <= 600:
        parser.error("--hover debe estar entre 0 y 600 s")
    csv_path = args.csv or Path("data") / f"hover-{datetime.now():%Y%m%d-%H%M%S}.csv"

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        datefmt="%H:%M:%S")
    try:
        asyncio.run(fly(args.altitude, args.hover, csv_path))
    except DroneError as error:
        log.error("Misión fallida: %s", error)
        return 1
    except KeyboardInterrupt:
        log.warning("Cancelado por el usuario. Telemetría: %s", csv_path)
        return 130
    log.info("Vuelo completado. Telemetría: %s", csv_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
