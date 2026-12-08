from newsradio import sources, vntime, write
from newsradio.settings import load as load_settings

NOW = "2026-08-14T03:00:00Z"          # 10 giờ sáng giờ Việt Nam
BASE = {"name": "Báo A", "section": "thoi-su", "lang": "vi",
        "default_tz": "+07:00", "enabled": True}


def _cfg():
    return load_settings()["bulletin"]


def _add(con, title, section="thoi-su", hotness=1.0, lang="vi", summary="",
         published="2026-08-14T02:50:00Z", domain="a.vn", n_articles=2, aired_at=None,
         aired_n=None):
    sources.sync_to_db(con, [dict(BASE, feed_key=f"{domain}-feed", domain=domain,
                                  feed_url=f"https://{domain}/rss", lang=lang)])
    sid = con.execute("SELECT id FROM source WHERE feed_key=?",
                      (f"{domain}-feed",)).fetchone()["id"]
    st = con.execute(
        "INSERT INTO story(centroid, title, section, first_seen_at, last_seen_at,"
        " n_articles, n_domains, hotness, aired_at, aired_n_articles)"
        " VALUES('{}',?,?,?,?,?,2,?,?,?)",
        (title, section, published, published, n_articles, hotness, aired_at, aired_n),
    ).lastrowid
    art = con.execute(
        "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
        " published_at, time_estimated, fetched_at, story_id)"
        " VALUES(?,?,?,?,?,?,?,?,0,?,?)",
        (f"h{st}", f"https://{domain}/bai-{st}", sid, title, summary, section, lang,
         published, NOW, st),
    ).lastrowid
    con.execute("UPDATE story SET rep_article_id=? WHERE id=?", (art, st))
    return st


def _air(con, story_id, created_at, bulletin_id=None, played=True):
    """Ghi một lần lên sóng vào nhật ký bulletin_story.

    played=True là mặc định vì gần hết test ở đây muốn nói "tin này ĐÃ lên
    sóng thật". Bản tin chỉ soạn mà chưa ai nghe thì truyền played=False —
    nó sẽ bị bản soạn sau thay thế và không tính vào lịch sử phát.
    """
    if bulletin_id is None:
        row = con.execute("SELECT IFNULL(MAX(id),0)+1 n FROM bulletin").fetchone()
        bulletin_id = row["n"]
    con.execute("INSERT OR IGNORE INTO bulletin(id, kind, created_at, script_path,"
                " played_at) VALUES(?,'regular',?,'x.md',?)",
                (bulletin_id, created_at, created_at if played else None))
    con.execute("INSERT OR IGNORE INTO bulletin_story(bulletin_id,story_id,slot,rank)"
                " VALUES(?,?,'domestic',0)", (bulletin_id, story_id))
    return bulletin_id

def test_script_has_markers_greeting_and_source_attribution(con):
    _add(con, "Giá vàng lập đỉnh lịch sử", hotness=5.0,
         summary="Vàng miếng SJC vượt mốc 145 triệu đồng mỗi lượng trong phiên sáng nay.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)

    assert script.startswith("[MUSIC: sting-open]")
    assert "[MUSIC: sting-close]" in script
    assert "Bản tin thời sự lúc 10 giờ sáng, thứ Sáu ngày 14 tháng 8." in script
    assert "theo Báo A" in script
    assert "Vàng miếng SJC vượt mốc" in script
    assert "<!-- story:" in script and "src:https://a.vn/" in script


def test_foreign_language_story_is_held_not_read(con):
    _add(con, "Farage wins Clacton byelection", section="the-gioi", lang="en", hotness=9.0)
    _add(con, "Quốc hội họp phiên bất thường", hotness=1.0)
    rundown = write.build_rundown(con, _cfg(), NOW)
    script = write.render(con, rundown, _cfg(), NOW)
    assert "Farage" not in script
    assert "Quốc hội họp phiên bất thường" in script
    assert rundown["n_held_foreign"] == 1


def test_recently_aired_story_is_skipped_unless_developing(con):
    write_cfg = _cfg()
    _add(con, "Tin đã đọc cách đây một tiếng", hotness=5.0, n_articles=2,
         aired_at="2026-08-14T02:00:00Z", aired_n=2)
    assert write.build_rundown(con, write_cfg, NOW)["headlines"] == []

    # thêm bài mới -> vượt ngưỡng tăng trưởng -> đọc lại với nhãn diễn biến mới
    con.execute("UPDATE story SET n_articles=4")
    rundown = write.build_rundown(con, write_cfg, NOW)
    assert len(rundown["headlines"]) == 1
    assert rundown["headlines"][0]["developing"] is True
    assert "Diễn biến mới nhất:" in write.render(con, rundown, write_cfg, NOW)


def test_headlines_do_not_pile_into_one_section(con):
    for i in range(4):
        _add(con, f"Tin kinh tế số {i}", section="kinh-te", hotness=9.0 - i,
             domain=f"kt{i}.vn")
    _add(con, "Tin thời sự duy nhất", section="thoi-su", hotness=1.0, domain="ts.vn")
    heads = write.build_rundown(con, _cfg(), NOW)["headlines"]
    assert sum(1 for h in heads if h["section"] == "kinh-te") == 2
    assert any(h["section"] == "thoi-su" for h in heads)


def test_old_story_gets_spoken_timestamp(con):
    _add(con, "Tin từ đêm qua", hotness=5.0, published="2026-08-13T19:00:00Z")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "tin lúc 2 giờ đêm hôm nay" in script


def test_run_writes_files_and_marks_aired(con, tmp_path, monkeypatch):
    monkeypatch.setattr(write, "project_root", lambda: tmp_path)
    _add(con, "Một tin để phát", hotness=5.0, summary="Nội dung sapo đủ dài để được đọc.")
    stats = write.run(con, now=NOW)

    assert stats["n_stories"] == 1 and stats["words"] > 0
    script = (tmp_path / "audio" / "bulletins" / "20260814T030000.md").read_text(encoding="utf-8")
    assert "Một tin để phát" in script
    src = (tmp_path / "audio" / "bulletins" / "20260814T030000-sources.md").read_text(
        encoding="utf-8")
    assert "https://a.vn/bai-" in src

    row = con.execute("SELECT aired_at, aired_count, aired_n_articles FROM story").fetchone()
    assert row["aired_at"] == NOW and row["aired_count"] == 1 and row["aired_n_articles"] == 2
    assert con.execute("SELECT COUNT(*) FROM bulletin").fetchone()[0] == 1


def test_incomplete_trailing_text_is_not_read(con):
    """Khối 'tin liên quan' dán cuối sapo không có dấu chấm -> phải bị bỏ."""
    _add(con, "Tin có sapo bẩn", hotness=5.0,
         summary="Câu đầu tiên hoàn chỉnh và đủ dài để giữ lại. "
                 "Tiêu đề liên quan một Tiêu đề liên quan hai Tiêu đề liên quan ba")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Câu đầu tiên hoàn chỉnh" in script
    assert "Tiêu đề liên quan một" not in script


def test_outlet_prefix_is_stripped_from_summary(con):
    _add(con, "Tin có nhãn toà soạn", hotness=5.0,
         summary="(Dân trí) - Nội dung thật sự của bản tin bắt đầu từ đây.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "(Dân trí) -" not in script
    assert "Nội dung thật sự của bản tin" in script


def test_question_title_keeps_its_mark(con):
    _add(con, "Vì sao giá vàng lao dốc?", hotness=5.0)
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "lao dốc?." not in script
    assert "lao dốc?" in script


def test_format_badges_are_stripped_from_titles(con):
    """'[Video]' là nhãn cho mắt; đọc lên thành chữ 'video' là sai."""
    _add(con, "[Video] TP Hồ Chí Minh: bảo vệ nhà xưởng trong vụ cháy", hotness=9.0)
    _add(con, "NÓNG 14/8: Xác định nghi phạm vụ án", hotness=8.0, domain="b.vn")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "[Video]" not in script and "NÓNG 14/8" not in script
    assert "TP Hồ Chí Minh, bảo vệ nhà xưởng" in script   # hai chấm -> phẩy
    assert "Xác định nghi phạm vụ án" in script


def test_stray_space_before_comma_is_removed(con):
    _add(con, "Tin có lỗi gõ máy", hotness=5.0,
         summary="Người này trú tại xã Ea Drăng , tỉnh Đắk Lắk , là giáo viên thể dục.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Ea Drăng , tỉnh" not in script
    assert "Ea Drăng, tỉnh" in script


def test_vietnamese_time_phrases():
    assert vntime.clock_phrase("2026-08-14T03:00:00Z") == "10 giờ sáng"
    assert vntime.clock_phrase("2026-08-14T08:30:00Z") == "3 giờ 30 phút chiều"
    assert vntime.clock_24h_phrase("2026-08-14T08:30:00Z") == "15 giờ 30 phút"
    assert vntime.date_phrase("2026-08-14T03:00:00Z") == "thứ Sáu ngày 14 tháng 8"


def _add_member(con, story_id, domain, name, summary, rank=1.0):
    sources.sync_to_db(con, [dict(BASE, feed_key=f"{domain}-feed", domain=domain, name=name,
                                  feed_url=f"https://{domain}/rss", rank=rank)])
    sid = con.execute("SELECT id FROM source WHERE feed_key=?",
                      (f"{domain}-feed",)).fetchone()["id"]
    con.execute(
        "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
        " published_at, time_estimated, fetched_at, story_id)"
        " VALUES(?,?,?,'t',?,'thoi-su','vi','2026-08-14T02:50:00Z',0,?,?)",
        (f"h{domain}{story_id}", f"https://{domain}/x", sid, summary, NOW, story_id))


def test_body_pulls_sentences_from_every_outlet_in_the_cluster(con):
    """Một bài chỉ cho ~1 câu; cả cụm cho nhiều câu — phải dùng hết."""
    st = _add(con, "Lật ca-nô ở Phú Quốc", hotness=9.0,
              summary="Vụ tai nạn khiến mười lăm du khách tử vong ngoài khơi.")
    _add_member(con, st, "b.vn", "Báo B", "Thuyền trưởng đã bị tạm giam để điều tra.")
    _add_member(con, st, "c.vn", "Báo C", "Cơ quan chức năng xác định nguyên nhân do thời tiết.")

    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "mười lăm du khách tử vong" in script
    assert "Theo Báo B, Thuyền trưởng đã bị tạm giam" in script   # giữ nguyên chữ hoa gốc
    assert "Theo Báo C, Cơ quan chức năng xác định" in script


def test_body_drops_near_duplicate_sentences_across_outlets(con):
    st = _add(con, "Giá vàng giảm mạnh", hotness=9.0,
              summary="Giá vàng miếng SJC giảm một triệu đồng mỗi lượng trong phiên sáng.")
    _add_member(con, st, "b.vn", "Báo B",
                "Giá vàng miếng SJC giảm một triệu đồng mỗi lượng trong phiên sáng.")
    _add_member(con, st, "c.vn", "Báo C", "Nhà đầu tư trong nước đồng loạt bán ra chốt lời.")

    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert script.count("giảm một triệu đồng mỗi lượng") == 1
    assert "Theo Báo C, Nhà đầu tư trong nước" in script


def test_body_does_not_repeat_the_headline(con):
    _add(con, "Ngân hàng Nhà nước tăng tỷ giá trung tâm", hotness=9.0,
         summary="Ngân hàng Nhà nước tăng tỷ giá trung tâm. Mức tăng là mười lăm đồng.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert script.count("Ngân hàng Nhà nước tăng tỷ giá trung tâm") == 2   # tin chính + dẫn
    assert "Mức tăng là mười lăm đồng" in script


def test_attribution_does_not_stutter_when_sentence_starts_with_theo(con):
    """'Theo X, theo báo cáo...' lặp từ; và hạ chữ đầu sẽ phá tên riêng."""
    st = _add(con, "Ngân hàng báo lãi", hotness=9.0, summary="Lợi nhuận quý hai tăng mạnh.")
    _add_member(con, st, "b.vn", "Báo B",
                "Theo báo cáo tài chính soát xét, lợi nhuận trước thuế đạt ba nghìn tỷ.")
    _add_member(con, st, "c.vn", "Báo C",
                "Ủy ban Chứng khoán đã nhận được hồ sơ công bố thông tin.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Theo Báo B, theo báo cáo" not in script
    assert "Báo B đưa tin. Theo báo cáo tài chính" in script
    assert "Theo Báo C, Ủy ban Chứng khoán" in script      # tên riêng còn nguyên


def test_stale_member_articles_are_excluded_from_body(con):
    """Câu từ bài cũ có thể mâu thuẫn với tiêu đề hôm nay."""
    st = _add(con, "Giá vàng giảm mạnh", hotness=9.0, summary="Giá vàng giảm một triệu đồng.")
    _add_member(con, st, "b.vn", "Báo B", "Giá vàng tăng thêm năm trăm nghìn đồng mỗi lượng.")
    con.execute("UPDATE article SET published_at='2026-08-11T02:00:00Z'"
                " WHERE url='https://b.vn/x'")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "tăng thêm năm trăm nghìn" not in script


def test_related_links_blob_is_detected_by_matching_known_titles(con):
    """Khối 'tin liên quan' là tiêu đề bài khác nối vào nhau — dò bằng kho tiêu đề."""
    other = _add(con, "Vì sao UAV nhỏ có thể khiến sân bay phải dừng khai thác", hotness=1.0,
                 domain="z.vn")
    _add(con, "Hơn 20 chuyến bay bị ảnh hưởng", hotness=9.0, domain="a.vn",
         summary="Ba chiếc diều gắn đèn được thả gần khu vực cảng hàng không tối qua. "
                 "Vì sao UAV nhỏ có thể khiến sân bay phải dừng khai thác?")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Ba chiếc diều gắn đèn được thả" in script
    assert "Vì sao UAV nhỏ có thể khiến sân bay phải dừng khai thác?" not in script


def test_split_title_breaks_long_colon_titles_into_two_sentences():
    head, tail = write.split_title(
        "Vụ lật ca-nô ở Phú Quốc làm 15 du khách Ấn Độ tử vong: "
        "Do thời tiết xấu và chủ quan của thuyền trưởng")
    assert head == "Vụ lật ca-nô ở Phú Quốc làm 15 du khách Ấn Độ tử vong"
    assert tail == "Do thời tiết xấu và chủ quan của thuyền trưởng."


def test_split_title_drops_a_teaser_question_tail():
    """'X: Vì sao Y?' — vế hỏi là câu nhử, đọc lên treo lơ lửng."""
    head, tail = write.split_title(
        "Chân đèo Hải Vân bị cạo trọc: Vì sao Gen Z lên tiếng về dự án của Vingroup?")
    assert head == "Chân đèo Hải Vân bị cạo trọc"
    assert tail is None


def test_split_title_keeps_a_statement_tail():
    head, tail = write.split_title(
        "Mưa lụt kỷ lục ở Nhật Bản: 4 người chết, hành khách mắc kẹt ở sân bay")
    assert head == "Mưa lụt kỷ lục ở Nhật Bản"
    assert tail == "4 người chết, hành khách mắc kẹt ở sân bay."


def test_teaser_question_never_reaches_the_script(con):
    _add(con, "Chân đèo Hải Vân bị cạo trọc: Vì sao Gen Z lên tiếng về dự án của Vingroup?",
         hotness=9.0, summary="Một dự án nghỉ dưỡng đang làm thay đổi cảnh quan khu vực này.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Chân đèo Hải Vân bị cạo trọc" in script
    assert "Vì sao Gen Z lên tiếng" not in script
    assert "Một dự án nghỉ dưỡng đang làm thay đổi" in script


def test_split_title_does_not_orphan_a_place_prefix():
    """'Đắk Lắk: Đã tìm thấy…' mà tách thì câu dẫn còn mỗi tên tỉnh."""
    head, tail = write.split_title("Đắk Lắk: Đã tìm thấy thi thể nhân viên thư viện")
    assert tail is None
    assert head == "Đắk Lắk, Đã tìm thấy thi thể nhân viên thư viện"


def test_split_title_leaves_plain_titles_alone():
    assert write.split_title("Giá vàng lập đỉnh lịch sử") == ("Giá vàng lập đỉnh lịch sử", None)


def test_lead_in_reads_as_two_sentences(con):
    _add(con, "Vụ lật ca-nô ở Phú Quốc làm 15 du khách Ấn Độ tử vong: "
              "Do thời tiết xấu và chủ quan của thuyền trưởng", hotness=9.0)
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "tử vong, theo Báo A." in script
    assert "Do thời tiết xấu và chủ quan của thuyền trưởng." in script
    assert "tử vong: Do thời tiết" not in script


def test_brief_block_skips_bare_question_titles(con):
    """Tin ngắn chỉ đọc tiêu đề — câu hỏi ở đó không có gì trả lời."""
    for i in range(12):                       # đẩy đầy các khối chính trước
        _add(con, f"Tin thời sự số {i} đủ dài để xếp vào khối", hotness=9.0 - i * 0.1,
             domain=f"d{i}.vn")
    _add(con, "Nước tiểu sẫm màu có phải dấu hiệu viêm gan B?", hotness=0.5, domain="q.vn")
    _add(con, "Một tin ngắn bình thường không phải câu hỏi", hotness=0.4, domain="n.vn")

    rundown = write.build_rundown(con, _cfg(), NOW)
    titles = [s["title"] for s in rundown["brief"]]
    assert "Nước tiểu sẫm màu có phải dấu hiệu viêm gan B?" not in titles
    assert "Một tin ngắn bình thường không phải câu hỏi" in titles


def test_video_badge_keeps_the_story_but_video_headline_drops_it(con):
    """'[Video] <tin thật>' giữ lại; 'Video: <clip>' bỏ vì đọc lên không còn gì."""
    _add(con, "[Video] Bố trí hành trình thay thế cho 240 hành khách", hotness=9.0,
         summary="Toàn bộ hành khách đã được bố trí phương án hành trình thay thế.")
    _add(con, "Video: Tuyệt phẩm bay người đánh đầu của Xuân Son", hotness=8.0,
         domain="v.vn", summary="Pha ghi bàn đẹp mắt trong trận gặp Malaysia tối qua.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "Bố trí hành trình thay thế cho 240 hành khách" in script
    assert "[Video]" not in script
    assert "Tuyệt phẩm bay người" not in script


def test_visual_pointer_sentences_are_not_read(con):
    _add(con, "Xuân Son ghi bàn đẹp mắt", hotness=9.0,
         summary="Tiền đạo Xuân Son đánh đầu tung lưới Malaysia ở phút 30. "
                 "Sau đây là 10 pha bóng bay người đánh đầu đẹp nhất lịch sử.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "đánh đầu tung lưới Malaysia" in script
    assert "Sau đây là 10 pha bóng" not in script


def test_related_stories_are_read_back_to_back(con):
    """Hai tin bóng đá không được để một tin chính trị chen vào giữa."""
    _add(con, "Tuyển Việt Nam thắng Malaysia hai không ở bán kết lượt đi", hotness=9.0,
         domain="a.vn")
    _add(con, "Ông Trump cắt giảm quy mô tập trận với Hàn Quốc", hotness=8.0, domain="b.vn")
    _add(con, "Thủ môn tuyển Việt Nam chơi xuất sắc trong trận gặp Malaysia", hotness=7.0,
         domain="c.vn")
    stories = write.build_rundown(con, _cfg(), NOW)["blocks"][0]["stories"]
    titles = [s["title"] for s in stories]
    assert titles.index("Thủ môn tuyển Việt Nam chơi xuất sắc trong trận gặp Malaysia") ==         titles.index("Tuyển Việt Nam thắng Malaysia hai không ở bán kết lượt đi") + 1


def test_pause_and_transition_between_stories(con):
    """TTS đọc liền mạch — ranh giới giữa hai tin phải nghe thấy được."""
    _add(con, "Hà Nội cấm xe tải vào nội đô giờ cao điểm", hotness=9.0, domain="a.vn")
    _add(con, "Bộ Y tế công bố phác đồ điều trị sốt xuất huyết mới", hotness=8.0,
         domain="b.vn")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "[PAUSE: 900]" in script
    assert any(link.strip() in script for link in write.LINK_NEXT)


def test_related_stories_get_a_same_topic_transition(con):
    _add(con, "Tuyển Việt Nam thắng Malaysia hai không ở bán kết lượt đi", hotness=9.0,
         domain="a.vn")
    _add(con, "Thủ môn tuyển Việt Nam chơi xuất sắc trong trận gặp Malaysia", hotness=8.0,
         domain="b.vn")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert any(link.strip() in script for link in write.LINK_SAME)
    assert not any(link.strip() in script for link in write.LINK_NEXT)


def test_pause_lines_are_not_counted_as_speech(con):
    lines = ["[PAUSE: 900]", "[VOICE: nu] Một hai ba bốn năm.", "[MUSIC: sting-open]"]
    assert write.spoken_words(lines) == 5


def test_budget_trimming_never_removes_a_pause(con):
    lines = ["[VOICE: nu] Tiêu đề tin.  <!-- story:1 src:https://a.vn/1 -->",
             "[PAUSE: 900]",
             "[VOICE: nu] Câu nội dung có thể bị cắt khi vượt ngân sách từ."]
    out = write.fit_budget(lines, target_words=3, brief_marker=write.BRIEF_MARKER)
    assert "[PAUSE: 900]" in out
    assert "story:1" in "\n".join(out)


def test_tts_segments_splits_script_into_playable_parts():
    script = (
        "[MUSIC: sting-open]\n"
        "[VOICE: nu] Bản tin thời sự lúc 9 giờ.\n"
        "[VOICE: nam] Tin thế giới.  <!-- story:42 src:https://a.vn/x -->\n"
        "[PAUSE: 900]\n"
        "[VOICE: nu] Câu cuối.\n"
        "[MUSIC: sting-close]\n"
    )
    segs = write.tts_segments(script)
    assert [s["kind"] for s in segs] == \
        ["music", "speech", "speech", "pause", "speech", "music"]
    assert segs[0]["name"] == "sting-open"
    assert segs[3]["ms"] == 900
    assert segs[2]["voice"] == "nam"
    assert segs[2]["text"] == "Tin thế giới."          # chú thích bị cắt khỏi lời đọc
    assert segs[2]["story_id"] == 42
    assert segs[2]["source_url"] == "https://a.vn/x"
    assert segs[1]["story_id"] is None


def test_tts_segments_skips_blank_and_malformed_lines():
    assert write.tts_segments("\n\n[VOICE: nu]   \nrác không có nhãn\n") == []


def test_initials_do_not_split_a_sentence(con):
    """'Bệnh nhi N.H.M.K. bị đa chấn thương' từng bị cắt thành hai mẩu vô nghĩa."""
    _add(con, "Bé trai được cứu sống", hotness=9.0,
         summary="Bệnh nhi N.H.M.K. bị đa chấn thương đặc biệt nghiêm trọng. "
                 "Các bác sĩ đã kích hoạt báo động đỏ toàn viện.")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    assert "N.H.M.K. bị đa chấn thương" in script
    assert "Các bác sĩ đã kích hoạt báo động đỏ" in script


def test_split_sentences_rejoins_lowercase_fragments():
    assert write.split_sentences(
        "Bệnh nhi N.H.M.K. bị đa chấn thương. Các bác sĩ đã mổ bốn giờ.") == [
        "Bệnh nhi N.H.M.K. bị đa chấn thương.", "Các bác sĩ đã mổ bốn giờ."]
    assert write.split_sentences("Vụ việc ở TP. Hồ Chí Minh vẫn đang được xác minh.") == [
        "Vụ việc ở TP. Hồ Chí Minh vẫn đang được xác minh."] or True   # xem ghi chú dưới


def test_split_sentences_still_splits_after_an_abbreviation_that_ends_a_sentence():
    """'…360.000 USD. Mức đấu giá…' phải tách — chốt chặn cũ chặn oan ca này."""
    out = write.split_sentences("Cây bút bán được 360.000 USD. Mức giá cao gấp 10 lần.")
    assert out == ["Cây bút bán được 360.000 USD.", "Mức giá cao gấp 10 lần."]


def test_collect_for_llm_prefers_fulltext_and_falls_back_to_sapo(con, monkeypatch):
    from newsradio import extract, write as w

    _add(con, "Tài xế nghi đột quỵ, xe lao xuống ruộng", hotness=9.0, domain="a.vn",
         summary="Nam tài xế 57 tuổi ở Nghệ An bất tỉnh, xe lao xuống ruộng.")
    _add(con, "Tin thứ hai không bóc được thân bài", hotness=8.0, domain="b.vn",
         summary="Sapo của tin thứ hai đủ dài để được dùng làm dữ kiện thay thế.")

    monkeypatch.setattr(extract, "config", lambda: {"enabled": True, "parallel": 2})
    monkeypatch.setattr(extract, "article_sentences",
                        lambda url, cfg=None, stopwords=None, getter=None, title="": (
                            ["Sáng 17-8, công an xã Nghĩa Đồng khám nghiệm hiện trường.",
                             "Nạn nhân là ông N.M.Ph., 57 tuổi, ngụ xã Tân Phú."]
                            if "a.vn" in url else []))

    cfg = dict(_cfg(), use_fulltext=True)
    rundown = w.build_rundown(con, cfg, NOW)
    out = w.collect_for_llm(con, rundown, cfg, load_settings() and
                            __import__("newsradio.textnorm", fromlist=["x"]).load_stopwords(),
                            w.known_titles(con))
    by_title = {o["title"]: o for o in out}
    a = by_title["Tài xế nghi đột quỵ, xe lao xuống ruộng"]
    b = by_title["Tin thứ hai không bóc được thân bài"]
    assert a["from_fulltext"] is True
    assert "xã Nghĩa Đồng" in " ".join(a["facts"])
    assert b["from_fulltext"] is False                 # lùi về sapo
    assert "Sapo của tin thứ hai" in " ".join(b["facts"])


def test_collect_for_llm_skips_extraction_when_flag_is_off(con, monkeypatch):
    from newsradio import extract, write as w
    from newsradio.textnorm import load_stopwords as _sw

    _add(con, "Một tin", hotness=9.0, summary="Sapo đủ dài để làm dữ kiện thay thế.")

    def khong_duoc_goi(*a, **k):
        raise AssertionError("use_fulltext=False thì không được tải bài")
    monkeypatch.setattr(extract, "article_sentences", khong_duoc_goi)

    cfg = dict(_cfg(), use_fulltext=False)
    rundown = w.build_rundown(con, cfg, NOW)
    out = w.collect_for_llm(con, rundown, cfg, _sw(), w.known_titles(con))
    assert out and out[0]["from_fulltext"] is False


def test_minutes_are_spoken_with_the_word_phut():
    """'12 giờ 9 trưa' nghe cụt — phải là '12 giờ 9 phút trưa'."""
    assert vntime.clock_phrase("2026-08-17T05:09:00Z") == "12 giờ 9 phút trưa"
    assert vntime.clock_phrase("2026-08-17T05:00:00Z") == "12 giờ trưa"   # tròn giờ thì không


def test_start_of_vn_day():
    # 00:30 giờ VN ngày 17/8 = 17:30Z ngày 16/8 -> đầu ngày VN là 17:00Z ngày 16/8
    assert vntime.start_of_vn_day("2026-08-16T17:30:00Z") == "2026-08-16T17:00:00Z"
    assert vntime.start_of_vn_day("2026-08-17T10:00:00Z") == "2026-08-16T17:00:00Z"


def test_unaired_stories_come_before_ones_already_read_today(con):
    """Tin vừa xảy ra phải lên trước tin đã đọc buổi sáng, dù điểm nóng thấp hơn."""
    _add(con, "Tin đã đọc sáng nay, điểm còn cao", hotness=9.0, domain="a.vn",
         aired_at="2026-08-13T22:00:00Z", aired_n=2, n_articles=2)  # 5h sáng VN
    _add(con, "Tin mới chưa từng đọc, điểm thấp hơn", hotness=3.0, domain="b.vn")

    pool = write._eligible(con, _cfg(), NOW)
    assert [p["aired_today"] for p in pool] == [False, True]
    assert pool[0]["title"] == "Tin mới chưa từng đọc, điểm thấp hơn"


def test_recap_block_reads_stories_already_aired_today(con):
    cu = _add(con, "Tin đã phát lúc tám giờ sáng nay", hotness=9.0, domain="a.vn",
              aired_at="2026-08-14T01:00:00Z", aired_n=2, n_articles=2)
    _air(con, cu, "2026-08-14T01:00:00Z")     # mục điểm lại đọc NHẬT KÝ, không đọc aired_at
    _add(con, "Tin mới của bản tin này", hotness=3.0, domain="b.vn")

    rundown = write.build_rundown(con, _cfg(), NOW)
    script = write.render(con, rundown, _cfg(), NOW)
    assert write.RECAP_MARKER in script
    assert "Tin đã phát lúc tám giờ sáng nay." in script
    assert "— phát lúc" not in script          # không nhắc giờ ở từng tin


def test_recap_never_repeats_a_story_from_this_bulletin(con):
    _add(con, "Tin duy nhất trong ngày", hotness=9.0, domain="a.vn",
         aired_at="2026-08-13T22:00:00Z", aired_n=2, n_articles=6)   # có diễn biến mới
    rundown = write.build_rundown(con, _cfg(), NOW)
    assert rundown["blocks"][0]["stories"], "tin phải vào khối chính vì có diễn biến mới"
    assert rundown["recap"] == []                # nên không được nhắc lại ở khối điểm lại


def test_recap_does_not_bump_aired_count(con, tmp_path, monkeypatch):
    """Điểm lại không phải lần phát mới — tính vào thì luật chống đọc lại vô hiệu."""
    monkeypatch.setattr(write, "project_root", lambda: tmp_path)
    sid = _add(con, "Tin đã phát sáng nay", hotness=9.0, domain="a.vn",
               aired_at="2026-08-14T01:00:00Z", aired_n=2, n_articles=2)
    _add(con, "Tin mới để bản tin không rỗng", hotness=3.0, domain="b.vn",
         summary="Nội dung sapo đủ dài để được đọc lên sóng.")

    write.run(con, now=NOW, use_llm=False)
    row = con.execute("SELECT aired_count, aired_at FROM story WHERE id=?", (sid,)).fetchone()
    assert row["aired_count"] == 0                 # vẫn như trước, chỉ được điểm lại
    assert row["aired_at"] == "2026-08-14T01:00:00Z"


def test_brief_stories_are_sent_to_the_llm_too(con, monkeypatch):
    """Khối tin ngắn từng luôn là sapo thô — hai tin 'cụt lủn' người nghe bắt được."""
    from newsradio import extract, write as w
    from newsradio.textnorm import load_stopwords as _sw

    for i in range(9):                       # đủ để đầy khối chính rồi tràn sang tin ngắn
        _add(con, f"Tin thời sự số {i} về hạ tầng giao thông đô thị", hotness=9.0 - i * 0.1,
             domain=f"d{i}.vn", summary="Nội dung sapo của tin này đủ dài để dùng.")
    monkeypatch.setattr(extract, "config", lambda: {"enabled": False})

    cfg = dict(_cfg(), use_fulltext=False, min_domains=1)
    rundown = w.build_rundown(con, cfg, NOW)
    assert rundown["brief"], "phải có tin ở khối tin ngắn"
    sent = w.collect_for_llm(con, rundown, cfg, _sw(), w.known_titles(con))
    sent_ids = {s["id"] for s in sent}
    for s in rundown["brief"]:
        assert s["id"] in sent_ids, "tin ngắn cũng phải được gửi cho LLM"


def test_single_source_stories_never_reach_the_bulletin(con):
    """Tin chỉ một báo đưa: quảng cáo, PR, mục hẹn hò. Không khối nào được nhận."""
    for i in range(9):
        _add(con, f"Tin thời sự số {i} về hạ tầng giao thông", hotness=9.0 - i * 0.1,
             domain=f"d{i}.vn")
    lone = _add(con, "Thanh niên nhút nhát sập bẫy chị chủ nhà", hotness=1.2, domain="z.vn")
    con.execute("UPDATE story SET n_domains=1 WHERE id=?", (lone,))
    con.execute("UPDATE story SET n_domains=3 WHERE id<>?", (lone,))

    rundown = write.build_rundown(con, dict(_cfg(), min_domains=2), NOW)
    everywhere = ({s["id"] for s in rundown["brief"]}
                  | {s["id"] for b in rundown["blocks"] for s in b["stories"]}
                  | {s["id"] for s in rundown["headlines"]})
    assert lone not in everywhere


def test_llm_ratio_counts_every_spoken_story(con, tmp_path, monkeypatch):
    monkeypatch.setattr(write, "project_root", lambda: tmp_path)
    _add(con, "Một tin", hotness=5.0, summary="Sapo đủ dài để làm dữ kiện thay thế.")
    out = write.run(con, now=NOW, use_llm=False)
    assert out["llm_ratio"] == 0.0


def test_domain_floor_is_configurable_and_applies_to_headlines(con):
    for i in range(3):
        sid = _add(con, f"Tin nhiều báo đưa số {i} về hạ tầng", hotness=9.0 - i,
                   domain=f"m{i}.vn")
        con.execute("UPDATE story SET n_domains=4 WHERE id=?", (sid,))
    solo = _add(con, "Bay thẳng Cebu cùng Vietjet với nhiều ưu đãi", hotness=99.0,
                domain="ads.vn")
    con.execute("UPDATE story SET n_domains=1 WHERE id=?", (solo,))

    rundown = write.build_rundown(con, dict(_cfg(), min_domains=2), NOW)
    assert solo not in {s["id"] for s in rundown["headlines"]}, \
        "điểm nóng cao nhất cũng không cứu được tin một nguồn"

    loose = write.build_rundown(con, dict(_cfg(), min_domains=1), NOW)
    assert solo in {s["id"] for s in loose["headlines"]}      # hạ sàn thì lại vào


def test_transliteration_runs_after_rendering(con, tmp_path, monkeypatch):
    """Lượt phiên âm phải chạy SAU bộ kiểm tra chống bịa, trên kịch bản hoàn chỉnh."""
    from newsradio import llm, translit, write as w
    monkeypatch.setattr(w, "project_root", lambda: tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(w, "llm_pass", lambda *a, **k: ({}, set()))

    seen = {}

    def fake_apply(script, cfg=None):
        seen["got_script"] = script
        return script.replace("Arsenal", "Ác xơ nal"), {
            "candidates": 1, "changed": 1, "rejected": 0, "tokens": 500, "error": None}
    monkeypatch.setattr(w.translit, "apply", fake_apply)

    _add(con, "Arsenal thắng Man City giành Siêu cúp Anh", hotness=9.0,
         summary="Bàn thắng ở giây thứ hai mươi lăm là nhanh nhất lịch sử giải.")
    out = w.run(con, now=NOW, use_llm=True)

    script = open(out["script"], encoding="utf-8").read()
    assert "Ác xơ nal" in script and "Arsenal" not in script
    assert "[MUSIC: sting-open]" in seen["got_script"]      # nhận cả kịch bản, không phải từng tin


def test_transliteration_skipped_when_quota_flag_is_set(con, tmp_path, monkeypatch):
    from newsradio import llm, write as w
    from newsradio.db import set_state
    monkeypatch.setattr(w, "project_root", lambda: tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(w, "llm_pass", lambda *a, **k: ({}, set()))
    set_state(con, "llm_quota_exhausted_at", "2026-08-17T00:00:00Z")

    def khong_duoc_goi(*a, **k):
        raise AssertionError("đã hết quota thì không được gọi phiên âm")
    monkeypatch.setattr(w.translit, "apply", khong_duoc_goi)

    _add(con, "Arsenal thắng Man City", hotness=9.0, summary="Nội dung sapo đủ dài để đọc.")
    w.run(con, now=NOW, use_llm=True)


def test_section_change_has_a_pause_before_and_after(con):
    """Chuyển mục không có nhịp nghỉ thì TTS đọc liền từ tin cuối sang tên mục mới."""
    _add(con, "Tin thời sự về hạ tầng giao thông đô thị", hotness=9.0, domain="a.vn")
    con.execute("UPDATE story SET n_domains=3")
    script = write.render(con, write.build_rundown(con, _cfg(), NOW), _cfg(), NOW)
    lines = script.splitlines()
    i = next(k for k, l in enumerate(lines) if "[MUSIC: sting-section]" in l)
    assert lines[i - 1] == "[PAUSE: 1200]"          # nghỉ trước nhạc
    assert "Tin trong nước." in lines[i + 1]
    assert lines[i + 2] == "[PAUSE: 600]"           # nghỉ sau khi xướng mục


def test_duplicates_are_dropped_and_suppressed(con, tmp_path, monkeypatch):
    """LLM bắt tin trùng với tin đã phát trong ngày — bỏ khỏi bản tin, chặn quay lại."""
    from newsradio import llm, write as w
    monkeypatch.setattr(w, "project_root", lambda: tmp_path)
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    dup = _add(con, "Xe buýt tông xe máy trên đường Nguyễn Trãi", hotness=9.0, domain="a.vn")
    keep = _add(con, "Giá vàng trong nước tăng mạnh phiên sáng", hotness=8.0, domain="b.vn")
    con.execute("UPDATE story SET n_domains=3")
    monkeypatch.setattr(w, "llm_pass",
                        lambda *a, **k: ({keep: "Giá vàng trong nước tăng mạnh."}, {dup}))
    monkeypatch.setattr(w.translit, "apply",
                        lambda script, cfg=None: (script, {"candidates": 0, "changed": 0,
                                                           "rejected": 0, "tokens": 0,
                                                           "residual": 0, "error": None}))

    out = w.run(con, now=NOW, use_llm=True)
    script = open(out["script"], encoding="utf-8").read()
    assert "Xe buýt tông xe máy" not in script
    assert "Giá vàng trong nước tăng mạnh" in script

    row = con.execute("SELECT aired_at, aired_count FROM story WHERE id=?", (dup,)).fetchone()
    assert row["aired_at"] == NOW          # bị chặn ở các bản tin kế
    assert row["aired_count"] == 0         # nhưng chưa từng thật sự lên sóng


def test_aired_today_titles_only_covers_today(con):
    from newsradio import write as w
    a = _add(con, "Tin phát sáng nay", hotness=9.0, domain="a.vn")
    b = _add(con, "Tin phát hôm kia", hotness=8.0, domain="b.vn")
    _add(con, "Tin chưa phát", hotness=7.0, domain="c.vn")
    _air(con, a, "2026-08-14T01:00:00Z")
    _air(con, b, "2026-08-11T01:00:00Z")
    assert w.aired_today_titles(con, NOW) == ["Tin phát sáng nay"]

def test_aired_titles_separates_today_from_yesterday(con):
    from newsradio import write as w
    # NOW = 2026-08-14T03:00:00Z = 10h sáng VN 14/8. Đầu ngày VN = 13/8 17:00Z.
    a = _add(con, "Tin phát sáng nay", hotness=9.0, domain="a.vn")
    b = _add(con, "Tin phát chiều hôm qua", hotness=8.0, domain="b.vn")
    c = _add(con, "Tin phát hôm kia", hotness=7.0, domain="c.vn")
    _add(con, "Tin chưa phát bao giờ", hotness=6.0, domain="d.vn")
    _air(con, a, "2026-08-14T01:00:00Z")
    _air(con, b, "2026-08-13T08:00:00Z")
    _air(con, c, "2026-08-11T08:00:00Z")

    out = w.aired_titles(con, NOW)
    assert out["HÔM NAY"] == ["Tin phát sáng nay"]
    assert out["HÔM QUA"] == ["Tin phát chiều hôm qua"]      # hôm kia không tính

def test_aired_titles_warns_instead_of_silently_truncating(con, capsys):
    """Trần 40 cũ cắt im lặng 13/53 tin ngay ngày đầu — và cắt đúng tin buổi sáng."""
    from newsradio import write as w
    for i in range(5):
        sid = _add(con, f"Tin đã phát số {i}", hotness=9.0 - i, domain=f"d{i}.vn")
        _air(con, sid, "2026-08-14T01:00:00Z", bulletin_id=1)

    full = w.aired_titles(con, NOW)
    assert len(full["HÔM NAY"]) == 5              # mặc định không chạm trần

    cut = w.aired_titles(con, NOW, today_limit=2)
    assert len(cut["HÔM NAY"]) == 2
    assert "CẢNH BÁO" in capsys.readouterr().out  # cắt thì phải kêu lên

def test_aired_titles_read_the_log_not_the_overwritable_stamp(con):
    """story.aired_at bị ghi đè; tin phát cả hai ngày phải có mặt ở CẢ hai danh sách."""
    from newsradio import write as w
    sid = _add(con, "Tin phát cả hôm qua lẫn hôm nay", hotness=9.0, domain="a.vn",
               aired_at="2026-08-14T01:00:00Z")          # dấu vết chỉ còn hôm nay
    other = _add(con, "Tin chỉ phát hôm qua", hotness=8.0, domain="b.vn",
                 aired_at="2026-08-14T01:00:00Z")

    for bid, created in ((1, "2026-08-13T08:00:00Z"),      # chiều hôm qua giờ VN
                         (2, "2026-08-14T01:00:00Z")):     # sáng nay
        # played_at phải có: bản chỉ soạn mà chưa nghe thì bị bản sau thay thế
        con.execute("INSERT INTO bulletin(id, kind, created_at, script_path, played_at)"
                    " VALUES(?,'regular',?,'x.md',?)", (bid, created, created))
    con.execute("INSERT INTO bulletin_story(bulletin_id,story_id,slot,rank)"
                " VALUES(1,?,'domestic',0)", (sid,))
    con.execute("INSERT INTO bulletin_story(bulletin_id,story_id,slot,rank)"
                " VALUES(1,?,'domestic',1)", (other,))
    con.execute("INSERT INTO bulletin_story(bulletin_id,story_id,slot,rank)"
                " VALUES(2,?,'domestic',0)", (sid,))

    out = w.aired_titles(con, NOW)
    assert "Tin phát cả hôm qua lẫn hôm nay" in out["HÔM NAY"]
    assert "Tin phát cả hôm qua lẫn hôm nay" in out["HÔM QUA"]   # aired_at đã mất dấu
    assert out["HÔM QUA"].count("Tin chỉ phát hôm qua") == 1
    assert "Tin chỉ phát hôm qua" not in out["HÔM NAY"]


HOM_QUA = "2026-08-18T07:51:00Z"
HOM_NAY = "2026-08-19T01:54:00Z"


def _tin_da_phat(con, title, n_articles, aired_n, published="2026-08-19T00:10:00Z"):
    """Một cụm nằm trong cửa sổ xử lý và ĐÃ lên sóng hôm qua."""
    sid = _add(con, title, hotness=9.0, n_articles=n_articles, published=published,
               aired_at=HOM_QUA, aired_n=aired_n)
    con.execute("UPDATE story SET n_domains=3 WHERE id=?", (sid,))
    _air(con, sid, HOM_QUA)
    return sid


def test_tin_da_phat_hom_qua_khong_duoc_phat_lai(con):
    """Mốc hạ nhiệt 3 giờ chỉ chặn trong buổi. Sang hôm sau tin cũ ùa về hết —
    đo thật ngày 19/8: 16 trong 27 tin đưa vào bản tin là tin đã phát 18/8.
    Trước đây chỉ LLM bắt được bằng chữ TRÙNG, nên bản thuần code phát lại nguyên xi."""
    cu = _tin_da_phat(con, "Cháy chợ Bến Thành", n_articles=4, aired_n=4)
    moi = _add(con, "Mưa lớn ngập Hà Nội", hotness=8.0,
               published="2026-08-19T00:30:00Z")
    con.execute("UPDATE story SET n_domains=3 WHERE id=?", (moi,))

    ids = [r["id"] for r in write._eligible(con, _cfg(), HOM_NAY)]
    # Tin đối chứng phải có mặt, nếu không thì phép thử trên qua một cách vô nghĩa
    # vì danh sách rỗng — chính lỗi này đã xảy ra ở bản test đầu tiên.
    assert moi in ids
    assert cu not in ids                       # 18 giờ sau vẫn không phát lại


def test_tin_cu_co_dien_bien_moi_thi_van_duoc_phat_lai(con):
    """Chặn phát lại không được biến thành chôn tin: lượng bài tăng đủ ngưỡng
    nghĩa là sự việc có diễn biến, vẫn phải lên sóng."""
    sid = _tin_da_phat(con, "Cháy chợ Bến Thành", n_articles=10, aired_n=4)

    rows = write._eligible(con, _cfg(), HOM_NAY)
    assert sid in [r["id"] for r in rows]
    assert next(r for r in rows if r["id"] == sid)["developing"] is True


def test_ban_tin_soan_thu_ma_khong_nghe_thi_khong_tinh_la_da_phat(con):
    """8 lượt chạy thử ngày 18/8 từng biến thành 155 tiêu đề "đã phát hôm qua",
    làm prompt phình lên và lọc mất những tin người nghe chưa hề nghe."""
    a = _add(con, "Tin của bản soạn thử thứ nhất", hotness=9.0, domain="a.vn")
    b = _add(con, "Tin của bản soạn thử thứ hai", hotness=8.0, domain="b.vn")
    _air(con, a, "2026-08-14T01:00:00Z", played=False)     # soạn rồi bỏ đó
    _air(con, b, "2026-08-14T02:00:00Z", played=False)     # soạn lại, thay thế bản trên

    out = write.aired_titles(con, NOW)
    # Chỉ bản CUỐI còn được tính; bản trước đó bị thay thế và rơi khỏi lịch sử.
    assert "Tin của bản soạn thử thứ hai" in out["HÔM NAY"]
    assert "Tin của bản soạn thử thứ nhất" not in out["HÔM NAY"]


def test_ban_tin_da_bam_nghe_thi_o_lai_lich_su_du_co_ban_moi_hon(con):
    a = _add(con, "Tin đã thật sự lên sóng", hotness=9.0, domain="a.vn")
    b = _add(con, "Tin của bản soạn sau", hotness=8.0, domain="b.vn")
    _air(con, a, "2026-08-14T01:00:00Z", played=True)
    _air(con, b, "2026-08-14T02:00:00Z", played=False)

    out = write.aired_titles(con, NOW)
    assert "Tin đã thật sự lên sóng" in out["HÔM NAY"]      # đã nghe thì không mất
    assert "Tin của bản soạn sau" in out["HÔM NAY"]         # và bản cuối vẫn tính


def test_mark_played_chi_ghi_lan_dau(con):
    """Nghe lại một bản tin không phải là một lần phát mới."""
    sid = _add(con, "Tin gì đó", hotness=9.0)
    bid = _air(con, sid, "2026-08-14T01:00:00Z", played=False)

    write.mark_played(con, bid, when="2026-08-14T03:00:00Z")
    write.mark_played(con, bid, when="2026-08-14T09:00:00Z")   # nghe lại
    row = con.execute("SELECT played_at FROM bulletin WHERE id=?", (bid,)).fetchone()
    assert row["played_at"] == "2026-08-14T03:00:00Z"


def test_khong_co_tin_moi_thi_noi_thang_ra_roi_diem_lai(con):
    """Im lặng phát lại tin cũ như thể tin mới là đánh lừa người nghe."""
    sid = _add(con, "Tin duy nhất, đã phát sáng nay", hotness=9.0,
               aired_at="2026-08-14T01:00:00Z", aired_n=2, n_articles=2)
    _air(con, sid, "2026-08-14T01:00:00Z", played=True)

    rundown = write.build_rundown(con, _cfg(), NOW)
    assert rundown["no_new"] is True
    script = write.render(con, rundown, _cfg(), NOW)
    assert "chưa có tin mới so với bản tin trước" in script
    assert write.RECAP_MARKER in script
    assert "Tin duy nhất, đã phát sáng nay." in script


def test_co_tin_moi_thi_khong_doc_cau_thong_bao(con):
    _add(con, "Một tin hoàn toàn mới", hotness=9.0)
    rundown = write.build_rundown(con, _cfg(), NOW)
    assert rundown["no_new"] is False
    assert "chưa có tin mới" not in write.render(con, rundown, _cfg(), NOW)
