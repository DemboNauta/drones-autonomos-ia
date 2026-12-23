"""El juez del vuelo debe suspender los vuelos malos, no solo aprobar los buenos."""

import pytest

from drone_lab.control.check_flight import check


def flight(**last_hover_row):
    """Vuelo correcto de 20 s a 10 m; permite estropear la última muestra en el aire."""
    base = {"latitude_deg": "47.0", "longitude_deg": "8.0", "armed": "True",
            "landed_state": "IN_AIR", "relative_altitude_m": "10.0"}
    rows = [{**base, "phase": "hover", "elapsed_s": str(i / 2)} for i in range(41)]
    rows[-1].update(last_hover_row)
    rows.append({**base, "phase": "done", "elapsed_s": "20.5", "armed": "False",
                 "landed_state": "ON_GROUND", "relative_altitude_m": "0.0"})
    return rows


def failed(rows):
    return [name for name, passed, _ in check(rows, 10, 20) if not passed]


def test_good_flight_passes():
    assert failed(flight()) == []


@pytest.mark.parametrize("damage, criterion", [
    ({"relative_altitude_m": "7.5"}, "altura"),
    ({"longitude_deg": "8.0001"}, "deriva"),  # unos 7,6 m
    ({"armed": "False"}, "armado"),
])
def test_bad_hover_fails(damage, criterion):
    assert [name for name in failed(flight(**damage)) if criterion in name]


def test_ending_armed_fails():
    rows = flight()
    rows[-1]["armed"] = "True"
    assert any("en tierra" in name for name in failed(rows))


def test_short_hover_fails():
    assert any("tiempo" in name for name in failed(flight()[20:]))


def test_no_hover_fails():
    assert failed([{"phase": "preflight"}])
