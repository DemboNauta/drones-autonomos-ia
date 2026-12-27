"""Juzga un seguimiento comparándolo con la posición real del objeto en cada instante.

En `seguimiento.sdf` la persona camina en un círculo perfecto, así que su posición real sale de una
fórmula y del reloj del simulador, sin tener que grabarla.
"""

import argparse
import csv
import json
import math
import sys
import xml.etree.ElementTree as ET
from bisect import bisect
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from statistics import median

from drone_lab.control.check_flight import Results, report
from drone_lab.control.check_patrol import Rows, positions
from drone_lab.control.geo import Point
from drone_lab.events.check_events import MAX_ERROR_M, real_objects
from drone_lab.events.geolocate import centered_distance_m

MIN_SECONDS = 25           # de los 30 que se piden
MAX_AIM_ERROR_DEG = 10     # la cámara abarca 34 grados a cada lado
MAX_DISTANCE_ERROR_M = 2
SETTLE_S = 3               # al empezar, el dron gira y recupera lo que el objeto anduvo mientras lo observaba


def walker(world: Path) -> Callable[[float], Point]:
    """Devuelve la función "segundo del simulador -> [norte, este]" del objeto móvil del mundo."""
    model = next(m for m in ET.parse(world).iter("model") if m.get("name", "").startswith("movil_"))
    x, y, _, _, _, yaw = map(float, model.findtext("pose").split())
    plugin = model.find("plugin")
    speed = float(plugin.findtext("initial_linear").split()[0])
    turn = float(plugin.findtext("initial_angular").split()[2])
    radius = speed / turn
    center = (x - radius * math.sin(yaw), y + radius * math.cos(yaw))

    def position(sim_s: float) -> Point:
        angle = yaw + turn * sim_s
        return center[1] - radius * math.cos(angle), center[0] + radius * math.sin(angle)  # norte = y, este = x
    return position


def sim_clock(lines: list[dict]) -> Callable[[float], float]:
    """Hora Unix -> reloj del simulador, a partir de las imágenes, que llevan ambos."""
    unix = [datetime.fromisoformat(line["time_utc"]).timestamp() for line in lines]
    offsets = [line["sim_time_s"] - t for line, t in zip(lines, unix)]
    return lambda t: t + offsets[min(bisect(unix, t), len(unix) - 1)]


def check(rows: Rows, stops: list[dict], truth: Callable[[float], Point], altitude_m: float,
          still: dict[str, tuple[str, float, float]]) -> Results:
    """`truth` da la posición real del objeto móvil para una hora Unix."""
    chased = [s for s in stops if "follow" in s]
    if len(chased) != 1:
        return [("sigue al objeto móvil, una sola vez", False, f"{len(chased)} seguimientos")]
    follow = chased[0]["follow"]
    seconds = follow["end_s"] - follow["start_s"]
    errors = [math.dist((n, e), truth(t)) for t, n, e in follow["track"]]
    wanted, aims, distances = centered_distance_m(chased[0]["label"], altitude_m), [], []
    rows = [r for r in rows if r["latitude_deg"] and r["yaw_deg"]]
    for row, (north, east) in zip(rows, positions(rows)):
        if row["flight_mode"] != "OFFBOARD":
            continue
        time_s = datetime.fromisoformat(row["time_utc"]).timestamp()
        n, e = truth(time_s)
        bearing = math.degrees(math.atan2(e - east, n - north))
        if time_s <= follow["start_s"] + SETTLE_S:
            continue
        aims.append(abs((float(row["yaw_deg"]) - bearing + 180) % 360 - 180))
        distances.append(abs(math.dist((n, e), (north, east)) - wanted))
    walked = sum(math.dist(a[1:], b[1:]) for a, b in zip(follow["track"], follow["track"][1:]))
    visited = [name for name, (label, n, e) in still.items() if any(
        s["label"] == label and not s["moving"] and s["confirmed"]
        and math.dist((s["north_m"], s["east_m"]), (n, e)) <= MAX_ERROR_M for s in stops)]
    return [
        ("sigue al objeto móvil, una sola vez", bool(aims), f"{len(stops)} paradas en total"),
        (f"lo sigue al menos {MIN_SECONDS} s", seconds >= MIN_SECONDS,
         f"{seconds:.0f} s, {walked:.0f} m, fin por: {follow['reason']}"),
        ("no lo pierde de vista (>= 80 % de imágenes)", follow["seen"] >= 0.8 * follow["frames"],
         f"{follow['seen']} de {follow['frames']}"),
        (f"sabe dónde está (< {MAX_ERROR_M:.0f} m)", bool(errors) and max(errors) < MAX_ERROR_M,
         f"mediana {median(errors):.2f} m, peor {max(errors):.2f} m" if errors else "sin datos"),
        (f"le apunta (< {MAX_AIM_ERROR_DEG} grados) tras {SETTLE_S} s", max(aims, default=math.inf) < MAX_AIM_ERROR_DEG,
         f"peor desvío {max(aims, default=math.inf):.1f} grados"),
        (f"mantiene la distancia ({wanted:.1f} +- {MAX_DISTANCE_ERROR_M} m) tras {SETTLE_S} s",
         max(distances, default=math.inf) < MAX_DISTANCE_ERROR_M, f"peor desvío {max(distances, default=math.inf):.1f} m"),
        ("inspecciona lo quieto sin seguirlo", len(visited) == len(still), f"{len(visited)} de {len(still)}"),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--world", type=Path, required=True)
    parser.add_argument("--altitude", type=float, default=12, help="altura de vuelo de la ruta")
    args = parser.parse_args()
    with (args.folder / "telemetry.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    stops, lines = ([json.loads(line) for line in (args.folder / name).read_text(encoding="utf-8").splitlines()]
                    for name in ("telemetry.inspections.jsonl", "detections.jsonl"))
    if not lines:
        print("[FALLO] no se detectó nada en todo el vuelo")
        return 1
    position, clock = walker(args.world), sim_clock(lines)
    return report(check(rows, stops, lambda t: position(clock(t)), args.altitude, real_objects(args.world)))


if __name__ == "__main__":
    sys.exit(main())
