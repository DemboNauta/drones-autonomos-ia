"""Geometría en metros [norte, este] alrededor del punto de despegue.

Trata la Tierra como plana, válido para las distancias de esta patrulla (< 1 km).
"""

import math

Point = tuple[float, float]  # (norte, este) en metros

METERS_PER_DEGREE = 111_320  # un grado de latitud; el de longitud se encoge con el coseno


def to_latlon(home: Point, offset: Point) -> Point:
    """(norte, este) en metros -> (latitud, longitud)."""
    lat, lon = home
    return (lat + offset[0] / METERS_PER_DEGREE,
            lon + offset[1] / (METERS_PER_DEGREE * math.cos(math.radians(lat))))


def to_offset(home: Point, latlon: Point) -> Point:
    """(latitud, longitud) -> (norte, este) en metros."""
    return ((latlon[0] - home[0]) * METERS_PER_DEGREE,
            (latlon[1] - home[1]) * METERS_PER_DEGREE * math.cos(math.radians(home[0])))


def inside(point: Point, polygon: list[Point]) -> bool:
    """Trazado de rayos: un punto está dentro si una semirrecta cruza el borde un número impar de veces."""
    n, e = point
    result = False
    for (n1, e1), (n2, e2) in zip(polygon, polygon[1:] + polygon[:1]):
        if (e1 > e) != (e2 > e) and n < (n2 - n1) * (e - e1) / (e2 - e1) + n1:
            result = not result
    return result


def distance_to_edge(point: Point, polygon: list[Point]) -> float:
    """Distancia al borde más cercano, desde dentro o desde fuera."""
    best = math.inf
    for (n1, e1), (n2, e2) in zip(polygon, polygon[1:] + polygon[:1]):
        dn, de = n2 - n1, e2 - e1
        length2 = dn * dn + de * de
        t = 0.0 if length2 == 0 else ((point[0] - n1) * dn + (point[1] - e1) * de) / length2
        t = min(1.0, max(0.0, t))
        best = min(best, math.dist(point, (n1 + t * dn, e1 + t * de)))
    return best
