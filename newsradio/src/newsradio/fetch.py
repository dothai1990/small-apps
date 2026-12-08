"""Thu thập tin. Thành phần DUY NHẤT cần mạng — getter được tiêm để test offline."""
from . import console, dfstore, feeds, sections, sources
from .clock import utcnow_iso
from .db import connect, migrate, set_state
from .http import NotModified, conditional_get
from .settings import load as load_settings
from .textnorm import load_stopwords, tokens as tokenize
from .timeparse import parse_published
from .urlnorm import url_hash


def _source_row(con, feed_key: str):
    return con.execute("SELECT * FROM source WHERE feed_key=?", (feed_key,)).fetchone()


def run(con, entries: list[dict], getter=conditional_get, now: str | None = None) -> dict:
    cfg = load_settings().get("fetch", {})
    now_iso = now or utcnow_iso()
    sources.sync_to_db(con, entries)
    stats = {"fetched": 0, "inserted": 0, "skipped_304": 0, "errors": 0}
    stopwords = load_stopwords()
    inserted_texts: list[str] = []

    for entry in entries:
        if not entry.get("enabled", True):
            continue
        row = _source_row(con, entry["feed_key"])
        stats["fetched"] += 1
        try:
            resp = getter(
                entry["feed_url"],
                etag=row["etag"],
                last_modified=row["last_modified"],
                timeout=cfg.get("timeout_sec", 25),
                user_agent=cfg.get("user_agent", "newsradio/1.0"),
            )
        except NotModified:
            stats["skipped_304"] += 1
            con.execute("UPDATE source SET last_ok_at=?, last_error=NULL WHERE id=?",
                        (now_iso, row["id"]))
            continue
        except Exception as exc:  # noqa: BLE001 — một nguồn hỏng không được dừng các nguồn khác
            stats["errors"] += 1
            con.execute("UPDATE source SET last_error=? WHERE id=?",
                        (f"{type(exc).__name__}: {exc}", row["id"]))
            continue

        try:
            items = feeds.parse(resp.body)
        except Exception as exc:  # noqa: BLE001
            stats["errors"] += 1
            con.execute("UPDATE source SET last_error=? WHERE id=?",
                        (f"parse: {type(exc).__name__}: {exc}", row["id"]))
            continue

        for item in items:
            if not item.link or not item.title:
                continue
            published, estimated = parse_published(
                item.published_raw, now_iso,
                default_tz=row["default_tz"], now=now_iso,
            )
            cur = con.execute(
                "INSERT OR IGNORE INTO article("
                "  url_hash, url, source_id, title, summary, section, lang,"
                "  published_at, time_estimated, fetched_at"
                ") VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    url_hash(item.link), item.link, row["id"], item.title,
                    item.summary, sections.classify(item.link, row["section"], item.title), row["lang"],
                    published, int(estimated), now_iso,
                ),
            )
            if cur.rowcount > 0:
                stats["inserted"] += cur.rowcount
                inserted_texts.append(f"{item.title} {item.summary or ''}")

        con.execute(
            "UPDATE source SET etag=?, last_modified=?, last_ok_at=?, last_error=NULL WHERE id=?",
            (resp.etag, resp.last_modified, now_iso, row["id"]),
        )

    # Chỉ đếm df cho bài MỚI CHÈN. Nếu truy vấn lại theo fetched_at thì chạy hai
    # lần cùng một mốc thời gian sẽ cộng df hai lần và IDF lệch âm thầm.
    if inserted_texts:
        dfstore.bump(con, now_iso[:10],
                     [set(tokenize(t, stopwords)) for t in inserted_texts])

    set_state(con, "last_fetch_at", now_iso)
    return stats


def main() -> int:
    console.setup()
    entries = sources.load()
    errors = sources.validate(entries)
    if errors:
        for e in errors:
            print("LỖI CẤU HÌNH:", e)
        return 1
    con = connect()
    migrate(con)
    stats = run(con, entries)
    print(f"fetch: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
