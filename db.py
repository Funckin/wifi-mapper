"""SQLite storage for measurements, shared by app.py and analysis.py."""

import json
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_FILE = BASE_DIR / "data" / "wifi.db"
LEGACY_JSON = BASE_DIR / "data" / "points.json"  # old storage format

# x/y are 0-1 fractions of the floor plan image. The CHECK constraints keep
# bad values out even if something bypasses the API validation.
SCHEMA = [
    """
    CREATE TABLE IF NOT EXISTS measurements (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        x           REAL    NOT NULL CHECK (x BETWEEN 0 AND 1),
        y           REAL    NOT NULL CHECK (y BETWEEN 0 AND 1),
        rssi        INTEGER NOT NULL CHECK (rssi BETWEEN -120 AND 0),
        room        TEXT,
        measured_at TEXT    NOT NULL DEFAULT (datetime('now'))
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_measurements_room ON measurements (room)",
]

# Bumped when the schema changes; stored in SQLite's user_version pragma
SCHEMA_VERSION = 1


def connect():
    DB_FILE.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the table on first run and import the old points.json once."""
    conn = connect()
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version >= SCHEMA_VERSION:
            return

        # One transaction for schema + import + version bump, so a crash
        # halfway can't import the old points twice on the next start
        with conn:
            conn.execute("BEGIN")
            for statement in SCHEMA:
                conn.execute(statement)
            if LEGACY_JSON.exists():
                points = json.loads(LEGACY_JSON.read_text() or "[]")
                conn.executemany(
                    "INSERT INTO measurements (x, y, rssi) VALUES (:x, :y, :rssi)",
                    points,
                )
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    finally:
        conn.close()


def add_measurement(x, y, rssi, room=None):
    conn = connect()
    try:
        with conn:
            cur = conn.execute(
                "INSERT INTO measurements (x, y, rssi, room) VALUES (?, ?, ?, ?)",
                (x, y, rssi, room),
            )
        row = conn.execute(
            "SELECT id, x, y, rssi, room, measured_at FROM measurements WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
        return dict(row)
    finally:
        conn.close()


def all_measurements():
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT id, x, y, rssi, room, measured_at FROM measurements ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def clear_measurements():
    conn = connect()
    try:
        with conn:
            conn.execute("DELETE FROM measurements")
    finally:
        conn.close()


def room_stats():
    conn = connect()
    try:
        rows = conn.execute(
            """
            SELECT COALESCE(room, '(no room)') AS room,
                   COUNT(*)              AS readings,
                   ROUND(AVG(rssi), 1)   AS avg_rssi,
                   MAX(rssi)             AS best,
                   MIN(rssi)             AS worst
            FROM measurements
            GROUP BY COALESCE(room, '(no room)')
            ORDER BY avg_rssi ASC
            """
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
