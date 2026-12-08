"""Diễn đạt thời gian bằng tiếng Việt cho lời dẫn phát thanh.

Dùng offset cố định +07:00 thay vì zoneinfo: Việt Nam không có giờ mùa hè, và
tránh phụ thuộc gói tzdata vốn hay thiếu trên Windows.
"""
from datetime import timedelta

from .clock import parse_iso

VN_OFFSET = timedelta(hours=7)

_WEEKDAY = ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"]


def to_vn(iso: str):
    return parse_iso(iso) + VN_OFFSET


def day_part(hour: int) -> str:
    if hour < 4:
        return "đêm"
    if hour < 11:
        return "sáng"
    if hour < 13:
        return "trưa"
    if hour < 18:
        return "chiều"
    return "tối"


def clock_phrase(iso: str) -> str:
    """'10 giờ sáng' / '3 giờ 30 chiều'.

    Dùng đồng hồ 12 giờ vì đã có từ chỉ buổi: '14 giờ 53 chiều' là cách nói
    không ai dùng, và đọc lên nghe rất gượng.
    """
    dt = to_vn(iso)
    hour12 = dt.hour % 12 or 12
    # Có chữ "phút": "12 giờ 9 trưa" đọc lên nghe cụt, người Việt nói
    # "12 giờ 9 phút trưa".
    base = f"{hour12} giờ" if dt.minute == 0 else f"{hour12} giờ {dt.minute} phút"
    return f"{base} {day_part(dt.hour)}"


def clock_24h_phrase(iso: str) -> str:
    """'15 giờ 23 phút' — dạng đọc được cho mốc hẹn giờ, thay cho '15:23'."""
    dt = to_vn(iso)
    return f"{dt.hour} giờ" if dt.minute == 0 else f"{dt.hour} giờ {dt.minute} phút"


def date_phrase(iso: str) -> str:
    dt = to_vn(iso)
    return f"{_WEEKDAY[dt.weekday()]} ngày {dt.day} tháng {dt.month}"


def stamp_phrase(published_iso: str, now_iso: str) -> str:
    """Mốc thời gian đọc kèm tin cũ: 'tin lúc 9 giờ sáng nay' / '... hôm qua'."""
    pub, now = to_vn(published_iso), to_vn(now_iso)
    when = "hôm nay" if pub.date() == now.date() else (
        "hôm qua" if (now.date() - pub.date()).days == 1 else f"ngày {pub.day} tháng {pub.month}"
    )
    return f"tin lúc {clock_phrase(published_iso)} {when}"


def start_of_vn_day(now_iso: str) -> str:
    """Mốc 00:00 hôm nay theo giờ Việt Nam, trả về ISO UTC để so với DB.

    Dùng cho phần điểm lại tin trong ngày: "trong ngày" phải tính theo ngày dương
    lịch ở Việt Nam, không phải 24 giờ trượt hay ngày UTC.
    """
    local = to_vn(now_iso).replace(hour=0, minute=0, second=0, microsecond=0)
    return (local - VN_OFFSET).strftime("%Y-%m-%dT%H:%M:%SZ")
