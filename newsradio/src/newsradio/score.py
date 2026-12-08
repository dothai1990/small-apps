"""Chấm điểm nóng. Xem DESIGN.md §6. Hàm thuần: không chạm mạng, không LLM.

"Nóng" là bài toán ĐẾM, không phải bài toán hiểu: bao nhiêu toà soạn khác nhau
thấy chuyện này đủ quan trọng để đăng, và trong bao lâu. COUNT(DISTINCT domain)
trả lời chính xác tuyệt đối — không mô hình nào đếm giỏi hơn phép đếm.
"""
import math

from . import console
from .clock import parse_iso, utcnow_iso
from .db import connect, migrate
from .settings import load as load_settings


def _compression(first_by_domain: list, cfg: dict) -> float:
    """Độ nén tính trên mốc đăng ĐẦU TIÊN CỦA TỪNG DOMAIN, không phải từng bài.

    Tính theo bài thì một tờ báo đăng 5 bài trong 20 phút sẽ được thổi điểm —
    đúng cái mà §6 muốn tránh.

    Đường cong có ĐỈNH ở ~30 phút chứ không phải ở 0. Công thức cũ thưởng cao
    nhất cho giãn cách bằng 0, và thông cáo báo chí phát đồng loạt tới nhiều
    toà soạn trong cùng một phút đã ăn trọn mức thưởng đó — bài PR của một
    trường quốc tế từng đứng đầu bản tin ngày 17/8 chỉ nhờ điều này.
    Ba toà soạn bấm nút trong cùng một phút là dấu hiệu của hệ thống phát
    thông cáo, không phải của tin nóng.
    """
    if len(first_by_domain) < 3:
        return 1.0
    ordered = sorted(first_by_domain)
    gap = (parse_iso(ordered[2]) - parse_iso(ordered[0])).total_seconds() / 3600.0
    if gap < cfg["compression_min_gap_hours"]:
        return 1.0
    peak, width = cfg["compression_peak_hours"], cfg["compression_width"]
    return 1.0 + 2.0 * math.exp(-((math.log(gap / peak)) ** 2) / width)


def run(con, now: str | None = None) -> dict:
    cfg = load_settings()["score"]
    now_iso = now or utcnow_iso()
    now_dt = parse_iso(now_iso)
    weights = cfg["section_weights"]
    half_life = cfg["recency_half_life_hours"]

    stories = con.execute(
        "SELECT id, section, last_seen_at, hotness_peak FROM story").fetchall()
    scored = 0

    for st in stories:
        rows = con.execute(
            "SELECT s.domain, s.rank, a.published_at, a.time_estimated "
            "FROM article a JOIN source s ON s.id = a.source_id WHERE a.story_id = ?",
            (st["id"],),
        ).fetchall()
        if not rows:
            continue

        n_domains = len({r["domain"] for r in rows})
        first_by_domain: dict[str, str] = {}
        for r in rows:
            if r["time_estimated"]:
                continue
            d = r["domain"]
            if d not in first_by_domain or r["published_at"] < first_by_domain[d]:
                first_by_domain[d] = r["published_at"]

        age_hours = max(0.0, (now_dt - parse_iso(st["last_seen_at"])).total_seconds() / 3600.0)
        hotness = (
            n_domains ** cfg["domain_exponent"]
            * _compression(list(first_by_domain.values()), cfg)
            * (0.5 ** (age_hours / half_life))
            # Hạng nguồn lấy căn: nó là tín hiệu PHỤ. Để nguyên thì khoảng
            # 0.9-1.3 tạo chênh 1.44 lần, đủ để một tin 3 toà soạn hạng cao
            # đánh bại tin 6 toà soạn — trái hẳn nguyên tắc ở §6.
            * (sum(r["rank"] for r in rows) / len(rows)) ** cfg["rank_exponent"]
            * weights.get(st["section"] or "", 1.0)
        )

        con.execute(
            "UPDATE story SET hotness=?, hotness_peak=?, n_domains=? WHERE id=?",
            (hotness, max(hotness, st["hotness_peak"]), n_domains, st["id"]),
        )
        scored += 1

    return {"scored": scored}


def main() -> int:
    console.setup()
    con = connect()
    migrate(con)
    print(f"score: {run(con)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
