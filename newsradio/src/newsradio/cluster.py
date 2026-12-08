"""Gom cụm tin tăng dần. Xem DESIGN.md §5.2. Hàm thuần: không chạm mạng."""
import json
import sys
from datetime import timedelta

from . import console, dfstore, vectors
from .clock import ISO_FMT, parse_iso, utcnow_iso
from .db import connect, migrate
from .settings import load as load_settings
from .textnorm import load_stopwords


def _text(row) -> str:
    return f"{row['title']} {row['summary'] or ''}"


def _open_stories(con, now: str, open_hours: int):
    floor = (parse_iso(now) - timedelta(hours=open_hours)).strftime(ISO_FMT)
    return con.execute(
        "SELECT id, centroid FROM story WHERE last_seen_at >= ?", (floor,)
    ).fetchall()


def _build_index(rows, k: int):
    """token -> danh sách story_id, chỉ lấy k token nặng nhất mỗi cụm."""
    index: dict[str, list[int]] = {}
    centroids: dict[int, dict] = {}
    for r in rows:
        cent = json.loads(r["centroid"])
        centroids[r["id"]] = cent
        for t in vectors.top_tokens(cent, k):
            index.setdefault(t, []).append(r["id"])
    return index, centroids


def _refresh_story(con, story_id: int, cfg: dict, idf: dict, stopwords) -> None:
    rows = con.execute(
        "SELECT a.id, a.title, a.summary, a.published_at, a.section, s.rank, s.domain "
        "FROM article a JOIN source s ON s.id = a.source_id "
        "WHERE a.story_id = ? ORDER BY a.published_at DESC",
        (story_id,),
    ).fetchall()
    if not rows:
        return

    members = rows[: cfg["centroid_max_articles"]]
    centroid = vectors.mean(
        [vectors.vectorize(_text(r), idf, stopwords) for r in members]
    )
    rep = max(rows, key=lambda r: (r["rank"], r["published_at"]))
    con.execute(
        "UPDATE story SET centroid=?, rep_article_id=?, title=?, section=?,"
        " first_seen_at=?, last_seen_at=?, n_articles=?, n_domains=? WHERE id=?",
        (
            json.dumps(centroid, ensure_ascii=False), rep["id"], rep["title"],
            rep["section"], min(r["published_at"] for r in rows),
            max(r["published_at"] for r in rows), len(rows),
            len({r["domain"] for r in rows}), story_id,
        ),
    )


def run(con, now: str | None = None, threshold: float | None = None) -> dict:
    cfg = load_settings()["cluster"]
    now_iso = now or utcnow_iso()
    thr = cfg["threshold"] if threshold is None else threshold
    stopwords = load_stopwords()
    idf = dfstore.idf_map(con, now_iso[:10], cfg["idf_window_days"])

    floor = (parse_iso(now_iso) - timedelta(hours=cfg["process_window_hours"])).strftime(ISO_FMT)
    pending = con.execute(
        "SELECT a.id, a.title, a.summary, a.published_at, a.section "
        "FROM article a WHERE a.story_id IS NULL AND a.published_at >= ? "
        "ORDER BY a.published_at ASC",
        (floor,),
    ).fetchall()

    index, centroids = _build_index(
        _open_stories(con, now_iso, cfg["open_window_hours"]),
        cfg["index_tokens_per_story"],
    )
    stats = {"assigned": 0, "new_stories": 0}

    for art in pending:
        vec = vectors.vectorize(_text(art), idf, stopwords)
        seen: set[int] = set()
        for t in vectors.top_tokens(vec, cfg["index_tokens_per_story"]):
            seen.update(index.get(t, ()))

        best_id, best_sim = None, 0.0
        for sid in seen:
            sim = vectors.similarity(vec, centroids[sid])
            if sim > best_sim:
                best_id, best_sim = sid, sim

        if best_id is not None and best_sim >= thr:
            con.execute("UPDATE article SET story_id=? WHERE id=?", (best_id, art["id"]))
        else:
            cur = con.execute(
                "INSERT INTO story(centroid, title, section, first_seen_at, last_seen_at,"
                " n_articles, n_domains) VALUES(?,?,?,?,?,1,1)",
                (json.dumps(vec, ensure_ascii=False), art["title"], art["section"],
                 art["published_at"], art["published_at"]),
            )
            best_id = cur.lastrowid
            con.execute("UPDATE article SET story_id=? WHERE id=?", (best_id, art["id"]))
            stats["new_stories"] += 1

        stats["assigned"] += 1
        _refresh_story(con, best_id, cfg, idf, stopwords)
        cent = json.loads(
            con.execute("SELECT centroid FROM story WHERE id=?",
                        (best_id,)).fetchone()["centroid"]
        )
        centroids[best_id] = cent
        for t in vectors.top_tokens(cent, cfg["index_tokens_per_story"]):
            bucket = index.setdefault(t, [])
            if best_id not in bucket:
                bucket.append(best_id)

    return stats


def refresh_all(con, now: str | None = None) -> int:
    """Tính lại tiêu đề/chuyên mục/centroid cho MỌI cụm.

    Cần chạy sau khi đổi luật chuyên mục hoặc hạng nguồn — những thứ đó ảnh hưởng
    tới bài đại diện của cụm, mà run() chỉ đụng tới cụm có bài mới.
    """
    cfg = load_settings()["cluster"]
    now_iso = now or utcnow_iso()
    stopwords = load_stopwords()
    idf = dfstore.idf_map(con, now_iso[:10], cfg["idf_window_days"])
    ids = [r["id"] for r in con.execute("SELECT id FROM story").fetchall()]
    for sid in ids:
        _refresh_story(con, sid, cfg, idf, stopwords)
    return len(ids)


def main() -> int:
    console.setup()
    con = connect()
    migrate(con)
    if "--refresh" in sys.argv:
        print(f"cluster: đã làm mới {refresh_all(con)} cụm")
        return 0
    print(f"cluster: {run(con)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
