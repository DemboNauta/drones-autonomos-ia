"""Prueba en vuelo: intenta saltarse un límite a propósito y deja que PX4 lo impida.

Usa el modo Offboard, en el que un programa manda la velocidad. Hace de "piloto descontrolado":
no deja de empujar hacia fuera. Una ruta normal no serviría, porque PX4 la rechaza en tierra.
"""

import argparse
import asyncio
import sys
from pathlib import Path

from mavsdk_grpc.offboard import VelocityNedYaw

from drone_lab.control.cli import log, run_flight
from drone_lab.control.interface import DroneError
from drone_lab.control.mavsdk_drone import GOING_DOWN, MavsdkDrone
from drone_lab.control.route import load_route
from drone_lab.control.telemetry_log import TelemetryLog

PUSH = {
    "fence": VelocityNedYaw(5.0, 0.0, 0.0, 0.0),      # hacia el norte
    "altitude": VelocityNedYaw(0.0, 0.0, -2.0, 0.0),  # hacia arriba (NED: negativo = subir)
}


async def fly(limit: str, route_path: Path, csv_path: Path) -> bool:
    route = load_route(route_path)
    drone = MavsdkDrone()
    try:
        await drone.connect()
        async with TelemetryLog(csv_path, drone.state) as telemetry:
            await drone.wait_ready()
            await drone.apply_limits(route.limits)
            await drone.takeoff(route.altitude_m)
            telemetry.phase = "breach"
            offboard = drone._system.offboard  # atajo solo para pruebas
            await offboard.set_velocity_ned(PUSH[limit])
            await offboard.start()
            log.info("Empujando contra el límite: %s", limit)
            # MAVSDK sigue repitiendo la consigna: PX4 debe imponerse sin nuestra ayuda.
            async with asyncio.timeout(60):
                while drone.state.flight_mode not in GOING_DOWN:
                    await asyncio.sleep(0.1)
            log.info("PX4 tomó el control: %s", drone.state.flight_mode)
            telemetry.phase = "return"
            await drone._wait_landed(120)
            telemetry.phase = "done"
            return True
    except TimeoutError:
        raise DroneError("PX4 no reaccionó en 60 s") from None
    finally:
        await drone.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("limit", choices=PUSH)
    parser.add_argument("--route", type=Path, default=Path("missions/perimetro.toml"))
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    sys.exit(run_flight(fly(args.limit, args.route, args.csv), args.csv))
