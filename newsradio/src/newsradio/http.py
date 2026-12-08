"""GET có điều kiện. Xem DESIGN.md §4 — bắt buộc dùng ETag/If-Modified-Since."""
import gzip
import urllib.error
import urllib.request
from dataclasses import dataclass


class NotModified(Exception):
    """Máy chủ trả 304: nội dung chưa đổi."""


@dataclass(frozen=True)
class Response:
    body: bytes
    etag: str | None
    last_modified: str | None


def conditional_get(
    url: str,
    etag: str | None = None,
    last_modified: str | None = None,
    timeout: int = 25,
    user_agent: str = "newsradio/1.0",
) -> Response:
    req = urllib.request.Request(
        url, headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"}
    )
    if etag:
        req.add_header("If-None-Match", etag)
    if last_modified:
        req.add_header("If-Modified-Since", last_modified)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            if (r.headers.get("Content-Encoding") or "").lower() == "gzip":
                body = gzip.decompress(body)
            return Response(body, r.headers.get("ETag"), r.headers.get("Last-Modified"))
    except urllib.error.HTTPError as exc:
        if exc.code == 304:
            raise NotModified(url) from None
        raise
