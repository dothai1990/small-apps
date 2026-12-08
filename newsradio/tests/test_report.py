from newsradio import report, sources

BASE = {"name": "X", "section": "thoi-su", "lang": "vi",
        "default_tz": "+07:00", "enabled": True}


def _seed(con, hotness, domains, title):
    cur = con.execute(
        "INSERT INTO story(centroid, title, section, first_seen_at, last_seen_at,"
        " n_articles, n_domains, hotness) VALUES('{}', ?, 'thoi-su',"
        " '2026-08-14T09:00:00Z', '2026-08-14T09:30:00Z', ?, ?, ?)",
        (title, len(domains), len(domains), hotness))
    sid = cur.lastrowid
    for d in domains:
        sources.sync_to_db(con, [dict(BASE, feed_key=f"{d}-feed", domain=d,
                                      feed_url=f"https://{d}/rss")])
        src = con.execute("SELECT id FROM source WHERE feed_key=?",
                          (f"{d}-feed",)).fetchone()["id"]
        con.execute(
            "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
            " published_at, time_estimated, fetched_at, story_id)"
            " VALUES(?,?,?,?,'','thoi-su','vi','2026-08-14T09:00:00Z',0,"
            " '2026-08-14T09:31:00Z',?)",
            (f"h{d}{title}", f"https://{d}/{title}", src, title, sid))
    return sid


def test_top_stories_sorted_desc_and_limited(con):
    _seed(con, 1.0, ["a.vn"], "thap")
    _seed(con, 5.0, ["b.vn", "c.vn"], "cao")
    _seed(con, 3.0, ["d.vn"], "giua")
    rows = report.top_stories(con, limit=2)
    assert [r["title"] for r in rows] == ["cao", "giua"]
    assert rows[0]["n_domains"] == 2
    assert rows[0]["span_min"] == 30


def test_render_contains_header_and_domains(con):
    _seed(con, 5.0, ["b.vn", "c.vn"], "Giá vàng lập đỉnh")
    out = report.render(report.top_stories(con))
    assert "HOT" in out and "DOM" in out
    assert "Giá vàng lập đỉnh" in out
    assert "b.vn" in out


def test_render_handles_empty(con):
    assert "chưa có cụm tin" in report.render([])
