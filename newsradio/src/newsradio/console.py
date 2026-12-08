"""Ép stdout/stderr về UTF-8 cho mọi điểm vào CLI.

Console Windows mặc định là cp1252 và sẽ ném UnicodeEncodeError khi in tiếng Việt.
Trên Debian thì đã là UTF-8 sẵn, nên hàm này chỉ là no-op vô hại.
"""
import sys


def setup() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
