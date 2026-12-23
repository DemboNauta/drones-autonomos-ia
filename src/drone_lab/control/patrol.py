"""Hito 2: recorrer un perímetro y volver a casa dentro de unos límites de seguridad."""

import argparse
import sys
from datetime import datetime
from pathlib import Path

from .cli import log, run_flight
from .interface import DroneError
from .mavsdk_drone import MavsdkDrone
from .route import Route, load_route
from .telemetry_log import TelemetryLog


async def fly(route: Route, laps: int, csv_path: Path) -> bool:
    drone = MavsdkDrone()
    try:
        await drone.connect()
        async with TelemetryLog(csv_path, drone.state) as telemetry:
            telemetry.phase = "preflight"
            await drone.wait_ready()
            # Antes de armar: si PX4 no acepta los límites o la ruta, no se vuela.
            await drone.apply_limits(route.limits)
            await drone.upload_route(route.path(laps), route.altitude_m, route.speed_m_s, route.hold_s)
            completed = False
            try:
                telemetry.phase = "takeoff"
                await drone.takeoff(route.altitude_m)
                telemetry.phase = "patrol"
                length = route.length_m(laps)
                log.info("Patrulla '%s': %d vuelta(s), %.0f m", route.name, laps, length)
                await drone.start_route()
                # Margen amplio: frenar y girar en cada esquina lleva tiempo.
                completed = await drone.wait_route_end(timeout_s=60 + 4 * length / route.speed_m_s)
            except DroneError as error:
                log.error("Vuelo interrumpido: %s", error)
                raise
            finally:
                # A casa siempre: al terminar, con Ctrl+C, o si PX4 ya ha empezado a volver.
                if drone.state.armed:
                    telemetry.phase = "return"
                    await drone.return_home()
            telemetry.phase = "done"
            return completed
    finally:
        await drone.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("missions/perimetro.toml"))
    parser.add_argument("--laps", type=int, default=1, help="vueltas al perímetro (1-20)")
    parser.add_argument("--csv", type=Path, help="ruta del CSV de telemetría")
    args = parser.parse_args()
    if not 1 <= args.laps <= 20:
        parser.error("--laps debe estar entre 1 y 20")
    try:
        route = load_route(args.route)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    csv_path = args.csv or Path("data") / f"patrol-{datetime.now():%Y%m%d-%H%M%S}.csv"
    return run_flight(fly(route, args.laps, csv_path), csv_path)


if __name__ == "__main__":
    sys.exit(main())
