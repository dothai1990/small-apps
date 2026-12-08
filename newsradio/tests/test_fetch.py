from newsradio import fetch, http as nrhttp

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
<item><title>Tin A</title><link>https://vnexpress.net/a.html?utm_source=fb</link>
<description>Sapo A</description><pubDate>Thu, 14 Aug 2026 09:30:00 +0700</pubDate></item>
<item><title>Tin B</title><link>https://vnexpress.net/b.html</link>
<description>Sapo B</description></item>
</channel></rss>""".encode()

NOW = "2026-08-14T10:00:00Z"

ENTRY = {
    "feed_key": "vnexpress-moi", "domain": "vnexpress.net", "name": "VnExpress",
    "feed_url": "https://vnexpress.net/rss/tin-moi-nhat.rss",
    "section": "thoi-su", "lang": "vi", "default_tz": "+07:00",
    "rank": 1.2, "enabled": True,
}


class Resp:
    def __init__(self, body=RSS, etag='"v1"', last_modified=None):
        self.body, self.etag, self.last_modified = body, etag, last_modified


def test_inserts_articles_and_records_validators(con):
    stats = fetch.run(con, [ENTRY], getter=lambda url, **kw: Resp(), now=NOW)
    assert stats["inserted"] == 2
    rows = con.execute("SELECT title, url, published_at, time_estimated "
                       "FROM article ORDER BY title").fetchall()
    assert rows[0]["title"] == "Tin A"
    assert rows[0]["published_at"] == "2026-08-14T02:30:00Z"
    assert rows[0]["time_estimated"] == 0
    # Tin B không có pubDate -> rơi về fetched_at và bị gắn cờ
    assert rows[1]["time_estimated"] == 1
    assert con.execute("SELECT etag FROM source").fetchone()["etag"] == '"v1"'


def test_second_run_deduplicates_even_with_tracking_params(con):
    fetch.run(con, [ENTRY], getter=lambda url, **kw: Resp(), now=NOW)
    changed = RSS.replace(b"a.html?utm_source=fb", b"a.html?utm_medium=email")
    stats = fetch.run(con, [ENTRY], getter=lambda url, **kw: Resp(body=changed), now=NOW)
    assert stats["inserted"] == 0
    assert con.execute("SELECT COUNT(*) FROM article").fetchone()[0] == 2


def test_304_is_counted_not_an_error(con):
    fetch.run(con, [ENTRY], getter=lambda url, **kw: Resp(), now=NOW)

    def not_modified(url, **kw):
        raise nrhttp.NotModified(url)

    stats = fetch.run(con, [ENTRY], getter=not_modified, now=NOW)
    assert stats == {"fetched": 1, "inserted": 0, "skipped_304": 1, "errors": 0}


def test_one_broken_source_does_not_stop_the_others(con):
    def getter(url, **kw):
        if "broken" in url:
            raise OSError("boom")
        return Resp()

    broken = dict(ENTRY, feed_key="broken", domain="broken.vn",
                  feed_url="https://broken.vn/rss")
    stats = fetch.run(con, [ENTRY, broken], getter=getter, now=NOW)
    assert stats["errors"] == 1
    assert stats["inserted"] == 2
    err = con.execute(
        "SELECT last_error FROM source WHERE feed_key='broken'").fetchone()
    assert "boom" in err["last_error"]


def test_disabled_source_is_skipped(con):
    stats = fetch.run(con, [dict(ENTRY, enabled=False)],
                      getter=lambda url, **kw: Resp(), now=NOW)
    assert stats["fetched"] == 0
    assert con.execute("SELECT COUNT(*) FROM article").fetchone()[0] == 0
