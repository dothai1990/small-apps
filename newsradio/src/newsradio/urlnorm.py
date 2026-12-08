"""Chuẩn hoá URL để khử trùng lặp bài."""
import hashlib
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Chỉ bỏ tham số theo dõi đã biết chắc. Danh sách hẹp có chủ ý:
# bỏ nhầm một tham số thật sẽ làm hai bài khác nhau bị coi là một.
_DROP = re.compile(r"^(utm_|fbclid$|gclid$|ito$|spm$|zarsrc$)", re.IGNORECASE)


def _host(netloc: str) -> str:
    host = netloc.lower()
    if "@" in host:
        host = host.rsplit("@", 1)[1]
    if host.endswith(":80") or host.endswith(":443"):
        host = host.rsplit(":", 1)[0]
    if host.startswith("www."):
        host = host[4:]
    return host


def canonicalize(url: str) -> str:
    parts = urlsplit((url or "").strip())
    path = parts.path or "/"
    if len(path) > 1:
        path = path.rstrip("/") or "/"
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not _DROP.match(k)]
    query.sort()
    return urlunsplit(("https", _host(parts.netloc), path, urlencode(query), ""))


def url_hash(url: str) -> str:
    return hashlib.sha1(canonicalize(url).encode("utf-8")).hexdigest()


def domain(url: str) -> str:
    return _host(urlsplit((url or "").strip()).netloc)
