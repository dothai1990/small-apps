import json

import pytest

from newsradio import tts

CFG = {"engine": "edge", "rate": "+5%",
       "voices": {"edge": {"nu": "vi-VN-HoaiMyNeural", "nam": "vi-VN-NamMinhNeural"},
                  "vieneu": {"nu": "Mai Anh", "nam": "Minh Đức"}}}


def test_edge_catalogue_has_exactly_two_vietnamese_voices():
    v = tts.edge_voices()
    assert len(v) == 2
    assert {x["gender"] for x in v} == {"female", "male"}


def test_vieneu_catalogue_puts_news_style_voices_first():
    v = tts.vieneu_voices()
    if not v:
        pytest.skip("VieNeu chưa cài")
    assert len(v) >= 10
    assert v[0]["style"] == "tin_tuc"            # bản tin thời sự -> giọng tin tức lên đầu
    assert {"female", "male"} <= {x["gender"] for x in v}


def test_resolve_voice_uses_the_selection_for_the_active_engine():
    assert tts.resolve_voice("nu", CFG) == ("edge", "vi-VN-HoaiMyNeural")
    assert tts.resolve_voice("nam", CFG) == ("edge", "vi-VN-NamMinhNeural")
    vn = dict(CFG, engine="vieneu")
    assert tts.resolve_voice("nam", vn) == ("vieneu", "Minh Đức")


def test_resolve_voice_falls_back_by_gender_when_unset():
    engine, vid = tts.resolve_voice("nam", {"engine": "edge", "voices": {}})
    assert (engine, vid) == ("edge", "vi-VN-NamMinhNeural")


def test_save_selection_rejects_a_voice_from_another_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "config_dir", lambda: tmp_path)
    (tmp_path / "config.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="không thuộc bộ đọc"):
        tts.save_selection("edge", "Mai Anh", "vi-VN-NamMinhNeural")
    with pytest.raises(ValueError, match="không có bộ đọc"):
        tts.save_selection("khong-co", "a", "b")


def test_save_selection_persists_to_config(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "config_dir", lambda: tmp_path)
    (tmp_path / "config.json").write_text('{"tts": {"rate": "+5%"}}', encoding="utf-8")
    tts.save_selection("edge", "vi-VN-HoaiMyNeural", "vi-VN-NamMinhNeural")
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["tts"]["engine"] == "edge"
    assert saved["tts"]["voices"]["edge"]["nam"] == "vi-VN-NamMinhNeural"
    assert saved["tts"]["rate"] == "+5%"          # không xoá thiết lập cũ


def test_cache_hit_skips_the_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "project_root", lambda: tmp_path)
    p = tts._cache_path("edge", "vi-VN-HoaiMyNeural", "+5%", "xin chào", "mp3")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"da-co-san")

    def boom(*a, **k):
        raise AssertionError("không được gọi engine khi đã có cache")
    monkeypatch.setattr(tts, "_edge_bytes", boom)

    data, mime = tts.synthesize("xin chào", "nu", CFG)
    assert data == b"da-co-san" and mime == "audio/mpeg"


def test_vieneu_output_is_wav(tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "project_root", lambda: tmp_path)
    cfg = dict(CFG, engine="vieneu")
    written = {}

    def fake_write(text, voice, out):
        written["voice"] = voice
        out.write_bytes(b"RIFF....WAVE")
    monkeypatch.setattr(tts, "_vieneu_write", fake_write)

    data, mime = tts.synthesize("xin chào", "nam", cfg)
    assert mime == "audio/wav" and data.startswith(b"RIFF")
    assert written["voice"] == "Minh Đức"


def test_save_selection_takes_effect_without_restart(tmp_path, monkeypatch):
    """Đổi giọng trên UI phải có hiệu lực ngay — settings nhớ bản cũ thì người
    dùng tưởng đã đổi mà vẫn nghe giọng cũ."""
    from newsradio import settings

    cfgfile = tmp_path / "config.json"
    cfgfile.write_text(json.dumps({"tts": {"engine": "edge", "voices": {
        "edge": {"nu": "vi-VN-HoaiMyNeural", "nam": "vi-VN-NamMinhNeural"},
        "vieneu": {"nu": "Mai Anh", "nam": "Minh Đức"}}}}), encoding="utf-8")
    monkeypatch.setattr(tts, "config_dir", lambda: tmp_path)
    monkeypatch.setattr(settings, "config_dir", lambda: tmp_path)
    settings.invalidate()

    assert tts.config()["engine"] == "edge"
    if not tts.vieneu_voices():
        pytest.skip("VieNeu chưa cài")
    tts.save_selection("vieneu", "Mai Anh", "Minh Đức")
    assert tts.config()["engine"] == "vieneu"          # không cần khởi động lại
    assert tts.resolve_voice("nam") == ("vieneu", "Minh Đức")
    settings.invalidate()
