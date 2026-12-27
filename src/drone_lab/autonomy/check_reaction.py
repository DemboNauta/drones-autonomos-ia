"""Juzga las paradas del hito 5 con la telemetría, el registro de paradas y la posición real de cada objeto."""

import argparse
import csv
import json
import math
import sys
from datetime import datetime
from pathlib import Path

from drone_lab.control.check_flight import Results, report
from drone_lab.control.check_patrol import Rows, positions
from drone_lab.control.mavsdk_drone import GOING_DOWN
from drone_lab.events.check_events import MAX_ERROR_M, real_objects

MAX_AIM_ERROR_DEG = 10   # la cámara abarca 34 grados a cada lado


def aim_errors(rows: Rows, stop: dict, target: tuple[float, float]) -> list[float]:
    """Grados entre hacia dónde mira el dron y dónde está de verdad el objeto, durante una parada."""
    errors = []
    for row, (north, east) in zip(rows, positions(rows)):
        if stop["observe_start_s"] <= datetime.fromisoformat(row["time_utc"]).timestamp() <= stop["observe_end_s"]:
            bearing = math.degrees(math.atan2(target[1] - east, target[0] - north))
            errors.append(abs((float(row["yaw_deg"]) - bearing + 180) % 360 - 180))
    return errors


def check_stops(rows: Rows, stops: list[dict], objects: dict[str, tuple[str, float, float]]) -> Results:
    rows = [r for r in rows if r["latitude_deg"] and r["yaw_deg"]]
    if not objects:
        return [("no se para sin motivo", not stops, f"{len(stops)} paradas")]
    visits: dict[str, int] = dict.fromkeys(objects, 0)
    strays, aims = [], []
    for i, stop in enumerate(stops, 1):
        here = (stop["north_m"], stop["east_m"])
        error, name = min(((math.dist(here, (n, e)), name) for name, (label, n, e) in objects.items()
                           if label == stop["label"]), default=(math.inf, ""))
        if error > MAX_ERROR_M:
            strays.append(f"parada {i} a {error:.1f} m")
            continue
        visits[name] += 1
        aims.append(max(aim_errors(rows, stop, objects[name][1:]), default=math.inf))
    missing = [name for name, count in visits.items() if not count]
    repeated = [name for name, count in visits.items() if count > 1]
    return [
        ("se para ante cada objeto", not missing,
         f"{len(objects) - len(missing)} de {len(objects)}" + (f", faltan {missing}" if missing else "")),
        ("una sola parada por objeto", not repeated, ", ".join(repeated) or "sin repetidas"),
        ("ninguna parada ante la nada", not strays, ", ".join(strays) or "todas junto a un objeto real"),
        (f"mira al objeto (< {MAX_AIM_ERROR_DEG} grados)", bool(aims) and max(aims) < MAX_AIM_ERROR_DEG,
         f"peor desvío {max(aims, default=math.inf):.1f} grados"),
        ("no persigue a nada quieto", not any("follow" in s for s in stops), "todos los objetos están quietos"),
        ("llega y confirma en todas", all(s["arrived"] and s["confirmed"] for s in stops),
         f"{sum(s['confirmed'] for s in stops)} confirmadas, {sum(s['arrived'] for s in stops)} con llegada, "
         f"de {len(stops)}"),
    ]


def check_takeover(rows: Rows) -> Results:
    """Se ordenó volver a casa en plena parada: el programa no debe quitarle el mando a PX4."""
    first = next((i for i, r in enumerate(rows) if r["flight_mode"] in GOING_DOWN), None)
    if first is None:
        return [("PX4 toma el mando", False, "nunca pasó a volver")]
    later = {r["flight_mode"] for r in rows[first:] if r["armed"] == "True"}
    return [
        ("la vuelta empieza durante una parada", rows[first]["phase"] in ("inspect", "patrol")
         and any(r["phase"] == "inspect" for r in rows[max(0, first - 20):first + 1]), f"fase {rows[first]['phase']}"),
        ("nadie le quita el mando a PX4", later <= set(GOING_DOWN), f"modos hasta tierra: {', '.join(sorted(later))}"),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--world", type=Path, help="mundo .sdf; sin él, no debe haber paradas")
    parser.add_argument("--takeover", action="store_true", help="vuelo en el que se fuerza la vuelta")
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    if args.takeover:
        return report(check_takeover(rows))
    lines = args.csv.with_suffix(".inspections.jsonl").read_text(encoding="utf-8").splitlines()
    return report(check_stops(rows, [json.loads(line) for line in lines],
                              real_objects(args.world) if args.world else {}))


if __name__ == "__main__":
    sys.exit(main())
