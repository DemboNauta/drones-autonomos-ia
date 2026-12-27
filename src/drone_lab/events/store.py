"""Guarda misiones y eventos en SQLite: un archivo, sin servidor, con consultas entre misiones."""

import sqlite3
from contextlib import closing
from pathlib import Path

from .mission import Mission

SCHEMA = """
CREATE TABLE IF NOT EXISTS missions (
    name            TEXT PRIMARY KEY,
    route           TEXT NOT NULL,
    started_utc     TEXT NOT NULL,
    ended_utc       TEXT NOT NULL,
    completed       INTEGER NOT NULL,   -- 1 = ruta entera y en tierra
    points_reached  INTEGER NOT NULL,
    points_total    INTEGER NOT NULL,
    distance_m      REAL NOT NULL,
    max_altitude_m  REAL NOT NULL,
    battery_end     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    mission         TEXT NOT NULL REFERENCES missions(name) ON DELETE CASCADE,
    number          INTEGER NOT NULL,   -- 1, 2, 3... como en el parte
    label           TEXT NOT NULL,      -- persona o vehiculo
    first_utc       TEXT NOT NULL,
    last_utc        TEXT NOT NULL,
    sightings       INTEGER NOT NULL,
    frames          INTEGER NOT NULL,
    max_confidence  REAL NOT NULL,
    latitude_deg    REAL NOT NULL,
    longitude_deg   REAL NOT NULL,
    north_m         REAL NOT NULL,      -- desde el punto de despegue
    east_m          REAL NOT NULL,
    image           TEXT,               -- relativa a la carpeta de la misión
    inspected       INTEGER,            -- 1 = confirmado de cerca, 0 = sin confirmar, NULL = sin parada
    PRIMARY KEY (mission, number)
);
"""


def save(mission: Mission, path: Path) -> None:
    """Guarda la misión entera o nada. Si ya existía, la sustituye."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # closing: `with` sobre una conexión de sqlite3 confirma los cambios, pero no la cierra.
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys = ON")  # SQLite no aplica las referencias por defecto
        db.executescript(SCHEMA)
        # Las bases creadas en el hito 4 no tienen esta columna.
        if "inspected" not in [row[1] for row in db.execute("PRAGMA table_info(events)")]:
            db.execute("ALTER TABLE events ADD COLUMN inspected INTEGER")
        with db:
            db.execute("DELETE FROM missions WHERE name = ?", (mission.name,))
            db.execute(
                "INSERT INTO missions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (mission.name, mission.route.name, mission.started_utc, mission.ended_utc,
                 mission.completed, mission.points_reached, mission.points_total,
                 round(mission.distance_m, 1), round(mission.max_altitude_m, 2), mission.battery_end))
            db.executemany(
                "INSERT INTO events VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(mission.name, number, e.label, e.observations[0].time_utc, e.observations[-1].time_utc,
                  e.sightings, len(e.observations), max(o.confidence for o in e.observations),
                  *mission.latlon(e), *e.position, e.snapshot.image if e.snapshot else None,
                  (mission.inspection(e) or {}).get("confirmed"))
                 for number, e in enumerate(mission.events, 1)])
