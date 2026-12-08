import gzip
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from newsradio import http as nrhttp

BODY = b"<rss><channel><item><title>x</title></item></channel></rss>"
ETAG = '"abc123"'


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.headers.get("If-None-Match") == ETAG:
            self.send_response(304)
            self.end_headers()
            return
        if self.path == "/gz":
            payload = gzip.compress(BODY)
            self.send_response(200)
            self.send_header("Content-Encoding", "gzip")
        else:
            payload = BODY
            self.send_response(200)
        self.send_header("ETag", ETAG)
        self.send_header("Last-Modified", "Thu, 14 Aug 2026 02:30:00 GMT")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()
    srv.server_close()


def test_first_get_returns_body_and_validators(server):
    resp = nrhttp.conditional_get(f"{server}/feed.xml")
    assert resp.body == BODY
    assert resp.etag == ETAG
    assert resp.last_modified == "Thu, 14 Aug 2026 02:30:00 GMT"


def test_second_get_with_etag_raises_not_modified(server):
    with pytest.raises(nrhttp.NotModified):
        nrhttp.conditional_get(f"{server}/feed.xml", etag=ETAG)


def test_gzip_body_is_decompressed(server):
    assert nrhttp.conditional_get(f"{server}/gz").body == BODY
