# DỮ LIỆU ĐÃ LƯỢC KHỎI BẢN COPY NÀY (newsradio)

Bản copy này CHỈ chứa code + asset nhỏ (4,6 MB). Bản gốc đầy đủ 1,27 GB nằm ở
`D:\vibe code\newsradio\`. Agent bảo trì đọc `docs/` trong repo để hiểu kiến trúc.

Đã lược (tất cả đều TỰ TÁI TẠO hoặc tải lại được, không phải code):

| Đã lược | Cỡ gốc | Là gì | Cách có lại |
|---|---|---|---|
| `data/radio.db` (+ `-shm`, `-wal`) | ~92 MB | SQLite chứa tin tức đã tải từ các nguồn RSS/mạng | Chạy app; pipeline tự tải tin mới và tạo lại DB từ đầu (mất lịch sử tin cũ — chấp nhận được) |
| `audio/cache/` | ~1,2 GB | Cache TTS: các đoạn đọc đã tổng hợp (3.000+ file) | Tự sinh lại khi phát bản tin; chỉ tốn thời gian tổng hợp lần đầu |
| `audio/bulletins/` | ~2 MB | Các bản tin hoàn chỉnh đã dựng | Tự sinh lại mỗi lần chạy bản tin mới |
| `cache/` (gốc repo) | ~0 | cache tạm | tự sinh |
| `__pycache__/`, `.pytest_cache/` | ~0 | rác Python/pytest | tự sinh |

GIỮ LẠI (vì là asset, không tự tái tạo): `audio/music/` (nhạc nền + `CREDITS.md` ghi nguồn
tải) và `audio/stings/`.

Lưu ý cho agent:
- Shortcut/launcher gốc trỏ đường dẫn tuyệt đối: `wscript.exe "D:\vibe code\newsradio\launch.vbs"`.
  Nếu chạy từ bản copy này, mở `launch.vbs` / `NewsRadio.lnk` và sửa đường dẫn cho khớp chỗ mới.
- Codex CLI từng đo ~20 giây/lần gọi trên máy này (xem memory dự án) — liên quan nếu đổi engine.
