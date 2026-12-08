# Giao diện web & khớp nối LLM

Bàn làm việc để sinh và duyệt bản tin trước khi có bộ phát sóng thật ở chặng 4.
Không phải `radio.py`.

## Chạy

**Shortcut `NewsRadio` trên Desktop** — bấm là xong. Hoặc dòng lệnh:

```bash
cd <thư-mục-newsradio>
python launch.py                               # dọn server cũ, chạy ẩn, mở trình duyệt
PYTHONPATH=src python -m newsradio.ui          # chạy trực tiếp, thấy log trên terminal
```

`launch.py` dọn server cũ theo hai nấc trước khi dựng bản mới: xin nghỉ tử tế qua
`POST /api/shutdown`, quá 2 giây không chịu thoát mới kết liễu theo PID lấy từ
`netstat`. **Chỉ giết tiến trình đang giữ đúng cổng 8765**, không đụng gì khác.
Không có bước này thì bấm shortcut lần hai sẽ chết im lặng ở lúc bind cổng.

Ba file: `launch.py` (logic), `launch.vbs` (chạy ẩn bằng `pythonw`, không cửa sổ
console), `mkshortcut.vbs` (tạo lại shortcut). Shortcut phải tạo trong thư mục dự
án rồi **copy** ra Desktop — ghi thẳng vào Desktop OneDrive bị chặn.

Chỉ dùng thư viện chuẩn — không Flask, không npm, đúng ràng buộc DESIGN.md §11.
Server chỉ nghe trên `127.0.0.1`; muốn xem từ điện thoại trong LAN thì thêm
`--host 0.0.0.0`.

## Ba nút

| Nút | Việc |
|---|---|
| **Quét tin & tạo bản tin** | fetch → gán chuyên mục → gom cụm → chấm điểm → soạn kịch bản |
| **Soạn lại (không quét)** | bỏ bước mạng, dùng dữ liệu đã có — nhanh, hợp lúc chỉnh cấu hình rồi thử lại |
| **▶ Đọc** | đọc kịch bản bằng Web Speech API của trình duyệt |

Pipeline chạy trong luồng nền và báo tiến độ từng bước (`/api/status`), nên trình
duyệt không treo trong 20–60 giây quét tin. Hai job không bao giờ chạy chồng nhau.

## Bộ đọc

Kịch bản được `write.tts_segments()` tách sẵn ở phía Python thành ba loại đoạn —
`speech`, `pause`, `music` — nên phần quyết định "cái gì thật sự phát ra loa" có
test, không nằm trong JavaScript.

Bộ đọc tôn trọng `[PAUSE: n]`, đổi cao độ giữa giọng nam và nữ, tô sáng câu đang
đọc và cuộn theo, bỏ chú thích nguồn ra khỏi lời đọc nhưng vẫn hiện link ↗ để đối
chiếu. Nhạc hiệu chưa có file (DESIGN §17) nên chỉ nghỉ 350 ms.

**Không dùng Web Speech API của trình duyệt.** Máy này chỉ có giọng Online và trả
`synthesis-failed` — đã kiểm chứng ở dự án Emo-chan. Nút Đọc gọi `POST /api/tts`,
server sinh bằng **edge-tts** (`vi-VN-HoaiMyNeural` / `vi-VN-NamMinhNeural`) rồi
trả mp3; trang tải trước 2 đoạn kế nên nghe liền mạch.

Mỗi đoạn được cache trên đĩa theo `sha1(giọng|tốc độ|văn bản)` ở
`audio/cache/tts/` đúng DESIGN §8.1 — nghe lại lần hai gần như tức thì.

edge-tts gọi ra endpoint của Microsoft nên **hỏng vặt là chuyện thường** (đo thực
tế chừng một trên năm lệnh gọi trả rỗng), nên có thử lại 3 lần kèm giãn cách.
Nhược điểm đã biết: edge-tts Việt-hoá từ tiếng Anh vì tự nhận dạng theo cả câu.

## Khớp nối LLM — mặc định TẮT

`config/config.json`, khối `llm`. Ba nhà cung cấp, **không cái nào bắt buộc khoá API**:

```jsonc
// 1. Endpoint kiểu OpenAI — Ollama, LM Studio, llama.cpp, hay proxy nội bộ
"provider": "http",
"http": { "base_url": "http://localhost:11434/v1", "model": "qwen2.5:7b",
          "api_key_env": "" }        // để trống = không gửi Authorization

// 2. Gọi một agent CLI sẵn có: prompt đẩy qua stdin, kết quả đọc từ stdout
//    ĐANG DÙNG: Claude Code CLI đã đăng nhập subscription -> không cần khoá
"provider": "command",
"command": { "argv": ["claude", "-p"] }        // hoặc đường dẫn đầy đủ tới claude.exe
//    Đổi sang Codex: ["codex", "exec", "-", "--skip-git-repo-check"]

// 3. Mặc định — soạn hoàn toàn bằng template
"provider": "off"
```

Đặt `"enabled": true` rồi mở lại UI: huy hiệu **LLM** ở thanh trên cùng tự thử một
lệnh gọi ngắn và báo sẵn sàng / lỗi, kèm nguyên văn thông báo lỗi khi rê chuột.

Nguyên tắc không đổi (DESIGN §3.1): LLM **không nằm trên đường găng**. `complete()`
trả `None` khi tắt và ném `LLMUnavailable` khi hỏng; mọi chỗ gọi phải rơi về
template. Hết quota hay chết mạng thì bản tin vẫn ra đúng giờ, chỉ khô hơn.

## API

| Đường dẫn | Việc |
|---|---|
| `GET /api/latest` | bản tin mới nhất: kịch bản, đoạn TTS, thống kê, danh sách nguồn |
| `GET /api/status` | job đang chạy tới bước nào, hoặc lỗi |
| `GET /api/llm` | thử LLM, trả trạng thái cho huy hiệu |
| `POST /api/refresh` | chạy cả chuỗi kể cả quét mạng |
| `POST /api/rebuild` | chạy lại từ dữ liệu đã có |

## Ràng buộc ToS

Bọc CLI subscription (Claude Code / Codex) chỉ hợp lệ cho **dùng cá nhân** — đúng
như đã kiểm chứng ở dự án Emo-chan. NewsRadio phát trong nhà, không phục vụ người
khác, nên nằm trong phạm vi đó. Nếu sau này mở ra cho người khác nghe thì phải
chuyển sang API key thương mại; bọc CLI không làm việc đó hợp lệ.

Đo thực tế: mỗi lệnh gọi qua `claude -p` mất **~10 giây**. Gọi từng tin một cho 22
tin là không khả thi; phải gộp mẻ như DESIGN §7.3 đã định — 2–3 lệnh gọi cho cả
bản tin, tổng chừng 30 giây.
