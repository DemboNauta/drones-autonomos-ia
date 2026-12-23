"""Lee una patrulla de un archivo TOML y rechaza las que no son seguras."""

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .geo import Point, distance_to_edge, inside

# Holgura entre la ruta y los límites: con viento o al frenar, el dron se desvía algo.
FENCE_MARGIN_M = 5.0
ALTITUDE_MARGIN_M = 3.0


@dataclass(frozen=True)
class Limits:
    fence: list[Point]
    max_altitude_m: float
    return_altitude_m: float
    battery_return_percent: float
    battery_land_percent: float


@dataclass(frozen=True)
class Route:
    name: str
    altitude_m: float
    speed_m_s: float
    hold_s: float
    waypoints: list[Point]
    limits: Limits

    def path(self, laps: int = 1) -> list[Point]:
        """Puntos a recorrer. Cada vuelta termina donde empezó, para cerrar el perímetro."""
        return self.waypoints * laps + self.waypoints[:1]

    def length_m(self, laps: int = 1) -> float:
        points = [(0.0, 0.0), *self.path(laps), (0.0, 0.0)]
        return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def load_route(path: Path) -> Route:
    with path.open("rb") as file:
        data = tomllib.load(file)
    try:
        limits = data.pop("limits")
        limits["fence"] = [(float(n), float(e)) for n, e in limits["fence"]]
        data["waypoints"] = [(float(n), float(e)) for n, e in data["waypoints"]]
        route = Route(**data, limits=Limits(**limits))
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"{path}: formato incorrecto: {error}") from error
    problems = find_problems(route)
    if problems:
        raise ValueError(f"{path}: ruta no segura:\n- " + "\n- ".join(problems))
    return route


def find_problems(route: Route) -> list[str]:
    """Todos los motivos para no volar esta ruta. Lista vacía = segura."""
    limits, problems = route.limits, []
    if len(route.waypoints) < 3:
        problems.append("un perímetro necesita al menos 3 puntos")
    if len(limits.fence) < 3:
        return [*problems, "la geovalla necesita al menos 3 puntos"]
    if not 0 < route.speed_m_s <= 12:
        problems.append("speed_m_s debe estar entre 0 y 12")
    if route.hold_s < 0:
        problems.append("hold_s no puede ser negativo")
    for name, altitude in (("altitude_m", route.altitude_m), ("return_altitude_m", limits.return_altitude_m)):
        # La de retorno también cuenta: si supera el techo, volver a casa lo rompe.
        if not 2 <= altitude <= limits.max_altitude_m - ALTITUDE_MARGIN_M:
            problems.append(f"{name} = {altitude:g} debe estar entre 2 y "
                            f"{limits.max_altitude_m - ALTITUDE_MARGIN_M:g} m")
    if not 5 <= limits.battery_land_percent < limits.battery_return_percent <= 50:
        problems.append("batería: se requiere 5 <= land < return <= 50")

    # No basta con mirar los puntos: el tramo entre dos puede salirse si la valla no es convexa.
    # También se comprueba el retorno directo a casa desde cualquier lugar de la ruta.
    stops = [(0.0, 0.0), *route.path()]
    legs = list(zip(stops, stops[1:])) + [(p, (0.0, 0.0)) for p in route.waypoints]
    for start, end in legs:
        steps = max(1, math.ceil(math.dist(start, end)))  # una muestra por metro
        for i in range(steps + 1):
            point = tuple(a + (b - a) * i / steps for a, b in zip(start, end))
            if not inside(point, limits.fence) or distance_to_edge(point, limits.fence) < FENCE_MARGIN_M:
                problems.append(f"el tramo {start} -> {end} pasa a menos de {FENCE_MARGIN_M:g} m "
                                "de la geovalla o sale de ella")
                break
    return problems
