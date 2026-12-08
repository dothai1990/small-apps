import pytest

from newsradio import llm, oneshot

S1 = {"id": 1435, "title": "Cứu bé trai 6 tuổi bị cọc sắt đâm xuyên vùng bụng",
      "facts": ["Bé ngã từ độ cao khoảng 10 m, được cứu sống sau ca phẫu thuật 4 giờ."]}
S2 = {"id": 1448, "title": "Giá vàng miếng SJC tăng 800 nghìn đồng",
      "facts": ["Vàng miếng lên 144,8 triệu đồng mỗi lượng trong phiên sáng nay."]}


def test_prompt_has_three_sections_and_numbered_stories():
    p, mapping = oneshot.build_prompt([S1, S2], ["Tin hôm qua A"], ["Tin hôm nay B"])
    assert "Đã phát hôm qua:" in p and "- Tin hôm qua A" in p
    assert "Đã phát hôm nay:" in p and "- Tin hôm nay B" in p
    assert "Tin mới:" in p
    assert "1| Cứu bé trai 6 tuổi" in p and "2| Giá vàng miếng SJC" in p
    assert mapping == {1: 1435, 2: 1448}


def test_empty_day_is_marked_not_omitted():
    p, _ = oneshot.build_prompt([S1], [], ["Tin hôm nay"])
    assert "Đã phát hôm qua:\n(không có)" in p


def test_facts_are_passed_verbatim():
    p, _ = oneshot.build_prompt([S1], [], [])
    assert "Bé ngã từ độ cao khoảng 10 m, được cứu sống sau ca phẫu thuật 4 giờ." in p


def test_missing_line_means_the_story_was_filtered_out(monkeypatch):
    """Tin bị loại thể hiện bằng dòng VẮNG MẶT, không phải bằng đánh số lại."""
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (
        "2| Giá vàng miếng ét giây xê tăng tám trăm nghìn đồng mỗi lượng sáng nay.",
        {"tokens": 3000}))

    out = oneshot.run([S1, S2], [], ["Cứu bé trai bị cọc sắt đâm xuyên bụng"])
    assert list(out["texts"]) == [1448]          # tin 2 giữ lại
    assert out["dropped"] == [1435]              # tin 1 bị loại vì đã phát
    assert out["stats"]["kept"] == 1 and out["stats"]["dropped"] == 1


def test_invented_line_number_is_rejected(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (
        "99| Một tin không hề được gửi đi trong danh sách đầu vào.", {}))
    out = oneshot.run([S1], [], [])
    assert out["texts"] == {}
    assert "không có trong danh sách" in out["stats"]["rejected"][0]["why"]


def test_residual_symbols_are_counted(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)
    monkeypatch.setattr(llm, "complete_ex", lambda p, c=None: (
        "1| Bé trai 6 tuổi được cứu sống sau ca phẫu thuật kéo dài 4 giờ liền.", {}))
    out = oneshot.run([S1], [], [])
    assert out["stats"]["residual"] == 1         # còn chữ số -> chưa TTS-ready


def test_disabled_llm_returns_nothing():
    out = oneshot.run([S1], [], [], cfg={"enabled": False, "provider": "off"})
    assert out["texts"] == {} and out["stats"]["asked"] == 0


def test_quota_propagates(monkeypatch):
    monkeypatch.setattr(llm, "is_enabled", lambda cfg=None: True)

    def het(p, c=None):
        raise llm.LLMQuotaExhausted("You've hit your usage limit")
    monkeypatch.setattr(llm, "complete_ex", het)
    with pytest.raises(llm.LLMQuotaExhausted):
        oneshot.run([S1], [], [])
