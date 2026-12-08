"""In bảng top N cụm tin nóng — cổng quyết định của chặng 2 (DESIGN.md §14)."""
import sys

from . import console
from .clock import parse_iso
from .db import connect, migrate


def top_stories(con, limit: int = 20) -> list[dict]:
    rows = con.execute(
        "SELECT id, title, section, hotness, n_articles, n_domains,"
        "       first_seen_at, last_seen_at"
        "  FROM story ORDER BY hotness DESC, id ASC LIMIT ?",
        (limit,),
    ).fetchall()

    out = []
    for r in rows:
        domains = [
            d["domain"]
            for d in con.execute(
                "SELECT DISTINCT s.domain FROM article a JOIN source s ON s.id=a.source_id"
                " WHERE a.story_id=? ORDER BY s.domain",
                (r["id"],),
            ).fetchall()
        ]
        span = (parse_iso(r["last_seen_at"]) - parse_iso(r["first_seen_at"])).total_seconds() / 60.0
        out.append({
            "hotness": r["hotness"], "n_domains": r["n_domains"],
            "n_articles": r["n_articles"], "span_min": int(span),
            "section": r["section"] or "-", "title": r["title"], "domains": domains,
        })
    return out


def render(rows: list[dict]) -> str:
    if not rows:
        return "chưa có cụm tin nào — chạy fetch, cluster, score trước"

    lines = [f"{'HOT':>6}  {'DOM':>3} {'BÀI':>3} {'PHÚT':>5}  {'MỤC':<10} TIÊU ĐỀ / NGUỒN"]
    lines.append("-" * 100)
    for r in rows:
        lines.append(
            f"{r['hotness']:>6.2f}  {r['n_domains']:>3} {r['n_articles']:>3} "
            f"{r['span_min']:>5}  {r['section']:<10} {r['title'][:60]}"
        )
        lines.append(f"{'':>28}{', '.join(r['domains'][:6])}")
    return "\n".join(lines)


def main() -> int:
    console.setup()
    limit = 20
    if "--top" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--top") + 1])
    con = connect()
    migrate(con)
    print(render(top_stories(con, limit)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
