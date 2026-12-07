import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[1] / "calculations.db"


@contextmanager
def connect():
    connection = sqlite3.connect(DB_PATH, timeout=5)
    connection.row_factory = sqlite3.Row
    try:
        with connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS calculations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    x1 REAL NOT NULL,
                    x2 REAL NOT NULL,
                    y REAL NOT NULL,
                    is_out_of_range INTEGER NOT NULL
                )
            """)
            yield connection
    finally:
        connection.close()


def save_calculation(x1, x2, y, is_out_of_range):
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with connect() as connection:
        cursor = connection.execute(
            """INSERT INTO calculations (created_at, x1, x2, y, is_out_of_range)
               VALUES (?, ?, ?, ?, ?)""",
            (created_at, x1, x2, y, int(is_out_of_range)),
        )
        calculation_id = cursor.lastrowid
    return {
        "id": calculation_id,
        "created_at": created_at,
        "x1": x1,
        "x2": x2,
        "y": y,
        "is_out_of_range": is_out_of_range,
    }


def get_history():
    with connect() as connection:
        rows = connection.execute(
            "SELECT * FROM calculations ORDER BY id DESC LIMIT 20"
        ).fetchall()
    return [dict(row) for row in rows]


def clear_history():
    with connect() as connection:
        cursor = connection.execute("DELETE FROM calculations")
        return cursor.rowcount
