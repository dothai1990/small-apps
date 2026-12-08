from newsradio import sources


def _entry(**over):
    base = {
        "feed_key": "vnexpress-moi",
        "domain": "vnexpress.net",
        "name": "VnExpress",
        "feed_url": "https://vnexpress.net/rss/tin-moi-nhat.rss",
        "section": "thoi-su",
        "lang": "vi",
        "default_tz": "+07:00",
        "rank": 1.2,
        "enabled": True,
    }
    base.update(over)
    return base


def test_shipped_config_is_valid_and_nonempty():
    entries = sources.load()
    assert len(entries) >= 10
    assert sources.validate(entries) == []


def test_validate_reports_missing_field_and_bad_lang_and_dup_domain():
    bad = [
        _entry(name=None),
        _entry(feed_key="tuoitre-moi", lang="fr"),
        _entry(feed_key="tuoitre-moi"),
    ]
    errors = sources.validate(bad)
    assert any("name" in e for e in errors)
    assert any("lang" in e for e in errors)
    assert any("trùng" in e for e in errors)


def test_two_feeds_of_one_outlet_share_a_domain():
    """n_domains phải đếm toà soạn, không đếm feed — xem schema.sql."""
    entries = sources.load()
    by_domain = {}
    for e in entries:
        by_domain.setdefault(e["domain"], []).append(e["feed_key"])
    multi = {d: k for d, k in by_domain.items() if len(k) > 1}
    assert multi, "cấu hình phải có ít nhất một toà soạn nhiều feed để bảo vệ bất biến này"
    assert len({e["feed_key"] for e in entries}) == len(entries)


def test_sync_to_db_upserts_by_feed_key(con):
    sources.sync_to_db(con, [_entry(rank=1.0)])
    sources.sync_to_db(con, [_entry(rank=2.5, name="VnExpress mới")])
    rows = con.execute("SELECT domain, name, rank FROM source").fetchall()
    assert len(rows) == 1
    assert rows[0]["rank"] == 2.5
    assert rows[0]["name"] == "VnExpress mới"


def test_sync_to_db_keeps_two_feeds_of_same_domain_separate(con):
    sources.sync_to_db(con, [
        _entry(feed_key="vnexpress-moi"),
        _entry(feed_key="vnexpress-kinhdoanh", section="kinh-te"),
    ])
    rows = con.execute("SELECT feed_key, domain FROM source ORDER BY feed_key").fetchall()
    assert [r["feed_key"] for r in rows] == ["vnexpress-kinhdoanh", "vnexpress-moi"]
    assert {r["domain"] for r in rows} == {"vnexpress.net"}


def test_check_reports_item_count_and_errors():
    class FakeResp:
        body = (b'<rss version="2.0"><channel>'
                b"<item><title>a</title><link>https://x/1</link></item>"
                b"</channel></rss>")

    def getter(url, **kw):
        if "broken" in url:
            raise OSError("dns failure")
        return FakeResp()

    out = sources.check(
        [_entry(),
         _entry(feed_key="broken", domain="broken.vn", feed_url="https://broken.vn/rss")],
        getter=getter,
    )
    ok = {r["feed_key"]: r for r in out}
    assert ok["vnexpress-moi"]["ok"] is True
    assert ok["vnexpress-moi"]["n_items"] == 1
    assert ok["broken"]["ok"] is False
    assert "dns failure" in ok["broken"]["error"]
