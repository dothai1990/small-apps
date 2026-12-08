from newsradio import sections, sources


def test_infers_from_url_path():
    assert sections.classify("https://dantri.com.vn/the-gioi/abc.htm", "thoi-su") == "the-gioi"
    assert sections.classify("https://vnexpress.net/giai-tri/x-123.html", "thoi-su") == "showbiz"
    assert sections.classify("https://cafef.vn/chung-khoan/y.chn", "kinh-te") == "kinh-te"
    assert sections.classify("https://tuoitre.vn/the-thao/z.htm", "thoi-su") == "the-thao"


def test_falls_back_to_feed_section_when_no_rule_matches():
    assert sections.classify("https://vnanet.vn/vi/bai-viet-123.html", "thoi-su") == "thoi-su"
    assert sections.classify("https://example.com/abc", None) is None


def test_first_matching_rule_wins():
    # /the-gioi/ đứng trước /kinh-te/ trong bảng luật
    url = "https://vnexpress.net/the-gioi/kinh-te-my-123.html"
    assert sections.classify(url, "thoi-su") == "the-gioi"


def test_matching_is_case_insensitive_and_ignores_query():
    assert sections.classify("https://X.VN/The-Gioi/a.htm?p=1", "thoi-su") == "the-gioi"


def test_reclassify_updates_existing_rows(con):
    sources.sync_to_db(con, [{
        "feed_key": "f", "domain": "d.vn", "name": "D", "feed_url": "https://d.vn/rss",
        "section": "thoi-su", "lang": "vi", "default_tz": "+07:00",
        "rank": 1.0, "enabled": True}])
    sid = con.execute("SELECT id FROM source").fetchone()["id"]
    for i, url in enumerate(["https://d.vn/giai-tri/a.htm", "https://d.vn/khong-ro/b.htm"]):
        con.execute(
            "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
            " published_at, time_estimated, fetched_at)"
            " VALUES(?,?,?,'t','','thoi-su','vi','2026-08-14T09:00:00Z',0,"
            " '2026-08-14T09:00:00Z')", (f"h{i}", url, sid))

    changed = sections.reclassify(con)
    assert changed == 1
    rows = dict(con.execute("SELECT url, section FROM article").fetchall())
    assert rows["https://d.vn/giai-tri/a.htm"] == "showbiz"
    assert rows["https://d.vn/khong-ro/b.htm"] == "thoi-su"


def test_keyword_layer_catches_flat_urls():
    """VnExpress/Tuổi Trẻ dùng URL phẳng — phải đoán từ tiêu đề."""
    assert sections.classify("https://vnexpress.net/tin-abc-123.html", "thoi-su",
                             "Ông Trump cắt giảm quy mô tập trận Mỹ - Hàn") == "the-gioi"
    assert sections.classify("https://tuoitre.vn/abc-100.htm", "thoi-su",
                             "HLV Tan Cheng Hoe nói về trận gặp đội tuyển Việt Nam") \
        == "the-thao"


def test_story_mentioning_vietnam_is_not_world_news():
    """'Trung Quốc chi 1 tỷ USD mua sầu riêng Việt Nam' là tin Việt Nam."""
    out = sections.classify("https://vietnamnet.vn/abc-123.html", "kinh-te",
                            "Trung Quốc chi gần 1 tỷ USD mua sầu riêng Việt Nam")
    assert out != "the-gioi"


def test_url_layer_still_wins_over_keywords():
    out = sections.classify("https://dantri.com.vn/the-gioi/abc.htm", "thoi-su",
                            "Lợi nhuận ngân hàng tăng mạnh")
    assert out == "the-gioi"


def test_vietnam_in_title_always_means_domestic():
    """Quy tắc người dùng chốt: tin có nhắc Việt Nam thì là tin trong nước."""
    # feed thế giới (BBC Tiếng Việt), URL không có dấu hiệu chuyên mục
    assert sections.classify("https://www.bbc.com/vietnamese/articles/abc", "the-gioi",
                             "Sự cố khiến máy bay Vietnam Airlines quay đầu về Munich") \
        == "thoi-su"
    # URL nói thẳng là thế giới, nhưng tiêu đề nhắc Việt Nam
    assert sections.classify("https://dantri.com.vn/the-gioi/abc.htm", "thoi-su",
                             "Trung Quốc tăng mua nông sản Việt Nam") != "the-gioi"
    # không nhắc Việt Nam thì vẫn là tin thế giới
    assert sections.classify("https://vnexpress.net/abc-1.html", "thoi-su",
                             "Ông Trump gặp Tổng thống Hàn Quốc") == "the-gioi"


def test_sports_names_are_recognised_on_flat_urls():
    """'Ronaldo tiết lộ chuyện giải nghệ' và 'Arsenal lập kỷ lục' từng vào thoi-su."""
    for title in ("Ronaldo bất ngờ tiết lộ chuyện sắp giải nghệ",
                  "Arsenal lập kỷ lục lịch sử tại Siêu cúp Anh",
                  "Trọng tài nhờ Messi kiềm chế đồng đội ở chung kết World Cup"):
        assert sections.classify("https://vnexpress.net/abc-1.html", "thoi-su", title) \
            == "the-thao", title


def test_sync_story_sections_fixes_stale_labels(con):
    """Bản tin đọc story.section — reclassify chỉ sửa article.section."""
    sources.sync_to_db(con, [{
        "feed_key": "f", "domain": "d.vn", "name": "D", "feed_url": "https://d.vn/rss",
        "section": "thoi-su", "lang": "vi", "default_tz": "+07:00",
        "rank": 1.0, "enabled": True}])
    sid = con.execute("SELECT id FROM source").fetchone()["id"]
    st = con.execute("INSERT INTO story(centroid,title,section,first_seen_at,last_seen_at,"
                     " n_articles,n_domains) VALUES('{}','Ronaldo giải nghệ','thoi-su',"
                     "'2026-08-17T00:00:00Z','2026-08-17T00:00:00Z',1,1)").lastrowid
    art = con.execute(
        "INSERT INTO article(url_hash,url,source_id,title,summary,section,lang,"
        " published_at,time_estimated,fetched_at,story_id)"
        " VALUES('h','https://d.vn/x',?,'Ronaldo giải nghệ','','the-thao','vi',"
        "'2026-08-17T00:00:00Z',0,'2026-08-17T00:00:00Z',?)", (sid, st)).lastrowid
    con.execute("UPDATE story SET rep_article_id=? WHERE id=?", (art, st))

    assert sections.sync_story_sections(con) == 1
    assert con.execute("SELECT section FROM story").fetchone()["section"] == "the-thao"
    assert sections.sync_story_sections(con) == 0          # chạy lại không sửa gì thêm


def test_weather_gets_its_own_section():
    for title in ("Thời tiết ngày 17/8: Bắc Bộ ngày nắng, từ đêm nay mưa lớn",
                  "Bắc Bộ và Bắc Trung Bộ bước vào đợt mưa lớn diện rộng",
                  "Nắng nóng gay gắt kéo dài ở Trung Bộ"):
        assert sections.classify("https://vnexpress.net/abc-1.html", "thoi-su", title) \
            == "thoi-tiet", title


def test_foreign_weather_stays_world_news():
    """'Mưa lụt kỷ lục ở Nhật Bản' là tin thế giới, không phải dự báo thời tiết VN."""
    out = sections.classify("https://dantri.com.vn/abc.htm", "thoi-su",
                            "Mưa lụt kỷ lục ở Nhật Bản, 4 người chết")
    assert out == "the-gioi"
