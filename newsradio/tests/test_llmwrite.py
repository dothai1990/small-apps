import pytest

from newsradio import llm, llmwrite

STORY = {"id": 1847, "title": "Giá vàng miếng SJC giảm 1 triệu đồng mỗi lượng",
         "facts": ["Vàng miếng SJC về 144,8 triệu đồng mỗi lượng trong phiên sáng nay.",
                   "Ngân hàng Nhà nước cho biết sẽ theo sát diễn biến thị trường."]}


def test_prompt_carries_every_story_and_its_facts():
    p = llmwrite.build_prompt([STORY, dict(STORY, id=99, title="Tin khác")])
    assert "### 1847" in p and "### 99" in p
    assert "144,8 triệu đồng" in p
    assert "Không thêm bối cảnh" in p          # ràng buộc chống bịa có trong prompt


def test_parse_response_splits_blocks_and_ignores_preamble():
    out = llmwrite.parse_response(
        "Đây là kết quả:\n### 1847\nCâu một.\nCâu hai.\n\n### 99\nCâu ba.\n")
    assert out == {1847: "Câu một.\nCâu hai.", 99: "Câu ba."}
    assert llmwrite.parse_response("không có khối nào") == {}


def test_verify_rejects_a_number_not_in_the_source():
    ok, why = llmwrite.verify(STORY["title"] + " " + " ".join(STORY["facts"]),
                              "Giá vàng giảm 1 triệu đồng, về mức 150 triệu đồng mỗi lượng.")
    assert ok is False and "150" in why


def test_verify_rejects_a_proper_noun_not_in_the_source():
    ok, why = llmwrite.verify(STORY["title"] + " " + " ".join(STORY["facts"]),
                              "Giá vàng giảm 1 triệu đồng theo công bố của Bảo Tín Minh Châu.")
    assert ok is False and "Bảo" in why


def test_verify_accepts_a_faithful_rewrite():
    src = STORY["title"] + " " + " ".join(STORY["facts"])
    ok, why = llmwrite.verify(src,
        "Vàng miếng SJC giảm 1 triệu đồng mỗi lượng, về 144,8 triệu đồng trong phiên "
        "sáng nay. Ngân hàng Nhà nước cho biết sẽ theo sát diễn biến thị trường.")
    assert ok is True and why == ""


def test_verify_tolerates_thousands_separators():
    ok, _ = llmwrite.verify("Lợi nhuận đạt 3.159 tỷ đồng", "Lợi nhuận đạt 3159 tỷ đồng")
    assert ok is True


def test_rewrite_returns_nothing_when_llm_is_off():
    out = llmwrite.rewrite([STORY], cfg={"enabled": False, "provider": "off"})
    assert out["texts"] == {} and out["stats"]["asked"] == 0


def test_rewrite_keeps_faithful_and_drops_fabricated(monkeypatch):
    reply = ("### 1847\nVàng miếng SJC giảm 1 triệu đồng mỗi lượng, về 144,8 triệu đồng.\n"
             "### 99\nMột tin bịa có nhắc Bảo Tín Minh Châu.\n")
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (reply, {"tokens": 1500}))

    out = llmwrite.rewrite([STORY, dict(STORY, id=99, title="Tin khác", facts=[])])
    assert list(out["texts"]) == [1847]
    assert out["stats"]["kept"] == 1 and out["stats"]["returned"] == 2
    assert out["stats"]["tokens"] == 1500
    assert "Bảo" in out["stats"]["rejected"][0]["why"]


def test_rewrite_swallows_ordinary_failures_but_lets_quota_through(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def hong(p, c=None):
        raise llm.LLMUnavailable("mạng hỏng")
    monkeypatch.setattr(llm, "complete_ex", hong)
    out = llmwrite.rewrite([STORY])
    assert out["texts"] == {} and "mạng hỏng" in out["stats"]["error"]

    def het(p, c=None):
        raise llm.LLMQuotaExhausted("You've hit your usage limit")
    monkeypatch.setattr(llm, "complete_ex", het)
    with pytest.raises(llm.LLMQuotaExhausted):
        llmwrite.rewrite([STORY])


def test_lowercase_vietnamese_is_not_mistaken_for_a_proper_noun():
    """Dải Ạ-Ỹ lẫn chữ thường: 'lịch sử' từng bị đọc thành tên riêng 'ịch'."""
    ok, why = llmwrite.verify("Sự việc có ý nghĩa lịch sử với ngành dịch vụ",
                              "Đây là sự việc có ý nghĩa lịch sử với ngành dịch vụ.")
    assert ok is True, why


def test_sentence_initial_capitals_are_not_proper_nouns():
    src = "Cơ quan chức năng đang xác minh. Nhiều hộ dân bị ảnh hưởng."
    for written in ["Đây là vụ việc đang được xác minh.",
                    "Việc xác minh đang được tiến hành.",
                    "Địa phương cho biết nhiều hộ dân bị ảnh hưởng."]:
        ok, why = llmwrite.verify(src, written)
        assert ok is True, f"{written} -> {why}"


def test_a_real_foreign_name_mid_sentence_is_still_caught():
    ok, why = llmwrite.verify("Cơ quan chức năng đang xác minh vụ việc",
                              "Vụ việc do công ty Ocean Pearl khai thác.")
    assert ok is False and "Ocean" in why


def test_prompt_luot_1_liet_ke_tin_da_phat_va_chi_gui_tieu_de():
    """Lượt 1 KHÔNG được mang thân bài — đó là toàn bộ lý do tách hai lượt."""
    p = llmwrite.build_dedup_prompt(
        [STORY], aired=["Xe buýt va chạm xe máy ở Nguyễn Trãi",
                        "Cứu bé trai bị cọc sắt đâm xuyên bụng"])
    assert "ĐÃ PHÁT HÔM NAY" in p
    assert "- Xe buýt va chạm xe máy ở Nguyễn Trãi" in p
    assert f"- {STORY['id']} | {STORY['title']}" in p
    assert "Chi tiết:" not in p
    for câu in STORY["facts"]:
        assert câu not in p


def test_prompt_luot_2_khong_con_khoi_loc_trung():
    """Lọc trùng xong ở lượt 1; nhắc lại chỉ tốn chỗ và làm loãng chỉ dẫn."""
    p = llmwrite.build_prompt([STORY])
    assert "ĐÃ PHÁT" not in p and "TRÙNG" not in p
    assert "Chi tiết:" in p


def test_prompt_luot_1_liet_ke_ca_hai_ngay():
    p = llmwrite.build_dedup_prompt([STORY], aired={
        "HÔM NAY": ["Xe buýt va chạm xe máy ở Nguyễn Trãi"],
        "HÔM QUA": ["Cứu bé trai bị cọc sắt đâm xuyên bụng"]})
    assert "ĐÃ PHÁT HÔM NAY:" in p and "ĐÃ PHÁT HÔM QUA:" in p
    assert "- Cứu bé trai bị cọc sắt đâm xuyên bụng" in p


def test_prompt_luot_1_bo_qua_ngay_rong():
    p = llmwrite.build_dedup_prompt([STORY], aired={"HÔM NAY": ["Một tin"],
                                                    "HÔM QUA": []})
    assert "ĐÃ PHÁT HÔM NAY:" in p and "ĐÃ PHÁT HÔM QUA:" not in p


def test_parse_dedup_chi_nhan_ma_da_hoi():
    """Câu trả lời lan man kèm số lạ không được loại nhầm tin nào."""
    assert llmwrite.parse_dedup("1847, 99", {1847, 99, 5}) == {1847, 99}
    assert llmwrite.parse_dedup("KHÔNG", {1847}) == set()
    assert llmwrite.parse_dedup("Tin 1847 trùng với tin 30000", {1847}) == {1847}


def test_dedup_tra_ve_ma_tin_trung(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: ("1847", {"tokens": 300}))
    out = llmwrite.dedup([STORY, dict(STORY, id=99, title="Tin khác")],
                         aired=["Giá vàng miếng SJC giảm mạnh"])
    assert out["duplicates"] == {1847}
    assert out["stats"]["duplicates"] == 1 and out["stats"]["tokens"] == 300


def test_dedup_khong_goi_llm_khi_chua_phat_gi(monkeypatch):
    """Chưa có gì lên sóng thì không có gì để so — gọi là đốt quota vô ích."""
    def no(*a, **k):
        raise AssertionError("không được gọi LLM")
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", no)
    out = llmwrite.dedup([STORY], aired={"HÔM NAY": [], "HÔM QUA": []})
    assert out["duplicates"] == set()


def test_dedup_hong_thi_khong_loai_tin_nao(monkeypatch):
    """Không lọc được thì cứ đưa tin lên: thà nghe lại một tin còn hơn mất tin mới."""
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def hong(p, c=None):
        raise llm.LLMUnavailable("mạng hỏng")
    monkeypatch.setattr(llm, "complete_ex", hong)
    out = llmwrite.dedup([STORY], aired=["Một tin đã phát"])
    assert out["duplicates"] == set() and "mạng hỏng" in out["stats"]["error"]


def test_luoi_an_toan_van_bat_chu_trung_o_luot_2(monkeypatch):
    """Lượt 1 đã lọc, nhưng nếu model vẫn trả TRÙNG thì không được để chữ đó
    thành nội dung tin đọc lên."""
    reply = ("### 1847" + chr(10) + "TRÙNG" + chr(10)
              + "### 99" + chr(10) + "Một tin khác về giá vàng.")
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (reply, {"tokens": 900}))
    out = llmwrite.rewrite([STORY, dict(STORY, id=99, title="Giá vàng trong nước")])
    assert out["duplicates"] == {1847} and 1847 not in out["texts"]


def test_a_story_starting_with_trung_quoc_is_not_a_duplicate():
    """Chỉ nhận khi TOÀN BỘ thân là chữ TRÙNG, không phải chỉ mở đầu."""
    assert llmwrite._is_duplicate_marker("TRÙNG") is True
    assert llmwrite._is_duplicate_marker(" trùng. ") is True
    assert llmwrite._is_duplicate_marker("Trung Quốc tăng mua nông sản Việt Nam.") is False
