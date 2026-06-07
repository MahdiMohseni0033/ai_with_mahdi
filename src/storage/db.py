from __future__ import annotations

import sqlite3
from pathlib import Path

from src.storage.schema import SCHEMA_SQL


MIGRATIONS = {
    "candidates": [
        ("source_type", "TEXT NOT NULL DEFAULT 'model'"),
        ("image_urls_json", "TEXT NOT NULL DEFAULT '[]'"),
    ],
    "drafts": [
        ("image_path", "TEXT"),
    ],
    "published_posts": [
        ("image_path", "TEXT"),
        ("publish_method", "TEXT NOT NULL DEFAULT 'sendMessage'"),
    ],
}


def connect(database_path: Path | str) -> sqlite3.Connection:
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database(database_path: Path | str) -> None:
    with connect(database_path) as connection:
        connection.executescript(SCHEMA_SQL)
        for table, columns in MIGRATIONS.items():
            existing = {
                row["name"]
                for row in connection.execute(f"PRAGMA table_info({table})")
            }
            for name, definition in columns:
                if name not in existing:
                    connection.execute(
                        f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                    )
