"""Đường dẫn gốc của dự án. Ghi đè bằng biến môi trường NEWSRADIO_HOME."""
import os
from pathlib import Path


def project_root() -> Path:
    env = os.environ.get("NEWSRADIO_HOME")
    if env:
        return Path(env).resolve()
    # src/newsradio/paths.py -> parents[2] là gốc dự án
    return Path(__file__).resolve().parents[2]


def packaged_defaults() -> Path:
    """Cấu hình đi kèm trong gói. Có nó thì `pip install` xong là chạy được ngay,
    không phải bê thư mục config/ sang theo bằng tay."""
    return Path(__file__).resolve().parent / "defaults"


def config_dir() -> Path:
    """Ưu tiên config/ ở thư mục làm việc; không có thì dùng bản đi kèm gói.

    Khi cài bằng pip, parents[2] trỏ vào site-packages nên project_root()/config
    không tồn tại — lúc đó phải có đường lui, nếu không import xong là vỡ ngay.
    """
    d = project_root() / "config"
    return d if d.is_dir() else packaged_defaults()


def data_dir() -> Path:
    return project_root() / "data"


def audio_dir() -> Path:
    return project_root() / "audio"


def cache_dir() -> Path:
    return project_root() / "cache"


def db_path() -> Path:
    return data_dir() / "radio.db"
