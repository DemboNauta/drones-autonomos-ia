"""Juzga los vuelos del hito 2 leyendo solo su CSV y la ruta pedida."""

import argparse
import csv
import math
import sys
from pathlib import Path

from .check_flight import Results, report
from .geo import Point, distance_to_edge, inside, to_offset
from .route import Route, load_route

Rows = list[dict[str, str]]


def positions(rows: Rows) -> list[Point]:
    """Posiciones en metros respecto a la primera fila, tomada en tierra antes de despegar."""
    latlon = [(float(r["latitude_deg"]), float(r["longitude_deg"])) for r in rows]
    return [to_offset(latlon[0], p) for p in latlon]


def closest_passes(track: list[Point], targets: list[Point], radius_m: float) -> list[float]:
    """Distancia mínima a cada punto, exigiendo que se visiten en orden."""
    result, start = [], 0
    for target in targets:
        distances = [math.dist(p, target) for p in track[start:]]
        hits = [i for i, d in enumerate(distances) if d <= radius_m]
        if not hits:
            result.append(min(distances, default=math.inf))
            continue
        # La visita acaba cuando el dron sale del radio; el siguiente punto se busca desde ahí.
        end = hits[0]
        while end < len(distances) and distances[end] <= radius_m:
            end += 1
        result.append(min(distances[hits[0]:end]))
        start += end
    return result


def check(rows: Rows, route: Route, scenario: str, laps: int = 1) -> Results:
    # Fuera las filas iniciales, aún sin telemetría completa.
    rows = [r for r in rows if r["latitude_deg"] and r["relative_altitude_m"] and r["armed"]]
    if not rows or not any(r["armed"] == "True" for r in rows):
        return [("el dron vuela", False, "nunca llegó a armarse")]
    track, limits = positions(rows), route.limits
    altitudes = [float(r["relative_altitude_m"]) for r in rows]
    top = max(altitudes)
    outside = max((distance_to_edge(p, limits.fence) for p in track if not inside(p, limits.fence)),
                  default=0.0)
    returning = [r for r in rows if r["flight_mode"] == "RETURN_TO_LAUNCH"]
    reached = max((int(r["waypoint"]) for r in rows if r["waypoint"]), default=0)
    total = len(route.path(laps))
    gaps = [float(b["elapsed_s"]) - float(a["elapsed_s"]) for a, b in zip(rows, rows[1:])]
    home_m, last = math.hypot(*track[-1]), rows[-1]

    results: Results = [
        ("PX4 vuelve a casa", bool(returning), f"{len(returning)} muestras en RETURN_TO_LAUNCH"),
        ("aterriza en casa (< 2 m) y desarma",
         home_m < 2 and last["landed_state"] == "ON_GROUND" and last["armed"] == "False",
         f"a {home_m:.2f} m, {last['landed_state']}, armado={last['armed']}"),
        ("telemetría sin huecos > 1 s", max(gaps) < 1, f"hueco máximo {max(gaps):.2f} s"),
    ]

    # Salvo que la prueba consista en romperlo, ningún límite se rebasa ni un centímetro.
    if scenario == "fence":
        results.append(("rebasa la geovalla, pero < 15 m", 0 < outside < 15, f"{outside:.1f} m fuera"))
    else:
        results.append(("siempre dentro de la geovalla", outside == 0, f"{outside:.1f} m fuera"))
    ceiling = limits.max_altitude_m
    if scenario == "altitude":
        results.append(("rebasa el techo, pero < 5 m", ceiling < top < ceiling + 5,
                        f"{top:.1f} m, techo {ceiling:g} m"))
    else:
        results.append(("siempre bajo el techo", top <= ceiling, f"{top:.1f} m, techo {ceiling:g} m"))

    if scenario == "patrol":
        flying = [p for p, r in zip(track, rows) if r["phase"] == "patrol"]
        passes = closest_passes(flying, route.path(laps), 1.5)
        results.append((f"pasa a < 1,5 m de los {total} puntos, en orden", max(passes) <= 1.5,
                        ", ".join(f"{d:.2f}" for d in passes) + " m"))
    if scenario in ("battery", "cancel", "takeover"):
        # En "takeover" se corta en la primera parada, que puede llegar antes del primer punto.
        least = 0 if scenario == "takeover" else 1
        results.append(("la ruta se corta antes del final", least <= reached < total, f"{reached} de {total} puntos"))
    if scenario == "battery" and returning:
        level = float(returning[0]["battery_percent"])
        results.append(("vuelve al llegar al umbral de batería",
                        limits.battery_land_percent < level <= limits.battery_return_percent + 1,
                        f"{level:.0f} %, umbral {limits.battery_return_percent:g} %"))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", choices=["patrol", "fence", "altitude", "battery", "cancel", "takeover"])
    parser.add_argument("csv", type=Path)
    parser.add_argument("--route", type=Path, default=Path("missions/perimetro.toml"))
    parser.add_argument("--laps", type=int, default=1)
    args = parser.parse_args()
    with args.csv.open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    return report(check(rows, load_route(args.route), args.scenario, args.laps))


if __name__ == "__main__":
    sys.exit(main())
