"""Giao diện web tối giản: bấm nút sinh bản tin, xem kịch bản, nghe thử bằng TTS.

Chỉ dùng thư viện chuẩn, đúng ràng buộc ở DESIGN.md §11. Đây KHÔNG phải bộ phát
sóng của chặng 4 — nó là bàn làm việc để duyệt bản tin trước khi có radio.py.

Pipeline chạy trong luồng nền vì fetch mất 20–60 giây; trình duyệt không phải chờ
treo, mà hỏi trạng thái qua /api/status.
"""
import json
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import cluster, console, llm, score, sections, sources, tts, write
from .clock import utcnow_iso
from .db import connect, get_state, migrate, set_state
from .paths import project_root

_job = {"running": False, "step": "", "error": None, "finished_at": None}
_lock = threading.Lock()


def llm_status(probe: bool = False) -> dict:
    """Trạng thái LLM cho huy hiệu trên UI.

    Cờ hết quota lấy từ bảng `state` chứ không thử lại: Codex Free reset theo
    THÁNG, nên gọi lại chỉ để nhận đúng lỗi cũ và làm chậm UI.
    """
    con = connect()
    migrate(con)
    at = get_state(con, "llm_quota_exhausted_at") or ""
    cfg = llm.config()
    out = {"provider": cfg.get("provider", "off"), "enabled": bool(cfg.get("enabled")),
           "quota_exhausted": bool(at), "quota_at": at,
           "quota_message": get_state(con, "llm_quota_message") or "",
           "tokens_total": int(get_state(con, "llm_tokens_total") or 0),
           "last_stats": get_state(con, "llm_last_stats") or ""}
    if at:
        out["ok"] = False
        out["detail"] = out["quota_message"] or "hết quota"
        return out
    if not probe:
        out["ok"] = bool(cfg.get("enabled")) and cfg.get("provider", "off") != "off"
        out["detail"] = "" if out["ok"] else "đang tắt — bản tin soạn bằng template"
        return out

    h = llm.health(dict(cfg, enabled=True))
    out.update(ok=h["ok"], detail=h.get("detail", ""))
    if h.get("quota_exhausted"):
        set_state(con, "llm_quota_exhausted_at", utcnow_iso())
        set_state(con, "llm_quota_message", h.get("detail", ""))
        out["quota_exhausted"] = True
    return out


# Thứ tự cũng là thứ tự ưu tiên khi có nhiều định dạng cùng tên.
_AUDIO_EXT = {".mp3": "audio/mpeg", ".opus": "audio/ogg", ".ogg": "audio/ogg",
              ".m4a": "audio/mp4", ".wav": "audio/wav"}


def _sting_dir():
    return project_root() / "audio" / "stings"


def _music_dir():
    return project_root() / "audio" / "music"


def nhac_nen() -> dict:
    """Thông tin bản nhạc nền đang dùng, kèm ghi công.

    Giấy phép CC BY BẮT BUỘC ghi công, nên dòng ghi công phải hiện trên giao diện
    chứ không chỉ nằm trong một file README không ai mở. Đổi nhạc thì sửa file
    .json cạnh nó, giao diện tự cập nhật theo.
    """
    d = _music_dir()
    if not d.is_dir():
        return {}
    for f in sorted(d.glob("*.json")):
        try:
            m = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (d / m.get("file", "")).is_file():
            return m
    return {}


def latest_bulletin() -> dict | None:
    d = project_root() / "audio" / "bulletins"
    # Phải loại CẢ hai file phụ, không chỉ -sources: thiếu -goc thì bản chưa phiên
    # âm bị nhận nhầm là bản tin mới nhất và UI hiển thị sai.
    files = sorted(p for p in d.glob("*.md")
                   if not p.name.endswith(("-sources.md", "-goc.md")))
    if not files:
        return None
    script = files[-1].read_text(encoding="utf-8")
    meta_path = files[-1].with_suffix(".json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    src_path = files[-1].parent / f"{files[-1].stem}-sources.md"
    goc_path = files[-1].parent / f"{files[-1].stem}-goc.md"
    raw = goc_path.read_text(encoding="utf-8") if goc_path.exists() else ""
    prev = None
    if len(files) > 1:
        pm = files[-2].with_suffix(".json")
        prev = {"name": files[-2].name,
                "meta": json.loads(pm.read_text(encoding="utf-8")) if pm.exists() else {}}
    return {
        "name": files[-1].name,
        "script": script,
        "segments": write.tts_segments(script),
        "meta": meta,
        "previous": prev,
        "sources": src_path.read_text(encoding="utf-8") if src_path.exists() else "",
        "raw": raw, 
        # Cắt đoạn y hệt bản chính để hai khung hiển thị giống hệt nhau,
        # chỉ khác nội dung. Khung trái không phát, chỉ để đối chiếu bằng mắt.
        "raw_segments": write.tts_segments(raw) if raw else [],
    }


def run_pipeline(with_fetch: bool = True, use_llm: bool = True,
                 with_write: bool = True, use_fulltext: bool = False) -> None:
    """Chạy chuỗi theo đúng những khâu được yêu cầu.

    Tách quét tin khỏi soạn bản tin để hai phiên bản nội dung (sapo / thân bài)
    thành hai nút riêng: đọc thân bài tốn thêm ~16 lượt tải và nhiều token hơn,
    nên phải là lựa chọn của người bấm, không phải mặc định ngầm.
    """
    def step(name):
        with _lock:
            _job["step"] = name

    try:
        con = connect()
        migrate(con)
        if with_fetch:
            step("Đang quét nguồn tin…")
            entries = sources.load()
            from . import fetch as fetch_mod
            fetch_mod.run(con, entries)
            step("Đang gán chuyên mục…")
            sections.reclassify(con)
            sections.sync_story_sections(con)   # bản tin đọc story.section
            step("Đang gom cụm tin…")
            cluster.run(con)
            step("Đang chấm điểm nóng…")
            score.run(con)
        if with_write:
            llm_on = (use_llm and llm.is_enabled()
                      and not get_state(con, "llm_quota_exhausted_at"))
            if llm_on and use_fulltext:
                step("Lọc tin trùng rồi tải thân bài để LLM biên tập — 2 lượt gọi, 2–4 phút…")
            elif llm_on:
                step("Lọc tin trùng rồi để LLM viết lại từ sapo — 2 lượt gọi, 1–3 phút…")
            else:
                step("Đang soạn bản tin (template)…")
            write.run(con, use_llm=use_llm, use_fulltext=use_fulltext)
        step("Xong")
        with _lock:
            _job["error"] = None
    except Exception as exc:                       # noqa: BLE001 — UI phải thấy mọi lỗi
        with _lock:
            _job["error"] = f"{type(exc).__name__}: {exc}"
        traceback.print_exc()
    finally:
        with _lock:
            _job["running"] = False
            _job["finished_at"] = utcnow_iso()


def start_job(with_fetch: bool, use_llm: bool = True, with_write: bool = True,
              use_fulltext: bool = False) -> bool:
    with _lock:
        if _job["running"]:
            return False
        _job.update(running=True, step="Bắt đầu…", error=None)
    threading.Thread(target=run_pipeline,
                     args=(with_fetch, use_llm, with_write, use_fulltext),
                     daemon=True).start()
    return True


class Handler(BaseHTTPRequestHandler):
    server_version = "newsradio-ui"

    def log_message(self, fmt, *args):            # bớt ồn trên terminal
        pass

    def _file_am_thanh(self, thu_muc, ten):
        """Trả file âm thanh nếu có. Không có thì 404 và trình phát tự bỏ qua —
        bản tin không được phép đứng lại chỉ vì thiếu một đoạn nhạc."""
        ten = "".join(c for c in ten if c.isalnum() or c in "-_.")   # chặn ../
        if "/" in ten or ".." in ten:
            return self._json({"error": "tên tệp không hợp lệ"}, 400)
        f = thu_muc / ten
        if f.is_file() and f.suffix.lower() in _AUDIO_EXT:
            return self._send(200, f.read_bytes(), _AUDIO_EXT[f.suffix.lower()])
        for ext in _AUDIO_EXT:                       # cho phép gọi không đuôi
            f = thu_muc / (ten + ext)
            if f.is_file():
                return self._send(200, f.read_bytes(), _AUDIO_EXT[ext])
        return self._json({"error": "chưa có file này"}, 404)

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        raw = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False))

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = Path(__file__).with_name("ui_page.html").read_text(encoding="utf-8")
            return self._send(200, page, "text/html; charset=utf-8")
        if self.path == "/api/status":
            with _lock:
                return self._json(dict(_job))
        if self.path.startswith("/audio/sting/"):
            return self._file_am_thanh(_sting_dir(), self.path.rsplit("/", 1)[-1])
        if self.path.startswith("/audio/music/"):
            return self._file_am_thanh(_music_dir(), self.path.rsplit("/", 1)[-1])
        if self.path == "/api/music":
            return self._json(nhac_nen())
        if self.path == "/api/stings":
            return self._json({"co": sorted(p.stem for p in _sting_dir().iterdir()
                                            if p.suffix.lower() in _AUDIO_EXT)
                               if _sting_dir().is_dir() else []})
        if self.path == "/api/latest":
            return self._json(latest_bulletin() or {})
        if self.path.startswith("/api/llm"):
            return self._json(llm_status(probe="probe=1" in self.path))
        if self.path == "/api/tts/voices":
            return self._json({"catalogue": tts.catalogue(),
                               "selected": tts.selection()})
        return self._json({"error": "không có đường dẫn này"}, 404)

    def do_POST(self):
        if self.path == "/api/tts":
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            try:
                req = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                # Đọc hết body rồi mới trả lỗi, nếu không kết nối bị reset và
                # phía gọi chỉ thấy "connection closed" chứ không thấy nguyên nhân.
                return self._json({"error": f"body phải là JSON UTF-8: {exc}"}, 400)
            text = (req.get("text") or "").strip()
            if not text:
                return self._json({"error": "thiếu text"}, 400)
            try:
                data, mime = tts.synthesize(text, req.get("voice", "nu"))
                return self._send(200, data, mime)
            except Exception as exc:                 # noqa: BLE001
                return self._json({"error": f"{type(exc).__name__}: {exc}"}, 502)
        if self.path == "/api/tts/voices":
            n = int(self.headers.get("Content-Length") or 0)
            try:
                req = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
                return self._json(tts.save_selection(req.get("engine", "edge"),
                                                     req.get("nu", ""), req.get("nam", "")))
            except (ValueError, UnicodeDecodeError) as exc:
                return self._json({"error": str(exc)}, 400)
        if self.path == "/api/llm/reset":
            con = connect()
            migrate(con)
            set_state(con, "llm_quota_exhausted_at", "")
            set_state(con, "llm_quota_message", "")
            return self._json(llm_status(probe=False))
        if self.path == "/api/played":
            # Người nghe bấm phát -> bản tin này mới TÍNH là đã lên sóng.
            # Không có mốc này thì mọi lượt soạn thử đều thành lịch sử phát và
            # bản tin sau lọc trùng với những tin chưa ai nghe.
            con = connect()
            migrate(con)
            row = con.execute("SELECT id, played_at FROM bulletin"
                              " ORDER BY id DESC LIMIT 1").fetchone()
            if row is None:
                return self._json({"error": "chưa có bản tin nào"}, 404)
            write.mark_played(con, row["id"])
            return self._json({"bulletin_id": row["id"],
                               "da_ghi_nhan": row["played_at"] is None})
        if self.path == "/api/shutdown":
            self._json({"bye": True})
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return None
        if self.path in ("/api/fetch", "/api/compose", "/api/refresh", "/api/rebuild"):
            n = int(self.headers.get("Content-Length") or 0)
            body = {}
            if n:
                try:
                    body = json.loads(self.rfile.read(n).decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    body = {}
            started = start_job(
                with_fetch=self.path in ("/api/fetch", "/api/refresh"),
                use_llm=bool(body.get("llm", True)),
                with_write=self.path != "/api/fetch",
                use_fulltext=bool(body.get("fulltext", False)))
            return self._json({"started": started}, 200 if started else 409)
        return self._json({"error": "không có đường dẫn này"}, 404)


def main() -> int:
    console.setup()
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()

    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"NewsRadio UI: http://{args.host}:{args.port}  (Ctrl+C để dừng)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
