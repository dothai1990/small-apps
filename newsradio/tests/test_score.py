import math

from newsradio import score, sources

NOW = "2026-08-14T10:00:00Z"
BASE = {"name": "X", "section": "thoi-su", "lang": "vi",
        "default_tz": "+07:00", "enabled": True}


def _story(con, section="thoi-su", last_seen="2026-08-14T10:00:00Z",
           first_seen="2026-08-14T10:00:00Z"):
    cur = con.execute(
        "INSERT INTO story(centroid, title, section, first_seen_at, last_seen_at)"
        " VALUES('{}', 't', ?, ?, ?)", (section, first_seen, last_seen))
    return cur.lastrowid


def _art(con, story_id, domain, published_at, rank=1.0, estimated=0, tag=""):
    sources.sync_to_db(con, [dict(BASE, feed_key=f"{domain}-feed", domain=domain,
                                  feed_url=f"https://{domain}/rss", rank=rank)])
    sid = con.execute("SELECT id FROM source WHERE feed_key=?",
                      (f"{domain}-feed",)).fetchone()["id"]
    con.execute(
        "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
        " published_at, time_estimated, fetched_at, story_id)"
        " VALUES(?,?,?,'t','',?,'vi',?,?,?,?)",
        (f"h{domain}{published_at}{tag}", f"https://{domain}/{published_at}{tag}",
         sid, "thoi-su", published_at, estimated, NOW, story_id),
    )


def _hot(con, story_id):
    return con.execute("SELECT hotness FROM story WHERE id=?",
                       (story_id,)).fetchone()["hotness"]


def test_two_domains_beat_five_articles_from_one_domain(con):
    many = _story(con)
    for i in range(5):
        _art(con, many, "a.vn", f"2026-08-14T09:5{i}:00Z", tag=str(i))
    two = _story(con)
    _art(con, two, "b.vn", "2026-08-14T09:50:00Z")
    _art(con, two, "c.vn", "2026-08-14T09:55:00Z")

    score.run(con, now=NOW)
    assert _hot(con, two) > _hot(con, many)


def test_tight_time_window_beats_spread_out(con):
    fast = _story(con)
    for d, t in [("a.vn", "09:40"), ("b.vn", "09:45"), ("c.vn", "09:50")]:
        _art(con, fast, d, f"2026-08-14T{t}:00Z")
    slow = _story(con)
    for d, day in [("d.vn", "12"), ("e.vn", "13"), ("f.vn", "14")]:
        _art(con, slow, d, f"2026-08-{day}T09:00:00Z")

    score.run(con, now=NOW)
    assert _hot(con, fast) > _hot(con, slow)


def test_recency_halves_every_six_hours(con):
    fresh = _story(con, last_seen="2026-08-14T10:00:00Z")
    _art(con, fresh, "a.vn", "2026-08-14T10:00:00Z")
    old = _story(con, last_seen="2026-08-14T04:00:00Z")
    _art(con, old, "b.vn", "2026-08-14T04:00:00Z")

    score.run(con, now=NOW)
    assert math.isclose(_hot(con, old), _hot(con, fresh) / 2, rel_tol=1e-6)


def test_estimated_times_excluded_from_compression(con):
    sid = _story(con, section="khac")     # 'khac' không có trong section_weights -> 1.0
    _art(con, sid, "a.vn", "2026-08-14T09:00:00Z", estimated=1)
    _art(con, sid, "b.vn", "2026-08-14T09:01:00Z", estimated=1)
    _art(con, sid, "c.vn", "2026-08-14T09:02:00Z", estimated=1)
    score.run(con, now=NOW)
    # 0 domain có mốc đáng tin -> compression = 1.0; recency = 1.0; rank = 1.0; mục = 1.0
    assert math.isclose(_hot(con, sid), 3 ** 0.7, rel_tol=1e-6)


def test_section_weight_and_peak_are_applied(con):
    show = _story(con, section="showbiz")
    _art(con, show, "a.vn", "2026-08-14T10:00:00Z")
    news = _story(con, section="thoi-su")
    _art(con, news, "b.vn", "2026-08-14T10:00:00Z")

    score.run(con, now=NOW)
    assert _hot(con, show) < _hot(con, news)

    peak_before = con.execute(
        "SELECT hotness_peak FROM story WHERE id=?", (news,)).fetchone()["hotness_peak"]
    con.execute("UPDATE story SET last_seen_at='2026-08-13T10:00:00Z' WHERE id=?", (news,))
    score.run(con, now=NOW)                     # điểm tụt vì cũ đi
    row = con.execute("SELECT hotness, hotness_peak FROM story WHERE id=?",
                      (news,)).fetchone()
    assert row["hotness"] < peak_before
    assert math.isclose(row["hotness_peak"], peak_before, rel_tol=1e-9)


def test_simultaneous_posting_gets_no_compression_bonus(con):
    """Ba toà soạn đăng trong cùng một phút = hệ thống phát thông cáo, không phải tin nóng.

    Công thức cũ thưởng cao nhất cho giãn cách 0, và một bài PV trường quốc tế
    đã leo lên đầu bản tin 17/8 chỉ nhờ điều đó.
    """
    pr = _story(con, section="khac")
    for d in ("a.vn", "b.vn", "c.vn"):
        _art(con, pr, d, "2026-08-14T09:00:00Z")          # y hệt một mốc

    real = _story(con, section="khac")
    for d, t in [("d.vn", "09:00"), ("e.vn", "09:20"), ("f.vn", "09:35")]:
        _art(con, real, d, f"2026-08-14T{t}:00Z")         # lan ra trong ~35 phút

    score.run(con, now=NOW)
    assert math.isclose(_hot(con, pr), 3 ** 0.7, rel_tol=1e-6)   # không được thưởng
    assert _hot(con, real) > _hot(con, pr) * 1.5                 # tin thật vượt hẳn


def test_domain_count_outweighs_source_rank_and_section(con):
    """Số toà soạn phải là tín hiệu chính (DESIGN §6), không bị hệ số nhân lấn."""
    many = _story(con, section="khac")
    for d in ("a.vn", "b.vn", "c.vn", "d.vn", "e.vn", "f.vn"):
        _art(con, many, d, "2026-08-14T09:00:00Z", rank=0.9)

    few = _story(con, section="thoi-su")                          # hệ số 1.2
    for d in ("g.vn", "h.vn", "i.vn"):
        _art(con, few, d, "2026-08-14T09:00:00Z", rank=1.3)       # hạng nguồn cao

    score.run(con, now=NOW)
    assert _hot(con, many) > _hot(con, few)
