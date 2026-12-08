"""Cửa vào công khai của gói — dùng khi nhúng newsradio vào dự án khác.

Mặc định THUẦN CODE: không gọi LLM, không cần API key, không cần mạng ngoài
việc tải RSS. Toàn bộ pipeline chạy bằng thư viện chuẩn Python.

    from newsradio import api

    radio = api.Radio(home="/var/lib/myapp/radio")
    radio.fetch()                      # quét nguồn tin
    print(radio.compose()["text"])     # kịch bản đã sẵn sàng cho TTS

Muốn nhờ LLM viết mượt hơn thì bật `use_llm=True` và khai báo mục `llm` trong
config.json. Bật hay tắt, kịch bản vẫn ra — LLM chỉ là lớp nâng chất.
"""
import os
from pathlib import Path

from . import cluster, fetch, score, sections, sources, speak, write
from .clock import utcnow_iso
from .db import connect, migrate
from .settings import invalidate as _forget_settings

__all__ = ["Radio", "make_bulletin", "normalize_for_tts"]


def normalize_for_tts(text: str) -> str:
    """Văn bản tiếng Việt bất kỳ thành bản TTS đọc đúng: số, ngày, giờ, tỷ số,
    đơn vị, viết tắt đều thành chữ. Thuần code, dùng lại được ngoài bản tin."""
    return speak.normalize(text)


class Radio:
    """Một bản tin radio. Giữ mở một kết nối SQLite; nhớ gọi close() hoặc dùng
    trong khối `with`."""

    def __init__(self, home: str | Path | None = None, use_llm: bool = False,
                 use_fulltext: bool | None = None):
        # NEWSRADIO_HOME quyết định chỗ để DB, cache và file âm thanh. Cài bằng
        # pip mà không đặt thì mọi thứ sẽ rơi vào site-packages — không được.
        if home is not None:
            home = Path(home).resolve()
            home.mkdir(parents=True, exist_ok=True)
            os.environ["NEWSRADIO_HOME"] = str(home)
            _forget_settings()
        self.home = home
        self.use_llm = use_llm
        self.use_fulltext = use_fulltext
        self.con = connect()
        migrate(self.con)

    # ---------------------------------------------------------------- chặng
    def fetch(self) -> dict:
        """Nạp tin: quét RSS, gán chuyên mục, gom cụm, chấm điểm nóng.

        Bốn khâu chứ không chỉ khâu tải. Thiếu gom cụm và chấm điểm thì bảng
        tin rỗng và bản tin ra 0 tin dù DB có vài nghìn bài — đúng lỗi này đã
        xảy ra khi lần đầu dựng API.
        """
        entries = sources.load()
        errors = sources.validate(entries)
        if errors:
            raise ValueError("cấu hình nguồn tin sai: " + "; ".join(errors))
        sources.sync_to_db(self.con, entries)
        stats = fetch.run(self.con, entries)
        sections.reclassify(self.con)
        sections.sync_story_sections(self.con)
        stats["clustered"] = cluster.run(self.con)
        stats["scored"] = score.run(self.con)
        return stats
    def compose(self, now: str | None = None, kind: str = "regular") -> dict:
        """Soạn một bản tin từ dữ liệu đã có. Không tự quét — gọi fetch() trước.

        Trả thống kê kèm khoá 'text' là kịch bản, và 'script' là đường dẫn file.
        """
        stats = write.run(self.con, now or utcnow_iso(), kind=kind,
                          use_llm=self.use_llm, use_fulltext=self.use_fulltext)
        stats["text"] = Path(stats["script"]).read_text(encoding="utf-8")
        return stats

    def refresh(self) -> dict:
        """fetch() rồi compose() — một lượt trọn vẹn."""
        self.fetch()
        return self.compose()

    # ---------------------------------------------------------------- đọc lại
    def latest(self) -> dict | None:
        """Bản tin gần nhất đã soạn, hoặc None nếu chưa có bản nào."""
        row = self.con.execute(
            "SELECT id, kind, created_at, script_path, n_stories, llm_ratio"
            "  FROM bulletin ORDER BY created_at DESC LIMIT 1").fetchone()
        if row is None:
            return None
        out = dict(row)
        p = Path(out["script_path"])
        out["text"] = p.read_text(encoding="utf-8") if p.exists() else ""
        return out

    # ---------------------------------------------------------------- vòng đời
    def close(self) -> None:
        self.con.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
        return False


def make_bulletin(home: str | Path | None = None, fetch_first: bool = True,
                  use_llm: bool = False) -> str:
    """Đường tắt một dòng: trả thẳng kịch bản đã sẵn sàng cho TTS."""
    with Radio(home=home, use_llm=use_llm) as radio:
        if fetch_first:
            radio.fetch()
        return radio.compose()["text"]
