from newsradio import cluster, dfstore, sources

BASE = {
    "name": "X", "section": "thoi-su", "lang": "vi",
    "default_tz": "+07:00", "enabled": True,
}
NOW = "2026-08-14T10:00:00Z"


def _add_source(con, domain, rank=1.0):
    sources.sync_to_db(con, [dict(BASE, feed_key=f"{domain}-feed", domain=domain,
                                  feed_url=f"https://{domain}/rss", rank=rank)])
    return con.execute(
        "SELECT id FROM source WHERE feed_key=?", (f"{domain}-feed",)).fetchone()["id"]


def _add_article(con, domain, title, published_at, summary="", rank=1.0):
    sid = _add_source(con, domain, rank)
    con.execute(
        "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
        " published_at, time_estimated, fetched_at) VALUES(?,?,?,?,?,?,?,?,0,?)",
        (f"h{title}{domain}", f"https://{domain}/{abs(hash(title))}", sid, title,
         summary, "thoi-su", "vi", published_at, NOW),
    )
    dfstore.bump(con, published_at[:10], [{"seed"}])


def test_same_event_from_two_outlets_lands_in_one_story(con):
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
                 "2026-08-14T09:00:00Z")
    _add_article(con, "b.vn", "Ngân hàng Nhà nước điều chỉnh tỷ giá trung tâm",
                 "2026-08-14T09:10:00Z")
    stats = cluster.run(con, now=NOW)
    assert stats["new_stories"] == 1
    assert stats["assigned"] == 2
    row = con.execute("SELECT n_articles, n_domains FROM story").fetchone()
    assert (row["n_articles"], row["n_domains"]) == (2, 2)


def test_unrelated_news_stay_apart(con):
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
                 "2026-08-14T09:00:00Z")
    _add_article(con, "b.vn", "Đội tuyển bóng đá thắng trận giao hữu tối qua",
                 "2026-08-14T09:05:00Z")
    cluster.run(con, now=NOW)
    assert con.execute("SELECT COUNT(*) FROM story").fetchone()[0] == 2


def test_article_older_than_process_window_is_left_unassigned(con):
    _add_article(con, "a.vn", "Tin rất cũ về tỷ giá trung tâm",
                 "2026-08-10T09:00:00Z")          # > 72 giờ trước NOW
    stats = cluster.run(con, now=NOW)
    assert stats["assigned"] == 0
    assert con.execute(
        "SELECT COUNT(*) FROM article WHERE story_id IS NULL").fetchone()[0] == 1


def test_two_feeds_of_one_outlet_count_as_one_domain(con):
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
                 "2026-08-14T09:00:00Z")
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm hôm nay",
                 "2026-08-14T09:02:00Z")
    cluster.run(con, now=NOW)
    row = con.execute("SELECT n_articles, n_domains FROM story").fetchone()
    assert row["n_domains"] == 1


def test_representative_title_comes_from_highest_ranked_source(con):
    _add_article(con, "low.vn", "Tỷ giá trung tâm nhích lên phiên sáng",
                 "2026-08-14T09:00:00Z", rank=0.5)
    _add_article(con, "high.vn", "Ngân hàng Nhà nước nâng tỷ giá trung tâm phiên sáng",
                 "2026-08-14T09:05:00Z", rank=2.0)
    cluster.run(con, now=NOW)
    title = con.execute("SELECT title FROM story").fetchone()["title"]
    assert title.startswith("Ngân hàng Nhà nước")


def test_rerun_is_idempotent(con):
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
                 "2026-08-14T09:00:00Z")
    cluster.run(con, now=NOW)
    stats = cluster.run(con, now=NOW)
    assert stats == {"assigned": 0, "new_stories": 0}
    assert con.execute("SELECT COUNT(*) FROM story").fetchone()[0] == 1


def test_refresh_all_picks_up_new_section(con):
    _add_article(con, "a.vn", "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
                 "2026-08-14T09:00:00Z")
    cluster.run(con, now=NOW)
    assert con.execute("SELECT section FROM story").fetchone()["section"] == "thoi-su"

    con.execute("UPDATE article SET section='kinh-te'")
    assert cluster.refresh_all(con, now=NOW) == 1
    assert con.execute("SELECT section FROM story").fetchone()["section"] == "kinh-te"
