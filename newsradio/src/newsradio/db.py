"""Kết nối và migrate SQLite."""
import sqlite3
from pathlib import Path

from .clock import utcnow_iso
from .paths import db_path

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect(path: Path | None = None) -> sqlite3.Connection:
    p = Path(path) if path is not None else db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def migrate(con: sqlite3.Connection) -> None:
    con.executescript(_SCHEMA_PATH.read_text(encoding="utf-8"))


def get_state(con, k: str, default: str | None = None) -> str | None:
    row = con.execute("SELECT v FROM state WHERE k=?", (k,)).fetchone()
    return row["v"] if row is not None else default


def set_state(con, k: str, v: str) -> None:
    con.execute(
        "INSERT INTO state(k, v, updated_at) VALUES(?, ?, ?) "
        "ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=excluded.updated_at",
        (k, str(v), utcnow_iso()),
    )
