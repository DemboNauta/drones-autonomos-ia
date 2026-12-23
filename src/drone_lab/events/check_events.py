"""Juzga los eventos de una misión comparándolos con la posición real de cada objeto del mundo.

En un vuelo real no se podría: aquí el simulador sabe dónde ha puesto cada cosa.
"""

import argparse
import math
import sqlite3
import sys
import xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path

from drone_lab.control.check_flight import Results, report

MAX_ERROR_M = 2.0


def real_objects(world: Path) -> dict[str, tuple[str, float, float]]:
    """Nombre -> (etiqueta, norte, este), de los <include> llamados persona_N o vehiculo_N."""
    objects = {}
    for include in ET.parse(world).iter("include"):
        name = include.findtext("name", "")
        label = name.split("_")[0]
        if label in ("persona", "vehiculo"):
            east, north = map(float, include.findtext("pose").split()[:2])  # Gazebo: x = este
            objects[name] = (label, north, east)
    return objects


def check(objects: dict[str, tuple[str, float, float]], mission: sqlite3.Row,
          events: list[sqlite3.Row], folder: Path) -> Results:
    # Cada evento se atribuye al objeto real más cercano de su clase.
    found: dict[str, list[float]] = {name: [] for name in objects}
    strays = []
    for e in events:
        options = [(math.dist((e["north_m"], e["east_m"]), (n, east)), name)
                   for name, (label, n, east) in objects.items() if label == e["label"]]
        error, name = min(options, default=(math.inf, ""))
        if error <= MAX_ERROR_M:
            found[name].append(error)
        else:
            strays.append(f"E{e['number']} a {error:.1f} m")
    missing = [name for name, errors in found.items() if not errors]
    repeated = [name for name, errors in found.items() if len(errors) > 1]
    errors = [error for list_ in found.values() for error in list_]
    texts = [(folder / name).read_text(encoding="utf-8") for name in ("report.md", "report.html")]
    images = [e["image"] for e in events if e["image"] and (folder / e["image"]).is_file()]
    return [
        ("misión registrada como completada", mission["completed"] == 1,
         f"{mission['points_reached']} de {mission['points_total']} puntos"),
        ("encuentra todos los objetos", not missing,
         f"{len(objects) - len(missing)} de {len(objects)}" + (f", faltan {missing}" if missing else "")),
        ("un solo evento por objeto", not repeated, ", ".join(repeated) or "sin repetidos"),
        (f"ningún evento a más de {MAX_ERROR_M:.0f} m de un objeto real", not strays,
         ", ".join(strays) or (f"error medio {sum(errors) / len(errors):.2f} m, peor {max(errors):.2f} m"
                               if errors else "sin eventos")),
        ("todos los eventos tienen captura", len(images) == len(events), f"{len(images)} de {len(events)}"),
        ("el parte recoge todos los eventos",
         all(f"E{e['number']} · " in text for e in events for text in texts)
         and all(("Sin eventos" in text) == (not events) for text in texts), "Markdown y HTML"),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("db", type=Path)
    parser.add_argument("--world", type=Path, help="mundo .sdf; sin él, no debe haber eventos")
    args = parser.parse_args()
    with closing(sqlite3.connect(args.db)) as db:
        db.row_factory = sqlite3.Row
        mission = db.execute("SELECT * FROM missions WHERE name = ?", (args.folder.name,)).fetchone()
        events = db.execute("SELECT * FROM events WHERE mission = ? ORDER BY number", (args.folder.name,)).fetchall()
    if mission is None:
        print(f"[FALLO] la misión {args.folder.name} no está en {args.db}")
        return 1
    return report(check(real_objects(args.world) if args.world else {}, mission, events, args.folder))


if __name__ == "__main__":
    sys.exit(main())
