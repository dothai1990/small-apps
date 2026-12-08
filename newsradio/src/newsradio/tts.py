"""Hai bộ đọc, một giao diện. Xem DESIGN.md §8.1.

  edge    edge-tts — giọng Azure qua mạng. Nhanh khi thông, nhưng phụ thuộc
          endpoint của Microsoft và đang chập chờn (đo được ~2/3 lệnh gọi treo
          rồi ném NoAudioReceived). Chỉ có ĐÚNG 2 giọng tiếng Việt.
  vieneu  VieNeu-TTS — chạy local, offline, 14 giọng có phân miền Bắc/Trung/Nam
          và phong cách (tin tức / tự nhiên / kể chuyện). Chậm hơn nhưng không
          bao giờ hỏng vì mạng.

Không dùng Web Speech API của trình duyệt: máy này chỉ có giọng Online và trả
synthesis-failed.
"""
import asyncio
import hashlib
import json
import os
import threading
import time

from .paths import config_dir, project_root
from . import settings as _settings
from .settings import load as load_settings

_vieneu = None
_vieneu_lock = threading.Lock()


def config() -> dict:
    return load_settings().get("tts", {})


# ------------------------------------------------------------------ danh mục giọng

def edge_voices() -> list:
    """Chỉ 2 giọng tiếng Việt; không liệt kê giọng đa ngữ vì đọc tiếng Việt rất nặng giọng."""
    return [
        {"id": "vi-VN-HoaiMyNeural", "name": "HoaiMy", "gender": "female",
         "note": "Azure · nữ · giọng chuẩn"},
        {"id": "vi-VN-NamMinhNeural", "name": "NamMinh", "gender": "male",
         "note": "Azure · nam · giọng chuẩn"},
    ]


def vieneu_voices() -> list:
    try:
        import vieneu
    except ImportError:
        return []
    path = os.path.join(os.path.dirname(vieneu.__file__), "assets",
                        "voices_v3_turbo.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        presets = json.load(fh).get("presets", {})
    style = {"tin_tuc": "tin tức", "tu_nhien": "tự nhiên", "doc_truyen": "kể chuyện"}
    out = []
    for name, v in presets.items():
        out.append({"id": name, "name": name, "gender": v.get("gender", ""),
                    "note": f"{v.get('region','')} · {style.get(v.get('style'), v.get('style',''))}",
                    "style": v.get("style", "")})
    # Giọng phong cách tin tức lên đầu — bản tin thời sự thì đó là thứ hợp nhất.
    out.sort(key=lambda v: (v["style"] != "tin_tuc", v["name"]))
    return out


def catalogue() -> dict:
    return {"edge": edge_voices(), "vieneu": vieneu_voices()}


def selection() -> dict:
    cfg = config()
    return {"engine": cfg.get("engine", "edge"),
            "voices": cfg.get("voices", {})}


def save_selection(engine: str, nu: str, nam: str) -> dict:
    """Ghi lựa chọn vào config.json để lần sau mở UI vẫn giữ."""
    cat = catalogue()
    if engine not in cat or not cat[engine]:
        raise ValueError(f"không có bộ đọc '{engine}'")
    valid = {v["id"] for v in cat[engine]}
    for who, vid in (("nữ", nu), ("nam", nam)):
        if vid not in valid:
            raise ValueError(f"giọng {who} '{vid}' không thuộc bộ đọc '{engine}'")

    path = config_dir() / "config.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data.setdefault("tts", {})
    data["tts"]["engine"] = engine
    data["tts"].setdefault("voices", {})
    data["tts"]["voices"][engine] = {"nu": nu, "nam": nam}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    _settings.invalidate()
    return {"engine": engine, "nu": nu, "nam": nam}


def resolve_voice(voice_key: str, cfg: dict | None = None) -> tuple:
    """(engine, voice_id) cho 'nu' hoặc 'nam'."""
    cfg = cfg if cfg is not None else config()
    engine = cfg.get("engine", "edge")
    chosen = (cfg.get("voices", {}) or {}).get(engine, {})
    vid = chosen.get(voice_key if voice_key in ("nu", "nam") else "nu")
    if not vid:
        cat = catalogue().get(engine, [])
        want = "male" if voice_key == "nam" else "female"
        pick = next((v for v in cat if v["gender"] == want), None) or (cat[0] if cat else None)
        vid = pick["id"] if pick else ""
    return engine, vid


# ------------------------------------------------------------------ sinh tiếng

def _cache_path(engine: str, voice: str, rate: str, text: str, ext: str):
    key = hashlib.sha1(f"{engine}|{voice}|{rate}|{text}".encode("utf-8")).hexdigest()
    return project_root() / "audio" / "cache" / "tts" / key[:2] / f"{key}.{ext}"


def _edge_bytes(text: str, voice: str, rate: str, cfg: dict) -> bytes:
    import edge_tts

    async def go():
        chunks = []
        async for ev in edge_tts.Communicate(text, voice, rate=rate).stream():
            if ev["type"] == "audio":
                chunks.append(ev["data"])
        return b"".join(chunks)

    # Hạn chờ ngắn cho mỗi lần thử: endpoint hỏng thì treo 35 giây rồi mới báo,
    # thà bỏ sớm để thử lại còn hơn đứng im.
    limit = cfg.get("attempt_timeout_sec", 8)
    last = None
    for attempt in range(cfg.get("retries", 4)):
        try:
            data = asyncio.run(asyncio.wait_for(go(), timeout=limit))
            if data:
                return data
        except Exception as exc:                    # noqa: BLE001
            last = exc
        time.sleep(0.3 * (attempt + 1))
    raise RuntimeError(f"edge-tts hỏng sau nhiều lần thử: {last}")


def _vieneu_write(text: str, voice: str, out_path) -> None:
    global _vieneu
    from vieneu import Vieneu
    with _vieneu_lock:                              # nạp model một lần, rất chậm
        if _vieneu is None:
            _vieneu = Vieneu()
        audio = _vieneu.infer(text, voice=voice)
        _vieneu.save(audio, str(out_path))


def synthesize(text: str, voice_key: str = "nu", cfg: dict | None = None) -> tuple:
    """Trả (bytes, mime). Có cache trên đĩa theo DESIGN §8.1."""
    cfg = cfg if cfg is not None else config()
    engine, voice = resolve_voice(voice_key, cfg)
    rate = cfg.get("rate", "+5%")
    ext, mime = ("wav", "audio/wav") if engine == "vieneu" else ("mp3", "audio/mpeg")
    path = _cache_path(engine, voice, rate, text, ext)
    if path.exists():
        return path.read_bytes(), mime

    path.parent.mkdir(parents=True, exist_ok=True)
    if engine == "vieneu":
        _vieneu_write(text, voice, path)
        data = path.read_bytes()
    else:
        data = _edge_bytes(text, voice, rate, cfg)
        path.write_bytes(data)
    if not data:
        raise RuntimeError(f"{engine}: trả về rỗng")
    return data, mime
