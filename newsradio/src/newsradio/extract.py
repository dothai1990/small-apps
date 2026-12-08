"""Đọc thân bài báo. Xem DESIGN.md §4 (và là ngoại lệ có kiểm soát của nó).

RSS chỉ cho tiêu đề + một đoạn nhá hàng ~39 từ. Thân bài thật khoảng 600 từ —
gấp 15 lần, và chứa toàn bộ chi tiết mà bản tin đang thiếu: giờ xảy ra, địa danh
cấp xã, diễn biến, kết luận của cơ quan chức năng.

Vì sao vẫn không phá nguyên tắc "không lưu toàn văn" ở §4: tải về → rút còn
`max_sentences` câu trọng tâm → **chỉ cache phần rút gọn, bỏ toàn văn**. Đĩa chỉ
tăng ~1 KB mỗi bài, và ranh giới bản quyền ở §13 không đổi — vẫn là tóm tắt.

Chỉ gọi cho bài đại diện của những tin ĐƯỢC CHỌN vào bản tin (~16 bài), không
phải cả 800 bài trong cửa sổ.
"""
import hashlib
import html
import re

from . import vectors
from .http import conditional_get
from .paths import project_root
from .settings import load as load_settings
from .textnorm import load_stopwords, split_sentences

BROWSER = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")

_SCRIPTS = re.compile(r"<(script|style|noscript|template)[^>]*>.*?</\1>", re.S | re.I)
_P = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S | re.I)
_TAGS = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_SENT = re.compile(r"(?<=[.!?…])\s+")
# Chú thích ảnh: "... - Ảnh: TÂN KỲ" — không có gì để đọc lên.
_CAPTION = re.compile(r"[-–—]\s*(ảnh|video|đồ hoạ|đồ họa|nguồn)\s*:", re.IGNORECASE)
# VnExpress gắn địa danh vào đầu sapo bằng <span class="location-stamp">Hà Nội</span>
# dính liền câu sau, thành "Hà Nội Bé trai ngã từ độ cao..." — đọc lên nghe hụt.
_LOCATION_STAMP = re.compile(r"<span[^>]*location-stamp[^>]*>.*?</span>", re.S | re.I)


def config() -> dict:
    return load_settings().get("extract", {})


def _clean(fragment: str) -> str:
    return _WS.sub(" ", _TAGS.sub(" ", html.unescape(fragment))).strip()


def is_boilerplate(text: str, markers) -> bool:
    low = text.lower()
    return bool(_CAPTION.search(text)) or any(m in low for m in markers)


def paragraphs(body: bytes, cfg: dict | None = None) -> list:
    """Bóc các đoạn <p> là nội dung thật, bỏ chân trang và quảng cáo.

    Bài Tuổi Trẻ mẫu có 21 đoạn, trong đó 9 đoạn cuối là giấy phép báo chí, địa
    chỉ toà soạn, quảng cáo Tuổi Trẻ Sao và hướng dẫn viết bình luận. Đọc nguyên
    lên sóng thì bản tin phát ra câu "1 sao = 1000đ".
    """
    cfg = cfg if cfg is not None else config()
    markers = [m.lower() for m in cfg.get("boilerplate", [])]
    min_chars = cfg.get("min_paragraph_chars", 60)

    text = _SCRIPTS.sub(" ", body.decode("utf-8", "replace"))
    text = _LOCATION_STAMP.sub(" ", text)
    out = []
    for m in _P.finditer(text):
        p = _clean(m.group(1))
        if len(p) < min_chars or is_boilerplate(p, markers):
            continue
        out.append(p)
    return out


def sentences(paras: list, min_chars: int = 40) -> list:
    out = []
    for p in paras:
        for s in split_sentences(p):
            s = s.strip()
            if len(s) >= min_chars:
                out.append(s)
    return out


def relevance(title: str, sents: list, stopwords) -> float:
    """Độ liên quan CAO NHẤT giữa tiêu đề và các câu bóc được.

    Chốt chặn cho trang không phải bài báo: URL 404 hay trang danh mục vẫn có
    nhiều <p>, và bộ bóc vui vẻ trả về danh sách tin sidebar làm "dữ kiện".
    Đo thực tế: bài thật 0,336 — trang 404 chỉ 0,053.

    CHỈ dùng ở mức toàn trang. Ở mức từng câu thì vô dụng: câu 'tin liên quan'
    lạc đề đạt 0,125 trong khi ba câu hợp lệ chỉ 0,072–0,108.
    """
    if not sents:
        return 0.0
    tv = vectors.vectorize(title, {}, stopwords)
    return max(vectors.similarity(tv, vectors.vectorize(s, {}, stopwords))
               for s in sents)


def top_sentences(sents: list, k: int, stopwords, dedup: float = 0.6) -> list:
    """Rút gọn theo TRỌNG TÂM bài, giữ đúng thứ tự gốc.

    Không lấy N đoạn đầu: bài Nhân Dân mở đầu bằng quảng cáo đặt báo, và cách
    chấm theo trọng tâm tự loại nó vì nó không liên quan tới phần còn lại.
    """
    if len(sents) <= k:
        return sents
    vecs = [vectors.vectorize(s, {}, stopwords) for s in sents]
    centroid = vectors.mean(vecs)
    order = sorted(range(len(sents)),
                   key=lambda i: -vectors.similarity(vecs[i], centroid))
    picked = []
    for i in order:
        if any(vectors.similarity(vecs[i], vecs[j]) >= dedup for j in picked):
            continue
        picked.append(i)
        if len(picked) >= k:
            break
    return [sents[i] for i in sorted(picked)]


# ---------------------------------------------------------------- cache + tải

def _cache_path(url: str):
    key = hashlib.sha1(url.encode("utf-8")).hexdigest()
    return project_root() / "audio" / "cache" / "article" / key[:2] / f"{key}.txt"


def article_sentences(url: str, cfg: dict | None = None, stopwords=None,
                      getter=conditional_get, title: str = "") -> list:
    """Trả các câu trọng tâm của thân bài, hoặc [] nếu không bóc được.

    Không bao giờ ném: bóc hỏng thì phía gọi dùng sapo như cũ (DESIGN §7.5).
    """
    cfg = cfg if cfg is not None else config()
    path = _cache_path(url)
    if path.exists():
        return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    try:
        resp = getter(url, timeout=cfg.get("timeout_sec", 20), user_agent=BROWSER)
    except Exception:                              # noqa: BLE001 — một bài hỏng không sao
        return []
    try:
        paras = paragraphs(resp.body, cfg)
    except Exception:                              # noqa: BLE001
        return []
    if len(paras) < cfg.get("min_paragraphs", 2):
        return []

    stopwords = load_stopwords() if stopwords is None else stopwords
    sents = sentences(paras)
    floor = cfg.get("min_title_relevance", 0.15)
    if title and relevance(title, sents, stopwords) < floor:
        return []                       # không phải bài của tiêu đề này
    picked = top_sentences(sents, cfg.get("max_sentences", 10), stopwords)
    if not picked:
        return []

    # CHỈ lưu phần rút gọn. Toàn văn bị bỏ đi ngay — xem docstring đầu file.
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(picked), encoding="utf-8")
    return picked
