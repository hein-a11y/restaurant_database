"""SQLite database layer for the station-nearby restaurant database system."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from seed_data import DEFAULT_RESTAURANTS, DEFAULT_STATIONS

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "restaurant.db"


def get_db_path(db_path: str | Path | None = None) -> Path:
    if db_path is not None:
        return Path(db_path)
    env_path = os.environ.get("DATABASE_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def normalize_station_name(name: str) -> str:
    """Normalize station name by stripping whitespace and a trailing '駅'."""
    cleaned = name.strip()
    if cleaned.endswith("駅") and len(cleaned) > 1:
        cleaned = cleaned[:-1].strip()
    return cleaned


@contextmanager
def get_connection(db_path: str | Path | None = None) -> Generator[sqlite3.Connection, None, None]:
    path = get_db_path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _seed_defaults(conn: sqlite3.Connection) -> None:
    """Seed initial stations and 5 default restaurants per station once."""
    station_count = conn.execute("SELECT COUNT(*) FROM stations").fetchone()[0]
    if station_count == 0:
        conn.executemany(
            "INSERT INTO stations (name) VALUES (?)",
            [(station,) for station in DEFAULT_STATIONS],
        )

    seeded_flag = conn.execute(
        "SELECT value FROM metadata WHERE key = 'seeded_restaurants_v1'"
    ).fetchone()
    if seeded_flag is not None:
        return

    station_rows = conn.execute("SELECT id, name FROM stations").fetchall()
    station_ids = {row["name"]: int(row["id"]) for row in station_rows}

    for station_name, entries in DEFAULT_RESTAURANTS.items():
        station_id = station_ids.get(station_name)
        if station_id is None:
            continue
        for restaurant_name, description in entries:
            existing = conn.execute(
                "SELECT id FROM restaurants WHERE station_id = ? AND name = ?",
                (station_id, restaurant_name),
            ).fetchone()
            if existing is not None:
                continue
            cursor = conn.execute(
                "INSERT INTO restaurants (station_id, name) VALUES (?, ?)",
                (station_id, restaurant_name),
            )
            conn.execute(
                "INSERT INTO reviews (restaurant_id, description) VALUES (?, ?)",
                (int(cursor.lastrowid), description),
            )

    conn.execute(
        "INSERT INTO metadata (key, value) VALUES ('seeded_restaurants_v1', '1')"
    )


def init_db(db_path: str | Path | None = None) -> None:
    """Create tables, indexes, and seed initial stations and restaurants."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS metadata (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS stations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
            );

            CREATE TABLE IF NOT EXISTS restaurants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                station_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                UNIQUE(station_id, name),
                FOREIGN KEY (station_id) REFERENCES stations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                restaurant_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (restaurant_id) REFERENCES restaurants(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_restaurants_station_id
                ON restaurants(station_id);

            CREATE INDEX IF NOT EXISTS idx_reviews_restaurant_id
                ON reviews(restaurant_id);
            """
        )

        _seed_defaults(conn)


def list_stations(db_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return all stations with the number of nearby restaurants."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                s.id,
                s.name,
                COUNT(DISTINCT r.id) AS restaurant_count
            FROM stations s
            LEFT JOIN restaurants r ON r.station_id = s.id
            GROUP BY s.id, s.name
            ORDER BY s.id ASC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def get_station(station_id: int, db_path: str | Path | None = None) -> dict[str, Any] | None:
    """Return a single station by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT id, name, created_at FROM stations WHERE id = ?",
            (station_id,),
        ).fetchone()
        return dict(row) if row else None


def add_station(name: str, db_path: str | Path | None = None) -> int:
    """Add a station (or return existing ID if already registered)."""
    normalized = normalize_station_name(name)
    if not normalized:
        raise ValueError("駅名を入力してください。")
    if len(normalized) > 50:
        raise ValueError("駅名は50文字以内で入力してください。")

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT id FROM stations WHERE name = ?",
            (normalized,),
        ).fetchone()
        if existing:
            return int(existing["id"])

        cursor = conn.execute(
            "INSERT INTO stations (name) VALUES (?)",
            (normalized,),
        )
        return int(cursor.lastrowid)


def add_restaurant_info(
    station_id: int,
    restaurant_name: str,
    description: str,
    db_path: str | Path | None = None,
) -> int:
    """Register '○○駅の近くの△△というレストランは□□だ'."""
    clean_name = restaurant_name.strip()
    clean_desc = description.strip()

    if not clean_name:
        raise ValueError("レストラン名（△△）を入力してください。")
    if len(clean_name) > 100:
        raise ValueError("レストラン名は100文字以内で入力してください。")
    if not clean_desc:
        raise ValueError("レストランの特徴・情報（□□）を入力してください。")
    if len(clean_desc) > 500:
        raise ValueError("レストランの特徴・情報は500文字以内で入力してください。")

    with get_connection(db_path) as conn:
        station = conn.execute(
            "SELECT id FROM stations WHERE id = ?",
            (station_id,),
        ).fetchone()
        if not station:
            raise ValueError("選択された駅が見つかりません。")

        existing_restaurant = conn.execute(
            "SELECT id FROM restaurants WHERE station_id = ? AND name = ?",
            (station_id, clean_name),
        ).fetchone()

        if existing_restaurant:
            restaurant_id = int(existing_restaurant["id"])
        else:
            cursor = conn.execute(
                "INSERT INTO restaurants (station_id, name) VALUES (?, ?)",
                (station_id, clean_name),
            )
            restaurant_id = int(cursor.lastrowid)

        review_cursor = conn.execute(
            "INSERT INTO reviews (restaurant_id, description) VALUES (?, ?)",
            (restaurant_id, clean_desc),
        )
        return int(review_cursor.lastrowid)


def list_restaurants(
    station_id: int | None = None,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """List restaurants (optionally filtered by station_id) with all descriptions."""
    with get_connection(db_path) as conn:
        params: tuple[Any, ...] = ()
        where_clause = ""
        if station_id is not None:
            where_clause = "WHERE s.id = ?"
            params = (station_id,)

        restaurant_rows = conn.execute(
            f"""
            SELECT
                r.id,
                r.station_id,
                s.name AS station_name,
                r.name AS restaurant_name,
                r.created_at
            FROM restaurants r
            INNER JOIN stations s ON s.id = r.station_id
            {where_clause}
            ORDER BY r.id DESC
            """,
            params,
        ).fetchall()

        if not restaurant_rows:
            return []

        restaurant_ids = [row["id"] for row in restaurant_rows]
        placeholders = ",".join("?" for _ in restaurant_ids)
        review_rows = conn.execute(
            f"""
            SELECT
                id,
                restaurant_id,
                description,
                created_at
            FROM reviews
            WHERE restaurant_id IN ({placeholders})
            ORDER BY id DESC
            """,
            tuple(restaurant_ids),
        ).fetchall()

        reviews_by_restaurant: dict[int, list[dict[str, Any]]] = {
            r_id: [] for r_id in restaurant_ids
        }
        for rev in review_rows:
            reviews_by_restaurant[rev["restaurant_id"]].append(dict(rev))

        result: list[dict[str, Any]] = []
        for row in restaurant_rows:
            item = dict(row)
            item["reviews"] = reviews_by_restaurant.get(row["id"], [])
            result.append(item)
        return result


def delete_review(review_id: int, db_path: str | Path | None = None) -> int | None:
    """Delete a review entry and remove its parent restaurant if no reviews remain.

    Returns the station_id of the deleted entry (or None if not found).
    """
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT rev.id, rev.restaurant_id, r.station_id
            FROM reviews rev
            INNER JOIN restaurants r ON r.id = rev.restaurant_id
            WHERE rev.id = ?
            """,
            (review_id,),
        ).fetchone()
        if not row:
            return None

        restaurant_id = int(row["restaurant_id"])
        station_id = int(row["station_id"])

        conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        remaining = conn.execute(
            "SELECT COUNT(*) FROM reviews WHERE restaurant_id = ?",
            (restaurant_id,),
        ).fetchone()[0]
        if remaining == 0:
            conn.execute("DELETE FROM restaurants WHERE id = ?", (restaurant_id,))

        return station_id
