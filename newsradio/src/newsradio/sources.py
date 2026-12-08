"""Đọc, kiểm tra và đồng bộ danh sách nguồn."""
import json
from pathlib import Path

from . import console, feeds
from .clock import utcnow_iso
from .http import conditional_get
from .paths import config_dir

REQUIRED = ("feed_key", "domain", "name", "feed_url", "lang")
LANGS = {"vi", "en"}


def load(path: Path | None = None) -> list[dict]:
    p = path or (config_dir() / "sources.json")
    return json.loads(p.read_text(encoding="utf-8"))


def validate(entries: list[dict]) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for i, e in enumerate(entries):
        for field in REQUIRED:
            if not e.get(field):
                errors.append(f"nguồn #{i}: thiếu trường '{field}'")
        lang = e.get("lang")
        if lang and lang not in LANGS:
            errors.append(f"nguồn #{i}: lang '{lang}' không thuộc {sorted(LANGS)}")
        key = e.get("feed_key")
        if key:
            if key in seen:
                errors.append(f"nguồn #{i}: feed_key '{key}' bị trùng")
            seen.add(key)
    return errors


def sync_to_db(con, entries: list[dict]) -> None:
    for e in entries:
        con.execute(
            "INSERT INTO source(feed_key, domain, name, feed_url, section, lang,"
            "                   default_tz, rank, enabled) "
            "VALUES(?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(feed_key) DO UPDATE SET "
            "  domain=excluded.domain, name=excluded.name, feed_url=excluded.feed_url, "
            "  section=excluded.section, lang=excluded.lang, "
            "  default_tz=excluded.default_tz, rank=excluded.rank, "
            "  enabled=excluded.enabled",
            (
                e["feed_key"], e["domain"], e["name"], e["feed_url"], e.get("section"),
                e["lang"], e.get("default_tz", "+07:00"),
                float(e.get("rank", 1.0)), int(bool(e.get("enabled", True))),
            ),
        )


def check(entries: list[dict], getter=conditional_get) -> list[dict]:
    out = []
    for e in entries:
        try:
            resp = getter(e["feed_url"])
            n = len(feeds.parse(resp.body))
            out.append({"feed_key": e["feed_key"], "ok": n > 0, "n_items": n,
                        "error": "" if n else "phân tích được nhưng 0 bài"})
        except Exception as exc:  # noqa: BLE001 — báo cáo mọi lỗi, không để sập
            out.append({"feed_key": e["feed_key"], "ok": False, "n_items": 0,
                        "error": f"{type(exc).__name__}: {exc}"})
    return out


def main() -> int:
    console.setup()
    entries = load()
    errors = validate(entries)
    if errors:
        for e in errors:
            print("LỖI CẤU HÌNH:", e)
        return 1
    print(f"{len(entries)} nguồn, đang kiểm tra lúc {utcnow_iso()}\n")
    results = check([e for e in entries if e.get("enabled", True)])
    for r in sorted(results, key=lambda r: (r["ok"], r["feed_key"])):
        mark = "OK  " if r["ok"] else "HỎNG"
        print(f"{mark} {r['feed_key']:<28} {r['n_items']:>4} bài  {r['error']}")
    n_bad = sum(1 for r in results if not r["ok"])
    n_off = len(entries) - len(results)
    print(f"\n{len(results) - n_bad}/{len(results)} feed đang bật hoạt động"
          f"  ({n_off} feed bị tắt trong cấu hình)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
