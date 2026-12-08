import pytest

from newsradio import llm, translit


def test_detects_foreign_words_and_skips_vietnamese():
    """Chỉ xét PHẦN LỜI — nhãn '[VOICE: nu]' có chữ VOICE viết hoa, đưa cả dòng
    vào thì dòng nào cũng bị coi là có chữ nước ngoài."""
    yes = [
        "Arsenal thắng Man City 3-0 giành Siêu cúp Anh.",
        "Giá vàng SJC tăng 800 nghìn đồng mỗi lượng.",
        "Batdongsan.com.vn đánh dấu 20 năm hoạt động.",
        "Kai Havertz và Martin Odegaard ghi thêm hai bàn.",
    ]
    no = [
        "Trước hết là những tin chính.",
        "Cơ quan chức năng đang điều tra nguyên nhân vụ việc.",
        "Người dân được khuyến cáo không truy đuổi đàn cá.",
    ]
    yes += [
        "Sáng 17/8, Tổng Bí thư Tô Lâm truyền đạt chuyên đề.",   # có ngày
        "Bé trai 6 tuổi ở Nghệ An được cứu sống.",                # có số
        "Arsenal thắng 3-0, giành cúp lần thứ 18.",               # tỷ số
        "Nhà xưởng rộng hơn 600m² bị cháy.",                      # đơn vị
        "Lợi nhuận tăng 25% so với cùng kỳ.",                     # phần trăm
    ]
    for t in yes:
        assert translit.needs_translit(t) is True, t
    for t in no:
        assert translit.needs_translit(t) is False, t


def test_parse_numbered_reply():
    assert translit.parse("1| Ác xơ nal thắng Men Xi ti.\n2| Giá vàng Ét Giây Xi tăng.") \
        == {1: "Ác xơ nal thắng Men Xi ti.", 2: "Giá vàng Ét Giây Xi tăng."}
    assert translit.parse("rác không đúng định dạng") == {}


def test_numbers_may_be_spelled_out_but_never_invented():
    assert translit._same_numbers("tăng 800 nghìn", "tăng tám trăm nghìn") is True
    assert translit._same_numbers("tăng 800 nghìn", "tăng 900 nghìn") is False
    assert translit._same_numbers("3.159 tỷ", "3159 tỷ") is True


def test_apply_replaces_only_the_spoken_part(monkeypatch):
    script = ("[MUSIC: sting-open]\n"
              "[VOICE: nam] Arsenal thắng Man City 3-0.  <!-- story:7 src:https://a.vn/x -->\n"
              "[PAUSE: 900]\n"
              "[VOICE: nu] Bé trai ở Nghệ An được cứu sống.\n")
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex",
                        lambda p, c=None: ("1| Ác xơ nal thắng Men Xi ti 3-0.", {"tokens": 400}))

    out, stats = translit.apply(script)
    assert "[VOICE: nam] Ác xơ nal thắng Men Xi ti 3-0.  <!-- story:7 src:https://a.vn/x -->" in out
    assert "[MUSIC: sting-open]" in out and "[PAUSE: 900]" in out
    assert "Bé trai ở Nghệ An được cứu sống." in out      # dòng thuần Việt không gửi đi
    assert stats["candidates"] == 1 and stats["changed"] == 1
    assert stats["rejected"] == 0 and stats["tokens"] == 400


def test_apply_rejects_a_line_that_invents_a_number(monkeypatch):
    script = "[VOICE: nam] Arsenal thắng Man City 3-0.\n"
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex",
                        lambda p, c=None: ("1| Ác xơ nal thắng Men Xi ti 5-0.", {}))
    out, stats = translit.apply(script)
    assert "3-0" in out and "5-0" not in out
    assert stats["rejected"] == 1 and stats["changed"] == 0


def test_apply_keeps_the_script_when_llm_fails(monkeypatch):
    script = "[VOICE: nam] Arsenal thắng Man City 3-0.\n"
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def hong(p, c=None):
        raise llm.LLMUnavailable("mạng hỏng")
    monkeypatch.setattr(llm, "complete_ex", hong)
    out, stats = translit.apply(script)
    assert out == script and "mạng hỏng" in stats["error"]


def test_apply_does_nothing_when_llm_is_off():
    script = "[VOICE: nam] Arsenal thắng Man City 3-0.\n"
    out, stats = translit.apply(script, cfg={"enabled": False, "provider": "off"})
    assert out == script and stats["changed"] == 0 and stats["candidates"] == 1


def test_quota_exhaustion_propagates(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def het(p, c=None):
        raise llm.LLMQuotaExhausted("You've hit your usage limit")
    monkeypatch.setattr(llm, "complete_ex", het)
    with pytest.raises(llm.LLMQuotaExhausted):
        translit.apply("[VOICE: nam] Arsenal thắng Man City.\n")


def test_residual_symbols_are_counted(monkeypatch):
    """Prompt đòi không còn ký hiệu phải suy đoán — đếm lại để biết mức tuân thủ."""
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex",
                        lambda p, c=None: ("1| Lợi nhuận tăng 25% so cùng kỳ.", {}))
    out, stats = translit.apply("[VOICE: nu] Lợi nhuận tăng 25 phần trăm.\n")
    assert stats["residual"] == 1


def test_fully_spelled_output_has_no_residual(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (
        "1| Lợi nhuận tăng hai mươi lăm phần trăm so với cùng kỳ.", {}))
    out, stats = translit.apply("[VOICE: nu] Lợi nhuận tăng 25% so với cùng kỳ.\n")
    assert stats["residual"] == 0 and stats["changed"] == 1
    assert "25%" not in out


def test_dong_phinh_qua_thi_loai(monkeypatch):
    """Cho phép làm mượt, không cho phép viết thêm. Bộ chống bịa §7.4 đã chạy xong
    ở lượt trước nên nội dung sửa ở đây không còn được kiểm chứng lại."""
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    dai = "Theo các nguồn tin thân cận, " * 12 + "cơ quan chức năng đang xác minh."
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: ("1| " + dai, {}))
    out, stats = translit.apply("[VOICE: nam] Cháy nhà ở Hà Nội lúc 7h20.\n")
    assert "7h20" in out                      # giữ bản gốc
    assert stats["phinh"] == 1 and stats["changed"] == 0


def test_lam_muot_vua_phai_thi_nhan(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (
        "1| Rạng sáng nay, một căn nhà ở Hà Nội bốc cháy lúc bảy giờ hai mươi phút.",
        {"tokens": 100}))
    out, stats = translit.apply("[VOICE: nam] Cháy nhà ở Hà Nội lúc 7h20.\n")
    assert "bảy giờ hai mươi phút" in out
    assert stats["changed"] == 1 and stats["phinh"] == 0


def test_prompt_co_huong_dan_lam_muot_va_van_giu_so_dong():
    p = translit.build_prompt([(1, "Cháy nhà ở Hà Nội.")])
    assert "LÀM MƯỢT CÂU" in p
    assert "không thêm sự việc, con số, tên riêng" in p
    assert "Không gộp, không tách, không đảo thứ tự dòng." in p   # ràng buộc vẫn còn
