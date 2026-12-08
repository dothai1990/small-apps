"""Cửa vào công khai. Không test nào ở đây chạm mạng — chỉ kiểm tra hợp đồng
của API và chỗ đặt dữ liệu, vì đó là hai thứ dễ vỡ khi nhúng sang dự án khác."""
import os

import pytest

from newsradio import api, paths


def test_normalize_for_tts_dung_duoc_doc_lap():
    """Dùng lại được cho mọi dự án TTS, không cần dựng cả pipeline."""
    assert api.normalize_for_tts("Tăng 25% lên 3.350 tỷ") == \
        "Tăng hai mươi lăm phần trăm lên ba nghìn ba trăm năm mươi tỷ"


def test_home_quyet_dinh_cho_dat_du_lieu(tmp_path, monkeypatch):
    """Cài bằng pip mà không đặt home thì DB rơi vào site-packages. Phải chặn."""
    monkeypatch.delenv("NEWSRADIO_HOME", raising=False)
    with api.Radio(home=tmp_path / "nha") as radio:
        assert (tmp_path / "nha") in paths.db_path().parents
        assert paths.db_path().exists()
        assert radio.use_llm is False        # thuần code là mặc định


def test_compose_tra_ve_ca_van_ban_lan_duong_dan(tmp_path, monkeypatch):
    monkeypatch.delenv("NEWSRADIO_HOME", raising=False)
    with api.Radio(home=tmp_path / "nha") as radio:
        out = radio.compose()
    assert out["text"].startswith("[MUSIC:")
    assert os.path.exists(out["script"])
    assert out["llm_ratio"] == 0.0


def test_latest_tra_none_khi_chua_co_ban_nao(tmp_path, monkeypatch):
    monkeypatch.delenv("NEWSRADIO_HOME", raising=False)
    with api.Radio(home=tmp_path / "nha") as radio:
        assert radio.latest() is None
        radio.compose()
        assert radio.latest()["text"].startswith("[MUSIC:")


def test_cau_hinh_di_kem_goi_tat_llm(monkeypatch):
    """Bản phát hành là bản thuần code: không ai nhúng vào rồi bất ngờ bị gọi LLM."""
    import json
    cfg = json.loads((paths.packaged_defaults() / "config.json").read_text("utf-8"))
    assert cfg["llm"]["enabled"] is False and cfg["llm"]["provider"] == "off"


def test_config_lui_ve_ban_di_kem_khi_khong_co_thu_muc_ngoai(tmp_path, monkeypatch):
    """Sau `pip install`, project_root()/config không tồn tại."""
    monkeypatch.setenv("NEWSRADIO_HOME", str(tmp_path / "trong"))
    assert paths.config_dir() == paths.packaged_defaults()


def test_nguon_tin_sai_thi_bao_ngay_chu_khong_quet_am_tham(tmp_path, monkeypatch):
    monkeypatch.delenv("NEWSRADIO_HOME", raising=False)
    with api.Radio(home=tmp_path / "nha") as radio:
        monkeypatch.setattr(api.sources, "validate", lambda e: ["thiếu url"])
        with pytest.raises(ValueError, match="thiếu url"):
            radio.fetch()
