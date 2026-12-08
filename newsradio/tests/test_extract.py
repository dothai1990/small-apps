from newsradio import extract
from newsradio.textnorm import load_stopwords

PAGE = """<html><body>
<script>var x = "<p>không phải nội dung</p>";</script>
<p>Sáng 17-8, thông tin từ lãnh đạo UBND xã Nghĩa Đồng, Nghệ An cho biết lực lượng
công an đang khám nghiệm hiện trường, điều tra nguyên nhân vụ việc.</p>
<p>Nạn nhân tử vong là ông N.M.Ph., 57 tuổi, ngụ xã Tân Phú, Nghệ An, là tài xế
chạy xe dịch vụ chở khách vào thời điểm gặp nạn.</p>
<p>ngắn quá</p>
<p>Cột mốc bên đường bị húc đổ trước khi xe lao xuống ruộng - Ảnh: TÂN KỲ</p>
<p>Từ ngày 1-1-2023, Tuổi Trẻ Sao là phiên bản đặc biệt dành riêng cho các thành
viên với nhiều chuyên mục và trải nghiệm thú vị dành cho bạn đọc gần xa.</p>
<p>Giấy phép hoạt động báo điện tử tiếng Việt số 561/GP-BTTTT, cấp ngày 25-11-2022
bởi cơ quan có thẩm quyền theo quy định pháp luật hiện hành.</p>
</body></html>"""

CFG = {"min_paragraph_chars": 60, "min_paragraphs": 2, "max_sentences": 10,
       "boilerplate": ["tuổi trẻ sao", "giấy phép hoạt động"]}


def test_paragraphs_keeps_body_and_drops_the_rubbish():
    out = extract.paragraphs(PAGE.encode("utf-8"), CFG)
    assert len(out) == 2
    assert "UBND xã Nghĩa Đồng" in out[0]
    assert "N.M.Ph." in out[1]
    joined = " ".join(out)
    assert "không phải nội dung" not in joined      # trong <script>
    assert "ngắn quá" not in joined                  # dưới ngưỡng ký tự
    assert "Ảnh: TÂN KỲ" not in joined               # chú thích ảnh
    assert "Tuổi Trẻ Sao" not in joined              # quảng cáo chân trang
    assert "Giấy phép hoạt động" not in joined


def test_caption_detector():
    m = []
    assert extract.is_boilerplate("Hiện trường vụ việc - Ảnh: TÂN KỲ", m) is True
    assert extract.is_boilerplate("Công an đang khám nghiệm hiện trường", m) is False


def test_top_sentences_drops_the_off_topic_advert():
    sw = load_stopwords()
    sents = [
        "Chúng tôi xin thông báo để bạn đọc đặt mua các ấn phẩm của báo theo địa chỉ sau.",
        "Công an tỉnh Nghệ An đang khám nghiệm hiện trường vụ tai nạn xe dịch vụ.",
        "Tài xế 57 tuổi ở Nghệ An bất tỉnh khiến xe lao xuống ruộng bên đường.",
        "Nạn nhân được đưa tới trạm y tế xã Nghĩa Đồng nhưng đã tử vong.",
    ]
    out = extract.top_sentences(sents, 3, sw)
    assert len(out) == 3
    assert not any("đặt mua các ấn phẩm" in s for s in out)


def test_top_sentences_preserves_original_order():
    sw = load_stopwords()
    sents = [f"Câu số {i} nói về vụ tai nạn xe dịch vụ ở Nghệ An sáng nay." for i in range(6)]
    out = extract.top_sentences(sents, 3, sw)
    assert out == sorted(out, key=sents.index)


def test_article_sentences_returns_empty_when_fetch_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "project_root", lambda: tmp_path)

    def boom(*a, **k):
        raise OSError("mạng hỏng")
    assert extract.article_sentences("https://a.vn/x", CFG, getter=boom) == []


def test_article_sentences_caches_only_the_trimmed_version(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "project_root", lambda: tmp_path)

    class Resp:
        body = PAGE.encode("utf-8")

    calls = {"n": 0}

    def getter(*a, **k):
        calls["n"] += 1
        return Resp()

    cfg = dict(CFG, max_sentences=2, timeout_sec=5)
    first = extract.article_sentences("https://a.vn/x", cfg, getter=getter)
    assert first and calls["n"] == 1

    second = extract.article_sentences("https://a.vn/x", cfg, getter=getter)
    assert second == first and calls["n"] == 1        # lần hai lấy từ cache

    cached = list(tmp_path.rglob("*.txt"))[0].read_text(encoding="utf-8")
    assert "Tuổi Trẻ Sao" not in cached               # toàn văn không được lưu
    assert len(cached.splitlines()) <= 2


def test_too_few_paragraphs_is_treated_as_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "project_root", lambda: tmp_path)

    class Resp:
        body = b"<html><body><p>chi co mot doan rat ngan va khong du dai gi ca</p></body></html>"
    assert extract.article_sentences("https://a.vn/y", CFG, getter=lambda *a, **k: Resp()) == []


def test_relevance_guard_rejects_a_page_that_is_not_the_article(tmp_path, monkeypatch):
    """URL 404 / trang danh mục vẫn đầy <p> — bộ bóc từng nhận cả sidebar làm dữ kiện.

    Đo thực tế: bài thật 0,336; trang 404 chỉ 0,053.
    """
    monkeypatch.setattr(extract, "project_root", lambda: tmp_path)
    sidebar = ("<html><body>"
               "<p>TP.HCM ghi nhận 782 tuyến đường trùng tên sau khi sáp nhập địa giới.</p>"
               "<p>Công an TP Cần Thơ triệt phá đường dây làm và mua bán tiền giả lớn.</p>"
               "<p>Sáng nay học sinh nhiều trường tại TP.HCM đến trường chuẩn bị năm học.</p>"
               "</body></html>").encode("utf-8")

    class Resp:
        body = sidebar

    cfg = dict(CFG, min_title_relevance=0.15, timeout_sec=5)
    out = extract.article_sentences("https://a.vn/x", cfg, getter=lambda *a, **k: Resp(),
                                    title="Tài xế nghi đột quỵ tử vong ở Nghệ An")
    assert out == []


def test_relevance_guard_keeps_the_matching_article(tmp_path, monkeypatch):
    monkeypatch.setattr(extract, "project_root", lambda: tmp_path)
    page = ("<html><body>"
            "<p>Công an tỉnh Nghệ An đang điều tra vụ tài xế nghi đột quỵ tử vong sáng nay.</p>"
            "<p>Nam tài xế 57 tuổi bất tỉnh khiến xe lao xuống ruộng bên đường liên xã.</p>"
            "</body></html>").encode("utf-8")

    class Resp:
        body = page

    cfg = dict(CFG, min_title_relevance=0.15, timeout_sec=5)
    out = extract.article_sentences("https://a.vn/y", cfg, getter=lambda *a, **k: Resp(),
                                    title="Tài xế nghi đột quỵ tử vong ở Nghệ An")
    assert len(out) == 2


def test_initials_are_not_split_in_the_body():
    paras = ["Vị này xác nhận, ngày 16-8, chị B.T.H.N. bị chồng cũ sát hại tại chung cư."]
    out = extract.sentences(paras)
    assert len(out) == 1 and "B.T.H.N. bị chồng cũ" in out[0]


def test_bracket_fragment_is_rejoined_too():
    """'chị B.T.H.N. | (đang là cán bộ...)' — mảnh sau mở bằng dấu ngoặc."""
    out = extract.sentences(["Vị này xác nhận, ngày 16-8, chị B.T.H.N. "
                             "(đang là cán bộ Văn phòng Tỉnh ủy Phú Thọ) bị chồng cũ "
                             "sát hại tại chung cư sinh viên Minh Phương."])
    assert len(out) == 1
    assert "B.T.H.N. (đang là cán bộ" in out[0]


def test_location_stamp_is_removed():
    """VnExpress dán địa danh dính liền câu: 'Hà Nội Bé trai ngã từ độ cao...'"""
    page = ('<html><body><p class="description">'
            '<span class="location-stamp">Hà Nội</span>'
            'Bé trai ngã từ độ cao khoảng 10 m, bị cọc hàng rào đâm xuyên bụng.</p>'
            '<p class="Normal">Bệnh nhi vào viện trong tình trạng sốc mất máu nặng '
            'và huyết áp không đo được.</p></body></html>').encode("utf-8")
    out = extract.paragraphs(page, CFG)
    assert out[0].startswith("Bé trai ngã")
    assert "Hà Nội Bé trai" not in " ".join(out)
