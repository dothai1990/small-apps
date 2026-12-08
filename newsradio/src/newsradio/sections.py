"""Suy chuyên mục từ đường dẫn URL của bài.

Vì sao cần: `section` gán ở cấp feed thì "Nicole Kidman ly hôn" lấy từ feed tin-mới-nhất
sẽ mang nhãn `thoi-su`, và hệ số dìm showbiz ở DESIGN.md §6 gần như vô hiệu.
Báo Việt Nam đặt chuyên mục ngay trong đường dẫn nên đây là việc thuần code.
"""
import json
from pathlib import Path
from urllib.parse import urlsplit

from . import console
from .db import connect, migrate
from .paths import config_dir

_rules: dict | None = None


def load_rules(path: Path | None = None) -> dict:
    global _rules
    if path is None and _rules is not None:
        return _rules
    p = path or (config_dir() / "sections.json")
    data = json.loads(p.read_text(encoding="utf-8"))
    rules = {
        "url": [(n, [m.lower() for m in ms]) for n, ms in data["rules"]],
        "keyword": [(n, [m.lower() for m in ms]) for n, ms in data.get("keyword_rules", [])],
        "domestic_markers": [m.lower() for m in data.get("domestic_markers", [])],
    }
    if path is None:
        _rules = rules
    return rules


def classify(url: str, fallback: str | None, title: str = "") -> str | None:
    """Chuyên mục suy từ URL; nếu URL không cho dấu hiệu nào thì đoán từ tiêu đề.

    VnExpress, Tuổi Trẻ và Tiền Phong dùng đường dẫn phẳng (không có /the-gioi/,
    /the-thao/), nên chỉ dựa vào URL thì tin Trump và tin Iran rơi vào khối
    'trong nước' — lỗi người nghe nhận ra ngay.
    """
    rules = load_rules()
    low = f" {(title or '').lower()} "
    # QUY TẮC CHỐT: tiêu đề có nhắc Việt Nam thì là tin trong nước, bất kể URL,
    # chuyên mục của feed hay tên nước ngoài trong tiêu đề. Nếu không có chốt này:
    #   "Trung Quốc chi gần 1 tỷ USD mua sầu riêng Việt Nam" -> mục thế giới
    #   "Sự cố khiến máy bay Vietnam Airlines quay đầu về Munich" -> mục thế giới
    domestic = any(m in low for m in rules["domestic_markers"])

    path = urlsplit((url or "").strip()).path.lower()
    if not path.endswith("/"):
        path += "/"
    for name, markers in rules["url"]:
        if any(m in path for m in markers):
            if name == "the-gioi" and domestic:
                break                      # URL nói thế giới nhưng tin về Việt Nam
            return name

    for name, markers in rules["keyword"]:
        if name == "the-gioi" and domestic:
            continue
        if any(m in low for m in markers):
            return name

    if domestic and fallback == "the-gioi":
        return "thoi-su"                   # feed thế giới nhưng tin về Việt Nam
    return fallback


def sync_story_sections(con) -> int:
    """Đồng bộ story.section từ bài đại diện. Trả số cụm đã sửa.

    BẮT BUỘC gọi sau reclassify: bản tin đọc `story.section`, còn reclassify chỉ
    sửa `article.section`. Thiếu bước này thì 149/1982 cụm giữ nhãn cũ, và tin
    thể thao vẫn nằm trong khối "Tin trong nước" dù bài đã được gán the-thao.
    """
    cur = con.execute(
        "UPDATE story SET section = ("
        "  SELECT a.section FROM article a WHERE a.id = story.rep_article_id)"
        " WHERE rep_article_id IS NOT NULL"
        "   AND IFNULL(section,'') <> IFNULL("
        "     (SELECT a.section FROM article a WHERE a.id = story.rep_article_id), '')")
    return cur.rowcount


def reclassify(con) -> int:
    """Gán lại chuyên mục cho các bài đã có trong DB. Trả số dòng thay đổi."""
    rows = con.execute(
        "SELECT a.id, a.url, a.title, a.section, s.section AS feed_section "
        "FROM article a JOIN source s ON s.id = a.source_id"
    ).fetchall()
    changed = 0
    for r in rows:
        new = classify(r["url"], r["feed_section"], r["title"])
        if new != r["section"]:
            con.execute("UPDATE article SET section=? WHERE id=?", (new, r["id"]))
            changed += 1
    return changed


def main() -> int:
    console.setup()
    con = connect()
    migrate(con)
    changed = reclassify(con)
    synced = sync_story_sections(con)
    print(f"sections: đã gán lại {changed} bài, đồng bộ {synced} cụm")
    for r in con.execute(
        "SELECT section, COUNT(*) n FROM article GROUP BY section ORDER BY n DESC"
    ):
        print(f"  {r['section'] or '(trống)':<12} {r['n']:>5}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
