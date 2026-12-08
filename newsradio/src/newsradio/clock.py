"""Một chỗ duy nhất lấy và đọc thời gian, để test giả lập được."""
from datetime import datetime, timezone

ISO_FMT = "%Y-%m-%dT%H:%M:%SZ"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).strftime(ISO_FMT)


def parse_iso(iso: str) -> datetime:
    """Đọc mốc ISO UTC do chính hệ thống sinh ra (luôn có hậu tố Z)."""
    return datetime.strptime(iso, ISO_FMT).replace(tzinfo=timezone.utc)
