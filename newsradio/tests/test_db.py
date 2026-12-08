import re

from newsradio import clock, db as dbmod, settings

TABLES = {
    "source", "article", "story", "bulletin", "bulletin_story",
    "state", "health", "feedback", "llm_call", "token_df",
}


def test_migrate_creates_all_tables(con):
    rows = con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    names = {r["name"] for r in rows}
    assert TABLES <= names


def test_migrate_is_idempotent(con):
    dbmod.migrate(con)
    dbmod.migrate(con)
    assert con.execute("SELECT 1").fetchone()[0] == 1


def test_wal_enabled(con):
    mode = con.execute("PRAGMA journal_mode").fetchone()[0]
    assert mode.lower() == "wal"


def test_state_roundtrip_and_overwrite(con):
    assert dbmod.get_state(con, "last_heard_at") is None
    assert dbmod.get_state(con, "last_heard_at", "never") == "never"
    dbmod.set_state(con, "last_heard_at", "2026-08-14T09:00:00Z")
    assert dbmod.get_state(con, "last_heard_at") == "2026-08-14T09:00:00Z"
    dbmod.set_state(con, "last_heard_at", "2026-08-14T10:00:00Z")
    assert dbmod.get_state(con, "last_heard_at") == "2026-08-14T10:00:00Z"
    assert con.execute("SELECT COUNT(*) FROM state").fetchone()[0] == 1


def test_utcnow_iso_format():
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", clock.utcnow_iso())


def test_parse_iso_is_utc_aware_and_roundtrips():
    dt = clock.parse_iso("2026-08-14T09:30:00Z")
    assert dt.utcoffset().total_seconds() == 0
    assert dt.strftime(clock.ISO_FMT) == "2026-08-14T09:30:00Z"


def test_settings_loads_required_keys():
    cfg = settings.load()
    assert cfg["cluster"]["threshold"] > 0
    assert cfg["cluster"]["open_window_hours"] == 24
    assert cfg["cluster"]["process_window_hours"] == 72
    assert cfg["score"]["recency_half_life_hours"] == 6
    assert isinstance(cfg["score"]["section_weights"], dict)
