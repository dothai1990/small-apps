"""Chuẩn hoá văn bản và sinh token. Xem DESIGN.md §5.1.

Bigram thay cho bộ tách từ tiếng Việt: "Ngân hàng Nhà nước" không cần được nhận
là từ ghép, chỉ cần `ngân+hàng` và `nhà+nước` cùng xuất hiện ở hai bài là đủ khớp.
"""
import re
import unicodedata
from pathlib import Path

from .paths import config_dir

_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)
_WS = re.compile(r"\s+")
_cache: frozenset[str] | None = None


def normalize(s: str | None) -> str:
    text = unicodedata.normalize("NFC", s or "").lower()
    text = _PUNCT.sub(" ", text)
    return _WS.sub(" ", text).strip()


def load_stopwords(path: Path | None = None) -> frozenset[str]:
    global _cache
    if path is None and _cache is not None:
        return _cache
    p = path or (config_dir() / "stopwords_vi.txt")
    words = {
        line.strip().lower()
        for line in p.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    }
    sw = frozenset(words)
    if path is None:
        _cache = sw
    return sw


def tokens(s: str, stopwords: frozenset[str]) -> list[str]:
    words = normalize(s).split()
    unigrams = [w for w in words if len(w) > 1 and w not in stopwords]
    bigrams = [
        f"{a}+{b}"
        for a, b in zip(words, words[1:])
        if not (a in stopwords and b in stopwords)
    ]
    return unigrams + bigrams


_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")


def split_sentences(text):
    """Tách câu rồi GHÉP LẠI mảnh mở đầu bằng chữ thường.

    Câu tiếng Việt luôn mở đầu bằng chữ hoa, nên mảnh bắt đầu bằng chữ thường
    chắc chắn là phần đuôi bị cắt oan ở một dấu chấm viết tắt: "chị B.T.H.N. |
    (đang là cán bộ Văn phòng Tỉnh ủy) bị chồng cũ sát hại".
    """
    out = []
    for part in _SENT_SPLIT.split(text or ""):
        head = part[:1]
        # Chữ thường HOẶC mở ngoặc/mở ngoặc kép: câu mới không bao giờ bắt đầu
        # như vậy. "chị B.T.H.N. | (đang là cán bộ...)" từng bị cắt vì mảnh sau
        # mở đầu bằng dấu ngoặc nên quy tắc chỉ-xét-chữ-thường không bắt được.
        if out and (head.islower() or head in "(“‘\"'–—-,;:"):
            out[-1] = out[-1] + " " + part
        else:
            out.append(part)
    return out
