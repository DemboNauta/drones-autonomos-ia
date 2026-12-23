"""Juzga un vuelo del hito 1 leyendo solo su CSV.

Está separado de `hover` a propósito: el código que vuela no se pone su propia nota.
"""

import csv
import math
import sys
from pathlib import Path

METERS_PER_DEGREE = 111_320  # un grado de latitud; el de longitud se encoge con el coseno


def check(rows: list[dict[str, str]], altitude_m: float, hover_s: float) -> list[tuple[str, bool, str]]:
    """Devuelve una lista de (criterio, superado, medida)."""
    hover = [r for r in rows if r["phase"] == "hover"]
    if not hover:
        return [("hay fase de vuelo estacionario", False, "ninguna fila 'hover'")]

    altitudes = [float(r["relative_altitude_m"]) for r in hover]
    worst = max(abs(a - altitude_m) for a in altitudes)
    duration = float(hover[-1]["elapsed_s"]) - float(hover[0]["elapsed_s"])

    lat0, lon0 = float(hover[0]["latitude_deg"]), float(hover[0]["longitude_deg"])
    drift = max(
        math.hypot(
            (float(r["latitude_deg"]) - lat0) * METERS_PER_DEGREE,
            (float(r["longitude_deg"]) - lon0) * METERS_PER_DEGREE * math.cos(math.radians(lat0)),
        )
        for r in hover
    )
    gaps = [float(b["elapsed_s"]) - float(a["elapsed_s"]) for a, b in zip(rows, rows[1:])]
    last = rows[-1]

    return [
        ("altura estable (error < 1 m)", worst < 1.0,
         f"{min(altitudes):.2f}-{max(altitudes):.2f} m, objetivo {altitude_m:.0f} m"),
        ("tiempo en el aire", duration >= hover_s - 0.5, f"{duration:.1f} s de {hover_s:.0f} s"),
        ("deriva horizontal < 1 m", drift < 1.0, f"{drift:.2f} m"),
        ("armado durante el vuelo", all(r["armed"] == "True" for r in hover), f"{len(hover)} muestras"),
        ("termina en tierra y desarmado",
         last["landed_state"] == "ON_GROUND" and last["armed"] == "False",
         f"{last['landed_state']}, armado={last['armed']}, {float(last['relative_altitude_m']):.2f} m"),
        ("telemetría sin huecos > 1 s", max(gaps) < 1.0, f"hueco máximo {max(gaps):.2f} s, {len(rows)} filas"),
    ]


def main() -> int:
    path, altitude_m, hover_s = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
    with path.open(encoding="utf-8") as file:
        results = check(list(csv.DictReader(file)), altitude_m, hover_s)
    for name, passed, measured in results:
        print(f"[{'OK' if passed else 'FALLO'}] {name}: {measured}")
    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
