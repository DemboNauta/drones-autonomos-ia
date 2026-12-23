"""Recorrer un perímetro y volver a casa dentro de unos límites de seguridad (hito 2).

Con --react, además se para a mirar de cerca lo que la percepción va encontrando (hito 5).
"""

import argparse
import sys
import time
from datetime import datetime
from pathlib import Path

from drone_lab.autonomy.reaction import FEED_TIMEOUT_S, Inspector
from drone_lab.perception.feed import DetectionFeed

from .cli import log, run_flight
from .interface import Drone, DroneError
from .mavsdk_drone import MavsdkDrone
from .route import Route, load_route
from .telemetry_log import TelemetryLog


async def follow_route(drone: Drone, telemetry: TelemetryLog, inspector: Inspector | None, timeout_s: float) -> bool:
    """Espera al fin de la ruta y, si hay inspector, la interrumpe para cada parada."""
    interrupt = inspector.should_interrupt if inspector else None
    end = time.monotonic() + timeout_s
    while (completed := await drone.wait_route_end(end - time.monotonic(), interrupt)) is None:
        start = time.monotonic()
        telemetry.phase = "inspect"
        await inspector.inspect_pending()
        await drone.resume_route()
        telemetry.phase = "patrol"
        end += time.monotonic() - start  # las paradas no gastan el tiempo de la ruta
    return completed


async def fly(route: Route, laps: int, csv_path: Path, react: bool = False) -> bool:
    drone = MavsdkDrone()
    feed = DetectionFeed()
    inspector = None
    try:
        if react:
            await feed.open()
        await drone.connect()
        async with TelemetryLog(csv_path, drone.state) as telemetry:
            telemetry.phase = "preflight"
            await drone.wait_ready()
            # Antes de armar: si PX4 no acepta los límites o la ruta, no se vuela.
            await drone.apply_limits(route.limits)
            await drone.upload_route(route.path(laps), route.altitude_m, route.speed_m_s, route.hold_s)
            if react:
                if not feed.frames or feed.silence_s > FEED_TIMEOUT_S:
                    raise DroneError("La percepción no envía nada: con --react tiene que estar en marcha")
                inspector = Inspector(drone, route, laps, feed, telemetry.track,
                                      csv_path.with_suffix(".inspections.jsonl"))
            completed = False
            try:
                telemetry.phase = "takeoff"
                await drone.takeoff(route.altitude_m)
                telemetry.phase = "patrol"
                length = route.length_m(laps)
                log.info("Patrulla '%s': %d vuelta(s), %.0f m", route.name, laps, length)
                await drone.start_route()
                # Margen amplio: frenar y girar en cada esquina lleva tiempo.
                completed = await follow_route(
                    drone, telemetry, inspector, timeout_s=60 + 4 * length / route.speed_m_s)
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
        feed.close()
        await drone.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--route", type=Path, default=Path("missions/perimetro.toml"))
    parser.add_argument("--laps", type=int, default=1, help="vueltas al perímetro (1-20)")
    parser.add_argument("--csv", type=Path, help="ruta del CSV de telemetría")
    parser.add_argument("--react", action="store_true", help="parar a mirar lo que detecte la percepción")
    args = parser.parse_args()
    if not 1 <= args.laps <= 20:
        parser.error("--laps debe estar entre 1 y 20")
    try:
        route = load_route(args.route)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    csv_path = args.csv or Path("data") / f"patrol-{datetime.now():%Y%m%d-%H%M%S}.csv"
    return run_flight(fly(route, args.laps, csv_path, args.react), csv_path)


if __name__ == "__main__":
    sys.exit(main())
