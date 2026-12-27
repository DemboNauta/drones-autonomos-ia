"""Validación de rutas y juez de la patrulla, sin simulador."""

import asyncio
import math
from dataclasses import replace
from pathlib import Path

import pytest

from drone_lab.control.check_patrol import check, closest_passes
from drone_lab.control.geo import distance_to_edge, inside, to_latlon, to_offset
from drone_lab.control.mavsdk_drone import MavsdkDrone
from drone_lab.control.route import find_problems, load_route
from drone_lab.control.telemetry_log import TelemetryTrack

ROUTE = load_route(Path(__file__).parent.parent / "missions" / "perimetro.toml")
HOME = (47.4, 8.5)


def with_limits(**changes):
    return replace(ROUTE, limits=replace(ROUTE.limits, **changes))


def test_offset_round_trip():
    assert to_offset(HOME, to_latlon(HOME, (20, -35))) == pytest.approx((20, -35))


def test_geometry():
    square = [(0, 0), (0, 10), (10, 10), (10, 0)]
    assert inside((5, 5), square) and not inside((5, 11), square)
    assert distance_to_edge((5, 12), square) == pytest.approx(2)


@pytest.mark.parametrize("route, reason", [
    (replace(ROUTE, waypoints=[(20, -20), (40, 20), (-20, 20)]), "geovalla"),
    (replace(ROUTE, altitude_m=19), "altitude_m"),
    (with_limits(return_altitude_m=30), "return_altitude_m"),  # el valor por defecto de PX4
    (with_limits(battery_return_percent=5), "batería"),
    (replace(ROUTE, waypoints=[(20, 20), (0, 20)]), "al menos 3"),
    # Todos los puntos dentro, pero el tramo cruza la muesca de una valla en forma de U.
    (replace(with_limits(fence=[(-10, -40), (40, -40), (40, -10), (10, -10), (10, 10),
                                (40, 10), (40, 40), (-10, 40)]),
             waypoints=[(30, -25), (30, 25), (0, 25)]), "tramo"),
])
def test_unsafe_routes_are_rejected(route, reason):
    assert any(reason in problem for problem in find_problems(route))


def test_passes_must_be_in_order():
    a, b = (0, 0), (0, 10)
    assert max(closest_passes([a, b], [a, b], 1)) == 0
    assert max(closest_passes([b, a], [a, b], 1)) > 1


def flight(points, altitude=12.0, end=(0, 0)):
    """CSV sintético: despega, pasa por los puntos, vuelve en RTL y aterriza en `end`."""
    def row(position, phase, mode, armed=True, alt=altitude, waypoint=0):
        lat, lon = to_latlon(HOME, position)
        return {"latitude_deg": lat, "longitude_deg": lon, "relative_altitude_m": alt, "phase": phase,
                "flight_mode": mode, "armed": str(armed), "waypoint": str(waypoint),
                "landed_state": "IN_AIR" if armed else "ON_GROUND", "battery_percent": "80"}
    rows = [row((0, 0), "takeoff", "HOLD", armed=False, alt=0)]
    rows += [row(p, "patrol", "MISSION", waypoint=i) for i, p in enumerate(points)]
    rows += [row(end, "return", "RETURN_TO_LAUNCH", waypoint=len(points)),
             row(end, "done", "HOLD", armed=False, alt=0, waypoint=len(points))]
    # Todo texto, como lo devuelve csv.DictReader.
    return [{k: str(v) for k, v in r.items()} | {"elapsed_s": str(i / 10)} for i, r in enumerate(rows)]


def failed(rows, scenario="patrol"):
    return [name for name, passed, _ in check(rows, ROUTE, scenario) if not passed]


def test_good_patrol_passes():
    assert failed(flight(ROUTE.path())) == []


@pytest.mark.parametrize("rows, reason", [
    (flight(ROUTE.path()[:-1]), "puntos"),
    (flight(ROUTE.path()[::-1][1:] + [(5, 5)]), "puntos"),
    (flight([*ROUTE.path(), (50, 0)]), "geovalla"),
    (flight(ROUTE.path(), altitude=21.0), "techo"),
    (flight(ROUTE.path(), end=(9, 0)), "casa (< 2 m)"),
])
def test_bad_patrols_fail(rows, reason):
    assert any(reason in name for name in failed(rows))


def test_breach_that_never_happens_fails():
    # Si no se llega a romper el límite, la prueba no ha demostrado nada.
    assert any("rebasa" in name for name in failed(flight([(10, 0)]), "fence"))


def test_battery_scenario_needs_a_cut_route():
    assert any("corta" in name for name in failed(flight(ROUTE.path()), "battery"))


def test_never_armed_fails():
    assert not math.prod(p for _, p, _ in check([], ROUTE, "patrol"))


def test_telemetry_lookup_by_time(tmp_path):
    path = tmp_path / "t.csv"
    path.write_text("time_utc,relative_altitude_m,phase\n"
                    "2026-01-01T10:00:00.000+00:00,1,takeoff\n"
                    "2026-01-01T10:00:00.100+00:00,2,patrol\n", encoding="utf-8")
    track = TelemetryTrack(path)
    assert track.at("2026-01-01T10:00:00.040+00:00")["phase"] == "takeoff"
    assert track.at("2026-01-01T10:00:00.300+00:00")["phase"] == "patrol"
    assert track.at("2026-01-01T10:00:02.000+00:00") is None  # demasiado lejos: mejor no inventar


def end_of_route(moments):
    """Lo que dice MavsdkDrone al ver esos instantes, uno cada 0,1 s. Ruta de dos puntos; ya pasó por el primero."""
    async def run():
        drone = MavsdkDrone()
        drone._home, drone._route, drone._route_active = HOME, [(0, 0), (20, 0)], True
        drone.state.waypoint, drone.state.armed, drone.state.battery_percent = 1, True, 80

        async def telemetry():
            for position, speed, mode in moments:
                drone.state.latitude_deg, drone.state.longitude_deg = to_latlon(HOME, position)
                drone.state.north_m_s, drone.state.east_m_s, drone.state.flight_mode = speed, 0.0, mode
                await asyncio.sleep(0.15)
        task = asyncio.create_task(telemetry())
        await asyncio.sleep(0)
        completed = await drone.wait_route_end(5)
        task.cancel()
        return completed, drone.state.waypoint
    return asyncio.run(run())


def test_route_is_complete_even_if_the_last_waypoint_message_loses_the_race():
    # Vuelo real del 27-12-2026: PX4 pasó a volver a casa antes de avisar del último punto.
    assert end_of_route([((17, 0), 2.0, "MISSION"), ((19.8, 0), 0.1, "MISSION"),
                         ((19.5, 0), -1.0, "RETURN_TO_LAUNCH")]) == (True, 2)


@pytest.mark.parametrize("moments", [
    [((10, 0), 5.0, "MISSION"), ((9, 0), -1.0, "RETURN_TO_LAUNCH")],    # cortada a mitad de tramo
    [((19.8, 0), 4.0, "MISSION"), ((20, 0), 0.1, "RETURN_TO_LAUNCH")],  # pasaba por allí, sin detenerse
])
def test_cut_route_is_not_complete(moments):
    assert end_of_route(moments) == (False, 1)
