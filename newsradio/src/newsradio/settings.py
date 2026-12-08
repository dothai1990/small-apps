"""Đọc config/config.json."""
import json
from pathlib import Path

from .paths import config_dir

_cache: dict | None = None


def load(path: Path | None = None) -> dict:
    global _cache
    if path is None and _cache is not None:
        return _cache
    p = path or (config_dir() / "config.json")
    cfg = json.loads(p.read_text(encoding="utf-8"))
    if path is None:
        _cache = cfg
    return cfg


def invalidate() -> None:
    """Quên bản đã nhớ. Gọi sau khi ghi đè config.json lúc đang chạy —
    không có bước này thì đổi giọng trên UI chỉ có hiệu lực sau khi khởi động lại,
    và người dùng tưởng đã đổi trong khi vẫn nghe giọng cũ."""
    global _cache
    _cache = None
