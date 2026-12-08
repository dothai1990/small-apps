"""Phân tích mốc thời gian bẩn từ feed. Xem DESIGN.md §4.

Các định dạng gặp thật trên nguồn Việt Nam (đo ngày 2026-08-14):
  - RFC 822 chuẩn        : 'Fri, 14 Aug 2026 14:00:00 +0700'   (VietnamNet, VnExpress)
  - RFC 822 offset 2 số  : 'Fri, 14 Aug 2026 14:24:00 +07'     (CafeF)
  - Kiểu Mỹ 12 giờ       : '8/14/2026 2:01:00 PM'              (Tuổi Trẻ, có U+202F)
  - ISO 8601             : '2026-08-14T09:00:00+07:00'         (dc:date)
  - Không có gì          : Nikkei RSS 1.0 chỉ có title và link
"""
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from .clock import ISO_FMT, parse_iso, utcnow_iso

FUTURE_TOLERANCE = timedelta(hours=2)

# Khoảng trắng lạ hay gặp trong RSS: narrow no-break space và no-break space.
_ODD_SPACE = re.compile("[   ]")
# Offset kiểu '+07' của RFC 822 -> '+0700'
_SHORT_OFFSET = re.compile(r"([+-]\d{2})$")

_US_FORMATS = ("%m/%d/%Y %I:%M:%S %p", "%m/%d/%Y %I:%M %p", "%d/%m/%Y %H:%M:%S")


def _clean(s: str) -> str:
    return _ODD_SPACE.sub(" ", s).strip()


def _to_utc_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime(ISO_FMT)


def _parse_iso_loose(s: str) -> datetime | None:
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def _parse_rfc822(s: str) -> datetime | None:
    # Sửa offset '+07' TRƯỚC khi phân tích: parsedate_to_datetime không báo lỗi
    # với offset 2 chữ số, nó lặng lẽ coi như UTC và lệch 7 tiếng.
    for candidate in (_SHORT_OFFSET.sub(r"\g<1>00", s), s):
        try:
            return parsedate_to_datetime(candidate)
        except (TypeError, ValueError):
            continue
    return None


def _parse_us(s: str) -> datetime | None:
    for fmt in _US_FORMATS:
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def parse_published(
    raw: str | None,
    fetched_at: str,
    default_tz: str = "+07:00",
    now: str | None = None,
) -> tuple[str, bool]:
    """Trả (mốc ISO UTC, có phải ước lượng không).

    Bài cũ được GIỮ NGUYÊN mốc thật, không bị đóng dấu 'vừa đăng'. Gán fetched_at
    cho một bài từ tháng trước sẽ đẩy nó vào cửa sổ 72 giờ như tin mới — cửa sổ
    xử lý của cluster.py mới là chỗ loại bài cũ, không phải chỗ này.
    """
    now_dt = parse_iso(now or utcnow_iso())

    s = _clean(raw or "")
    if not s:
        return fetched_at, True

    dt = _parse_rfc822(s) or _parse_iso_loose(s) or _parse_us(s)
    if dt is None:
        return fetched_at, True

    if dt.tzinfo is None:
        offset = _parse_iso_loose(f"1970-01-01T00:00:00{default_tz}")
        if offset is None:
            return fetched_at, True
        dt = dt.replace(tzinfo=offset.tzinfo)

    # Nằm ở tương lai = gần như chắc chắn đoán sai múi giờ của nguồn.
    if dt > now_dt + FUTURE_TOLERANCE:
        return fetched_at, True

    return _to_utc_iso(dt), False
