# NewsRadio — Đài tin tức tự động

**Ngày:** 2026-08-14
**Trạng thái:** đã duyệt thiết kế, chờ lập kế hoạch triển khai
**Vị trí:** `D:ibe code
ewsradio` — dự án độc lập
**Bố cục:** `src/newsradio/` (mã) · `config/` (cấu hình) · `data/` (SQLite) · `audio/` (nhạc, nhạc hiệu, bản tin) · `cache/tts/` · `tests/` · `docs/`

---

## 1. Mục tiêu

Một hệ thống tự quét tin tức Việt Nam và quốc tế, tự phát hiện tin đang nóng, tự soạn bản tin thời sự tiếng Việt và tự đọc lên loa — chạy trên một máy nhỏ đặt trong nhà.

**Ràng buộc chi phối:**

- **Chi phí bằng không.** Chỉ dùng nguồn dữ liệu và dịch vụ miễn phí. Không mua API, không thuê máy chủ.
- **AI ở mức tối thiểu.** Code thuần làm phần chính; LLM chỉ được dùng ở những chỗ code thật sự không làm nổi, và luôn có đường lui khi LLM hỏng.
- **Máy sẽ bị tắt.** Không phải máy chủ chạy liên tục. Bật lên lúc nào cũng phải có tin đúng thời điểm đó.
- **Không được im sóng.** Khi máy đang bật, luôn phải có âm thanh.

**Không phải mục tiêu:** phục vụ nhiều người dùng, phát ra Internet, thay thế báo chí, hay đưa tin đầy đủ 100%.

---

## 2. Quyết định đã chốt

| Hạng mục | Quyết định |
|---|---|
| Hình thái đầu ra | Radio phát liên tục khi máy bật: bản tin mỗi 30 phút, xen nhạc |
| Phạm vi tin | Nguồn Việt Nam + nguồn quốc tế; **phát toàn bộ bằng tiếng Việt** |
| Máy chạy | Mini PC luôn bật (khuyến nghị Intel N100, 8 GB RAM, SSD 128 GB) |
| Hệ điều hành | Debian stable, không cài desktop |
| Cách soạn bản tin | Lai: template là chính, LLM cho phần khó |
| Tín hiệu đo độ nóng | **Nhiều toà soạn khác nhau cùng đăng** (không dùng burst ở bản đầu) |
| Lấp thời lượng | Bản tin đầu giờ + nhạc xen giữa |
| Khi bật máy | Bản tin **catch-up** ("từ lần nghe cuối đến giờ"), rồi về nhịp thường |
| Đường ra âm thanh | Loa cắm trực tiếp **và** stream Icecast trong LAN |
| Gom cụm bản đầu | TF-IDF thuần code, có sẵn giao diện để thay bằng embedding sau |
| TTS | `edge-tts` (giọng neural tiếng Việt của Microsoft, miễn phí, không cần khoá) |
| LLM | Free tier (Gemini hoặc tương đương), gọi theo mẻ, luôn có template dự phòng |

---

## 3. Kiến trúc

### 3.1 Nguyên tắc

**Tách sản xuất nội dung khỏi phát sóng.** Bộ phát không bao giờ chờ pipeline. Pipeline hỏng thì bộ phát vẫn có nhạc và bản tin gần nhất.

**Mọi trạng thái nằm trên đĩa.** Không có gì chỉ tồn tại trong RAM, vì máy có thể tắt bất kỳ lúc nào.

**AI đứng ngoài đường găng.** Gom cụm và chấm điểm — hai khâu mọi bản tin đều phải đi qua — không được phụ thuộc mạng ngoài RSS.

**Ranh giới giữa các thành phần là bảng SQLite và thư mục file**, không phải lời gọi hàm. Mỗi script chạy tay được độc lập và kiểm tra được bằng dữ liệu mẫu.

### 3.2 Bảy thành phần

| Thành phần | Nhiệm vụ | Vào → Ra | Cần mạng |
|---|---|---|---|
| `fetch.py` | Tải RSS + trang chuyên mục, chuẩn hoá, khử trùng lặp | `sources.json` → bảng `article` | Có |
| `cluster.py` | Gom bài cùng sự kiện thành cụm tin | `article` → `story` | Không |
| `score.py` | Chấm điểm nóng | `story` → `story.hotness` | Không |
| `write.py` | Chọn rundown, soạn kịch bản phát thanh | `story` → `bulletin` + `.md` | Có (LLM, tuỳ chọn) |
| `speak.py` | TTS từng câu, cache, ghép thành audio | `.md` → `.mp3` | Có (edge-tts) |
| `radio.py` | Daemon phát: quản playlist bản tin + nhạc | thư mục audio → loa / Icecast | Không |
| `wake.py` | Lúc khởi động: chọn bản tin đầu tiên là catch-up hay thường | `state` → kích hoạt chuỗi trên | Không |

Phụ trợ: `prune.py` (dọn dẹp + `VACUUM` + sinh `status.html`), `eval_cluster.py` (đo chất lượng gom cụm), `control.py` (HTTP điều khiển trong LAN).

### 3.3 Luồng

**Nhịp thường (máy đang chạy):**

```
mỗi 10 phút : fetch → cluster → score
mỗi 30 phút : write → speak
liên tục    : radio.py tự nhặt file bản tin mới xuất hiện
```

**Khi khởi động:**

| Thời điểm | Xảy ra gì |
|---|---|
| t = 0 | `radio.service` lên, phát nhạc hiệu + câu cố định *"Đang cập nhật tin tức"*, rồi nhạc |
| t ≈ 5 giây | systemd chạy bù các timer đã trôi (`Persistent=true`) |
| t ≈ 1 phút | Tải xong RSS + backfill, gom cụm, chấm điểm |
| t ≈ 2 phút | `wake.py` so `last_heard_at` với hiện tại → sinh bản tin catch-up |
| t ≈ 2,5 phút | File `.mp3` xuất hiện → `radio.py` chèn ngay sau bài nhạc đang phát |
| Sau đó | Về nhịp thường |

`radio.py` ghi `last_heard_at` vào SQLite mỗi khi phát xong một bản tin. Đó là toàn bộ trạng thái cần thiết để catch-up hoạt động qua các lần tắt máy.

---

## 4. Thu thập tin (`fetch.py`)

**Nguồn:** khoảng 30 feed — ~20 nguồn Việt Nam (VnExpress, Tuổi Trẻ, Thanh Niên, VietnamNet, Dân Trí, Báo Chính phủ…) và ~10 nguồn quốc tế (Reuters, AP, BBC, Nikkei Asia, Channel News Asia…). Danh sách nằm trong `sources.json`, không hard-code.

**Bắt buộc dùng request có điều kiện** (`ETag` / `If-Modified-Since`). Phần lớn feed sẽ trả 304 và gần như không tốn byte nào. Đây là yêu cầu từ đầu, không phải tối ưu về sau — nó cắt băng thông từ ~220 MB/ngày xuống còn vài chục MB.

**Khử trùng lặp** theo `sha1(URL đã chuẩn hoá)`: bỏ tham số theo dõi (`utm_*`, `fbclid`), bỏ fragment, chuẩn hoá scheme và dấu `/` cuối.

**Chỉ lưu tiêu đề + sapo, không lưu toàn văn bài báo.** Sapo đủ cho cả gom cụm lẫn soạn bản tin, và quyết định này cắt dung lượng đi khoảng 5 lần.

**Xử lý `published_at` — dữ liệu bẩn, phải xử lý tường minh:**

1. Ép mọi mốc thời gian về UTC.
2. Không phân tích được, hoặc thiếu múi giờ, hoặc nằm ở tương lai → dùng `fetched_at` và **bật cờ `time_estimated = 1`**.
3. Bài có `time_estimated = 1` **bị loại khỏi phép tính độ nén thời gian**, nhưng vẫn được tính vào phép đếm số toà soạn.

Không xử lý chỗ này thì mọi bài backfill sẽ cùng đổ vào một phút và giả vờ là tin nóng.

**Chế độ backfill** (`--backfill`): dùng khi khởi động sau thời gian dài tắt máy. Bổ sung hai nguồn đào sâu quá khứ hơn RSS thường: trang chuyên mục HTML và Google News RSS theo truy vấn. Vẫn không phủ được 100% khoảng trống — nên lời dẫn bản tin catch-up phải nói đúng phạm vi (*"tổng hợp các tin chính từ 6 giờ sáng đến giờ"*), không được ngụ ý đầy đủ.

---

## 5. Gom cụm (`cluster.py`)

### 5.1 Biểu diễn văn bản

Mỗi bài rút thành túi từ có trọng số, lấy từ **tiêu đề + sapo**:

- Chuẩn hoá Unicode NFC, hạ chữ thường, bỏ dấu câu. **Giữ nguyên dấu tiếng Việt** — bỏ dấu sẽ làm "hoà" và "họa" đụng nhau.
- Sinh cả **unigram lẫn bigram**. Bigram thay cho bộ tách từ: "Ngân hàng Nhà nước" không cần được nhận là từ ghép, chỉ cần `ngân+hàng` và `nhà+nước` cùng xuất hiện ở hai bài là đủ để khớp.
- Loại ~200 hư từ tiếng Việt (`stopwords_vi.txt`).
- IDF tính trên cửa sổ trượt 30 ngày — tự động đề cao tên riêng, số liệu, địa danh và dìm từ chung chung.

### 5.2 Thuật toán: quét một lượt, tăng dần

```
Với mỗi bài mới (theo thứ tự published_at):
    ứng viên ← các cụm ĐANG MỞ có chung ≥1 token hiếm (tra qua chỉ mục ngược)
    tốt nhất ← cụm có cosine cao nhất với centroid
    nếu cosine ≥ NGƯỠNG → nhập cụm, cập nhật centroid
    ngược lại            → mở cụm mới
```

- **Cụm đang mở** = có bài mới trong 24 giờ; chỉ những cụm này vào danh sách ứng viên.
- **Cửa sổ xử lý** = 72 giờ: bài cũ hơn 72 giờ không được gom lại nữa, kể cả khi chưa thuộc cụm nào — nó đứng thành cụm một-bài và tự tụt hạng theo hệ số độ mới.
- **Centroid tính từ tối đa 10 bài đại diện** để cụm không trôi chủ đề khi kéo dài nhiều ngày.
- **Chỉ mục ngược** khiến mỗi bài chỉ phải so với vài chục cụm thay vì tất cả. Mẻ 2.000 bài chạy xong trong vài giây.
- **Bài đại diện của cụm** = bài có nguồn hạng cao nhất, ưu tiên bài có sapo đầy đủ.

### 5.3 Ngưỡng phải được đo, không được đoán

**ĐÃ ĐO 2026-08-14: ngưỡng chốt là 0.30** (goldset 79 cặp: F1 0.855, precision 0.94, recall 0.78). Ngưỡng phỏng đoán 0.45 chỉ đạt recall 0.35 — xé rời hai phần ba số cặp cùng sự kiện. Quy trình bên dưới vẫn là cách đo lại khi nguồn tin thay đổi.

Giá trị khởi đầu **0.45 là phỏng đoán**. `eval_cluster.py` là bắt buộc, không phải tuỳ chọn:

- Đầu vào: `goldset.json` — khoảng 50 cặp bài do người gán tay (`cùng sự kiện` / `khác sự kiện`).
- Xử lý: quét ngưỡng 0.30 → 0.60, in độ chính xác (precision/recall/F1) từng mức.
- Đầu ra: một con số có căn cứ để đưa vào `config.json`.

Không có bước này thì toàn bộ chất lượng bản tin xây trên một hằng số đoán mò.

### 5.4 Đường thay bằng embedding (giai đoạn sau)

Định nghĩa sẵn giao diện hẹp:

```python
def vectorize(text: str) -> Vector
def similarity(a: Vector, b: Vector) -> float
```

Bản đầu cài bằng TF-IDF. Khi cần nâng cấp, thay bằng embedding **mà không đụng tới thuật toán gom cụm, chấm điểm hay bất cứ thứ gì phía sau**.

Chỗ TF-IDF thua là khi hai báo viết cùng sự kiện mà không dùng chung token hiếm nào — ví dụ *"Giá vàng lập đỉnh lịch sử"* và *"SJC vượt mốc 145 triệu đồng mỗi lượng"*. Khi nâng cấp, dùng **lọc hai ngưỡng** để chỉ trả chi phí cho vùng lưỡng lự:

```
cosine ≥ 0.55        → chắc chắn cùng cụm
cosine ≤ 0.30        → chắc chắn khác cụm
0.30 < cosine < 0.55 → CHỈ vùng này mới tính embedding (~5–10% số cặp)
```

Mô hình đa ngữ nhỏ chạy ONNX (~90 MB, không cần PyTorch) xử lý được khối lượng này trên N100 trong khoảng một phút mỗi ngày — chạy local, không quota, giữ nguyên nguyên tắc AI đứng ngoài đường găng mạng.

Quyết định bật hay không **do `eval_cluster.py` phán xử trên dữ liệu thật**, không do phỏng đoán.

---

## 6. Chấm điểm nóng (`score.py`)

```
hotness = log(1 + số_DOMAIN_khác_nhau)
        × độ_nén_thời_gian
        × độ_mới
        × hạng_nguồn_trung_bình
        × hệ_số_chuyên_mục
```

| Yếu tố | Định nghĩa | Vì sao |
|---|---|---|
| `số_DOMAIN_khác_nhau` | Đếm **tên miền riêng biệt**, không đếm số bài | VnExpress đăng 5 bài về một vụ không phải "đồng loạt"; 5 tờ báo khác nhau mới là |
| `độ_nén_thời_gian` | Khoảng cách giữa bài đầu tiên và bài thứ ba trong cụm (chỉ tính bài có `time_estimated = 0`) | Tách breaking news thật khỏi chủ đề lúc nào cũng nhiều bài (bóng đá, showbiz) |
| `độ_mới` | Suy giảm theo hàm mũ, giảm một nửa sau 6 giờ | Tin cũ phải tự tụt hạng |
| `hạng_nguồn` | Trọng số thủ công trong `sources.json` | Hãng thông tấn lớn đáng tin hơn trang tổng hợp |
| `hệ_số_chuyên_mục` | Hệ số nhân theo chuyên mục, để trong `config.json` | Sẽ phải chỉnh liên tục trong hai tuần đầu — không được nằm trong code |

Sau mỗi lần chấm, `score.py` cập nhật `hotness_peak = max(hotness_peak, hotness)`. Đây là mốc để §7.2 phát hiện diễn biến mới của cụm tin đã lên sóng.

**Cố ý không dùng LLM ở đây.** "Nóng" là bài toán đếm, không phải bài toán hiểu: câu hỏi thật sự là *"bao nhiêu toà soạn khác nhau thấy chuyện này đủ quan trọng để đăng, và trong bao lâu?"* — `COUNT(DISTINCT domain)` trả lời chính xác tuyệt đối. Giao việc này cho LLM là đánh đổi một phép đo khách quan lấy một phán đoán không lặp lại được, không giải thích được, và không gắn với chuyện đang thực sự xảy ra hôm nay.

**Ngoại lệ, mặc định TẮT** (`config.llm.significance_rerank = false`): cho LLM chấm 20–30 cụm đầu bảng một điểm "mức hệ trọng với người nghe Việt Nam", trộn vào với trọng số ~25% như **yếu tố phá thế hoà**. Chỉ nên bật sau khi đã nghe thật và thấy bảng xếp hạng lệch (tin chuyên ngành quan trọng bị dìm, drama người nổi tiếng bị đẩy lên). Gọi hỏng thì rơi về điểm thuần đếm.

---

## 7. Soạn bản tin (`write.py`)

### 7.1 Cấu trúc

Mục tiêu **~15 phút ≈ 2.200 từ** (chốt 2026-08-14 sau khi nghe thử; mục tiêu ban đầu 8–12 phút cho bản tin quá cụt khi mỗi tin chỉ đọc được 1 câu).

| Khối | Thời lượng | Nội dung |
|---|---|---|
| Nhạc hiệu | 5 giây | File cố định |
| Lời chào | 10 giây | *"Bản tin thời sự lúc 9 giờ sáng, thứ Năm 14 tháng 8"* — **mốc giờ luôn nói ra** |
| Điểm tin đầu | 40 giây | 5 tiêu đề nóng nhất, mỗi tin một câu |
| Trong nước | 4–5 phút | 6–8 cụm tin |
| Kinh tế | 1–2 phút | 3–4 cụm |
| Quốc tế | 2–3 phút | 4–5 cụm (đã dịch) |
| Điểm tin nhanh | 1 phút | 8–10 tiêu đề còn lại |
| Kết | 10 giây | *"Bản tin tiếp theo lúc 9 rưỡi"* |

**Độ chi tiết giảm dần theo hạng:** top 3 đọc 3–4 câu; hạng 4–10 đọc 1–2 câu; phần đuôi chỉ đọc tiêu đề. Bản tin tự co giãn khi ngày ít tin.

### 7.2 Ràng buộc chọn tin

- Tối đa **2 cụm mỗi chuyên mục** ở các khối chính.
- Cụm đã lên sóng trong **3 giờ** qua bị loại, **trừ khi có diễn biến mới**: `n_articles` tăng ≥ 50% so với `aired_n_articles`, hoặc `hotness` vượt `hotness_peak` cũ. Khi đó đọc lại với nhãn *"diễn biến mới nhất"*.
- Mọi tin đều dẫn nguồn: *"theo VnExpress"*.
- Mọi tin đều kèm mốc thời gian tương đối khi bài cũ hơn 2 giờ: *"tin lúc 9 giờ sáng nay"*.

### 7.3 Ranh giới template / LLM

| Template (không AI) | LLM |
|---|---|
| Lời chào, chuyển mục, kết, mốc giờ | Dịch + rút gọn **toàn bộ khối quốc tế** |
| Điểm tin đầu, điểm tin nhanh (chỉ tiêu đề) | Viết lại **top 3–5 tin trong nước** thành văn nói |
| Tin trong nước hạng 4 trở xuống — sapo của báo vốn đã là văn viết chỉn chu | *(tuỳ chọn, mặc định TẮT)* chấm mức hệ trọng |
| Chuẩn hoá số liệu, viết tắt cho TTS | *(mặc định BẬT)* một lượt "biên tập viên" cuối |

Các lệnh gọi được **gộp mẻ**: toàn bộ tin quốc tế trong một prompt, toàn bộ top tin trong nước trong một prompt. Tổng **2–3 lệnh gọi cho mỗi bản tin**, khoảng 100 lệnh mỗi ngày.

**Bộ đếm quota** trong bảng `state`: khi chạm 80% hạn mức ngày, tự hạ cấp về template và ghi log; khi chạm 100%, không gọi nữa.

### 7.4 Chống bịa: kiểm tra bằng code

Prompt phải ràng buộc *"chỉ dùng thông tin trong dữ liệu được cung cấp, không thêm bối cảnh, không suy đoán"* — nhưng ràng buộc bằng lời không kiểm chứng được. Sau mỗi lần gọi, chạy kiểm tra máy móc:

> Mọi **con số** và **tên riêng viết hoa** trong văn bản LLM trả về phải xuất hiện trong dữ liệu đầu vào. Xuất hiện thứ lạ → **loại đoạn đó, rơi về template**, ghi log.

Kiểm tra này rẻ (vài chục dòng regex) và bắt đúng loại lỗi nguy hiểm nhất của tin tức: con số sai, tên sai, chức danh bịa. Nó không bắt được lỗi diễn giải sai sắc thái — đó là giới hạn đã biết và chấp nhận.

### 7.5 Chuỗi rơi

```
LLM lỗi / hết quota / quá 20 giây / không qua kiểm tra số-tên
        ↓
Template (sapo nguyên văn + câu dẫn cố định)
        ↓
Bản tin vẫn ra đúng giờ, chỉ khô hơn
```

**Ngoại lệ — khối quốc tế không có template thay thế.** Dịch hỏng thì **bỏ hẳn khối đó** và nói *"phần tin thế giới tạm gián đoạn"*. Không đọc tiếng Anh chen vào, không đọc bản dịch máy đáng ngờ.

### 7.6 Định dạng kịch bản

`.md` vừa để người đọc kiểm tra, vừa là đầu vào máy cho `speak.py`:

```markdown
[MUSIC: sting-open]
[VOICE: nu] Bản tin thời sự lúc 9 giờ sáng, thứ Năm 14 tháng 8.
[VOICE: nu] Ngân hàng Nhà nước vừa công bố... <!-- story:1847 src:vnexpress.net/... -->
[MUSIC: sting-section]
[VOICE: nam] Tin thế giới.
```

Mỗi câu kèm chú thích `story_id` + URL nguồn để truy vết ngược khi nghe thấy chỗ sai.

### 7.7 Chuẩn hoá phát âm — dùng luật, không dùng LLM

| Đầu vào | Đọc thành |
|---|---|
| `TP.HCM` | Thành phố Hồ Chí Minh |
| `1.234 tỷ` | một nghìn hai trăm ba mươi tư tỷ |
| `USD`, `%`, `m²` | đô la Mỹ, phần trăm, mét vuông |
| `14/8` | ngày mười bốn tháng tám |
| `UBND`, `GDP`, `EU` | Uỷ ban Nhân dân, GDP *(đọc từng chữ)*, Liên minh châu Âu |

Bảng luật nằm trong `pronounce.json`, bổ sung dần khi nghe thấy chỗ chướng tai. Không giao cho LLM vì nó vừa có thể sửa luôn nội dung, vừa cho kết quả khác nhau giữa các lần chạy — trong khi một dòng JSON thì sửa một lần là đúng mãi.

---

## 8. Đọc và phát sóng

### 8.1 `speak.py`

Tách kịch bản thành từng câu; mỗi câu là một đơn vị TTS và một đơn vị cache.

```
khoá cache = sha1(giọng + văn bản đã chuẩn hoá + tốc độ)
đường dẫn  = cache/tts/ab/abcdef123....mp3      ← chia thư mục theo 2 ký tự đầu
```

Chia câu (không gửi cả bản tin một lần) vì: tin lặp giữa các bản tin tái dùng được ngay (tỉ lệ trúng cache thực tế thường 30–50%), một câu hỏng không kéo sập cả bản tin, và gọi song song được.

- **Giọng:** `vi-VN-HoaiMyNeural` (nữ) dẫn chính, `vi-VN-NamMinhNeural` (nam) cho khối quốc tế. Tốc độ `+5%`.
- **Song song 4 luồng**, thử lại kèm giãn cách tăng dần. Không vượt quá — đây là endpoint miễn phí.
- Bản tin 10 phút ≈ 100 câu, trừ cache còn ~60 lệnh gọi → **khoảng 30 giây**.

**Ghép file bằng `ffmpeg concat` chế độ copy luồng, không mã hoá lại.** Điều kiện: mọi mảnh cùng định dạng — nên nhạc hiệu và nhạc nền phải được chuyển sẵn về **24 kHz / 48 kbps / mono một lần lúc cài đặt**. Làm đúng thì ghép gần như tức thời; làm sai thì mỗi bản tin tốn 30–40 giây CPU vô ích.

Nhạc cũng chuẩn hoá âm lượng theo **EBU R128 một lần lúc chuẩn bị**, để nhạc không to hơn giọng đọc.

Đầu ra mỗi bản tin, ba file cùng tên: `.mp3`, `.md` (kịch bản), `.json` (thời lượng, danh sách `story_id`, `llm_ratio`, thời điểm tạo). File tạm ghi vào tmpfs; chỉ ba file này xuống đĩa.

### 8.2 `radio.py`

Không tự viết bộ trộn âm thanh. Dùng **mpv chạy nền nhận lệnh qua socket**:

```
mpv --idle --no-video --input-ipc-server=/run/newsradio.sock
```

`radio.py` gửi lệnh `loadfile ... append` khi hàng đợi vơi. mpv lo gapless, âm lượng, và không chết khi gặp file hỏng. Logic chọn bài còn khoảng 150 dòng:

```
Hàng đợi còn < 2 bài?
  ├─ Có bản tin mới chưa phát?    → xếp bản tin vào
  ├─ Đến giờ chẵn/rưỡi ± 5 phút?  → xếp bản tin gần nhất (kèm nhãn "phát lại")
  └─ Còn lại                      → một bài nhạc, xáo trộn, tránh lặp trong 20 bài gần nhất
```

Cập nhật `state.last_heard_at` mỗi khi phát xong một bản tin.

### 8.3 Ra hai đích cùng lúc

Không chạy hai bộ phát song song (chúng sẽ lệch nhau). Một nguồn, tách đôi ở tầng dưới:

```
mpv → thiết bị ALSA loopback (snd-aloop)
          └→ ffmpeg đọc loopback ─┬→ loa (ALSA hw:0)
                                  └→ Icecast (LAN, cổng 8000)
```

`ffmpeg` làm nhiệm vụ nhân đôi; `snd-aloop` nạp lúc khởi động. **Đây là chi tiết rối nhất của cả hệ thống.** Đường lui nếu dựng khó: bỏ Icecast, chỉ giữ loa — không đổi một dòng nào ở các phần khác.

**Icecast chỉ mở trong LAN, không port-forward ra Internet** — lý do vừa kỹ thuật vừa pháp lý (xem §13).

### 8.4 Điều khiển

Một HTTP server nhỏ (thư viện chuẩn, ~40 dòng) chỉ nghe trên LAN, bốn nút, mở bằng trình duyệt điện thoại:

1. Bỏ qua bài đang phát
2. Phát lại bản tin mới nhất
3. Tạm dừng / tiếp tục
4. **"Tin này sai"** → ghi `story_id` đang phát vào bảng `feedback`

---

## 9. Lược đồ dữ liệu

SQLite, chế độ WAL, `synchronous = NORMAL`.

```sql
CREATE TABLE source (
  id            INTEGER PRIMARY KEY,
  domain        TEXT NOT NULL UNIQUE,
  name          TEXT NOT NULL,
  feed_url      TEXT NOT NULL,
  section       TEXT,                       -- chuyên mục ta gán cho feed
  lang          TEXT NOT NULL,              -- 'vi' | 'en'
  rank          REAL NOT NULL DEFAULT 1.0,
  etag          TEXT,                       -- cho request có điều kiện
  last_modified TEXT,
  last_ok_at    TEXT,
  last_error    TEXT,
  enabled       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE article (
  id             INTEGER PRIMARY KEY,
  url_hash       TEXT NOT NULL UNIQUE,      -- sha1(URL đã chuẩn hoá)
  url            TEXT NOT NULL,
  source_id      INTEGER NOT NULL REFERENCES source(id),
  title          TEXT NOT NULL,
  summary        TEXT,                      -- sapo; KHÔNG lưu toàn văn
  section        TEXT,
  lang           TEXT NOT NULL,
  published_at   TEXT NOT NULL,             -- ISO8601 UTC
  time_estimated INTEGER NOT NULL DEFAULT 0,
  fetched_at     TEXT NOT NULL,
  story_id       INTEGER REFERENCES story(id),
  slimmed        INTEGER NOT NULL DEFAULT 0 -- 1 = đã rút gọn (xoá summary)
);
CREATE INDEX ix_article_pub     ON article(published_at);
CREATE INDEX ix_article_story   ON article(story_id);
CREATE INDEX ix_article_src_pub ON article(source_id, published_at);

CREATE TABLE story (
  id               INTEGER PRIMARY KEY,
  centroid         TEXT NOT NULL,           -- JSON {token: weight}, đã chuẩn hoá
  rep_article_id   INTEGER REFERENCES article(id),
  title            TEXT NOT NULL,
  section          TEXT,
  first_seen_at    TEXT NOT NULL,           -- min(published_at)
  last_seen_at     TEXT NOT NULL,           -- max(published_at)
  n_articles       INTEGER NOT NULL DEFAULT 1,
  n_domains        INTEGER NOT NULL DEFAULT 1,
  hotness          REAL NOT NULL DEFAULT 0,
  hotness_peak     REAL NOT NULL DEFAULT 0,
  aired_at         TEXT,
  aired_count      INTEGER NOT NULL DEFAULT 0,
  aired_n_articles INTEGER                  -- n_articles tại lần lên sóng cuối
);
CREATE INDEX ix_story_hot  ON story(hotness DESC);
CREATE INDEX ix_story_last ON story(last_seen_at);

CREATE TABLE bulletin (
  id           INTEGER PRIMARY KEY,
  kind         TEXT NOT NULL,               -- 'regular' | 'catchup' | 'daily'
  created_at   TEXT NOT NULL,
  window_from  TEXT,
  window_to    TEXT,
  script_path  TEXT NOT NULL,
  audio_path   TEXT,
  duration_sec REAL,
  n_stories    INTEGER,
  llm_ratio    REAL,                        -- tỉ lệ đoạn do LLM sinh
  played_at    TEXT
);

CREATE TABLE bulletin_story (
  bulletin_id INTEGER NOT NULL REFERENCES bulletin(id),
  story_id    INTEGER NOT NULL REFERENCES story(id),
  slot        TEXT NOT NULL,                -- headline|domestic|econ|world|brief
  rank        INTEGER NOT NULL,
  PRIMARY KEY (bulletin_id, story_id)
);

CREATE TABLE state (                        -- last_heard_at, last_fetch_at, llm_quota_day…
  k          TEXT PRIMARY KEY,
  v          TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE health (
  id     INTEGER PRIMARY KEY,
  at     TEXT NOT NULL,
  metric TEXT NOT NULL,
  value  REAL NOT NULL
);
CREATE INDEX ix_health ON health(metric, at);

CREATE TABLE feedback (
  id          INTEGER PRIMARY KEY,
  at          TEXT NOT NULL,
  story_id    INTEGER REFERENCES story(id),
  bulletin_id INTEGER REFERENCES bulletin(id),
  note        TEXT
);

CREATE TABLE llm_call (
  id         INTEGER PRIMARY KEY,
  at         TEXT NOT NULL,
  purpose    TEXT NOT NULL,                 -- translate|rewrite|edit|significance
  ok         INTEGER NOT NULL,
  tokens_in  INTEGER,
  tokens_out INTEGER,
  error      TEXT
);
```

### File cấu hình

| File | Nội dung |
|---|---|
| `sources.json` | Danh sách feed, chuyên mục, ngôn ngữ, hạng nguồn |
| `config.json` | Ngưỡng gom cụm, trọng số chấm điểm, hệ số chuyên mục, ngân sách từ theo khối, cờ bật/tắt LLM |
| `retention.json` | Mốc giữ dữ liệu (§10) |
| `pronounce.json` | Bảng chuẩn hoá phát âm |
| `stopwords_vi.txt` | Hư từ tiếng Việt |
| `goldset.json` | ~50 cặp bài gán tay cho `eval_cluster.py` |

Khoá API LLM đọc từ biến môi trường, **không nằm trong file cấu hình**.

---

## 10. Dung lượng và chính sách lưu trữ

### Ước tính (30 nguồn, ~2.000 bài/ngày sau khử trùng lặp, máy bật ~16 giờ/ngày)

| Loại | Đơn vị | Mỗi ngày |
|---|---|---|
| Bài tin (tiêu đề + sapo) | ~1,5 KB/bài | 3 MB |
| Cụm tin + điểm nóng | ~0,5 KB/cụm | 0,1 MB |
| Kịch bản `.md` | ~10 KB/bản | 0,3 MB |
| **Audio bản tin** | **~4 MB/bản (10 phút, 48 kbps mono)** | **~128 MB** |
| **Cache TTS** | ~36 KB/câu | **~30 MB** |

**99% dung lượng là audio.** Suy ra nguyên tắc: **giữ chữ lâu, xoá tiếng sớm.**

> ✅ **ĐÃ ĐO 2026-08-14** (xem `docs/CHANG-1-2-KETQUA.md` §1): 17 feed / 14 toà soạn, **841 bài trong cửa sổ 72 giờ**, **~0,75 KB/bài** — bằng một nửa ước tính 1,5 KB. Kết luận về đĩa không đổi: 32 GB thoải mái, audio vẫn chiếm ~99%.

### Chính sách xoá

| Dữ liệu | Giữ | Lý do |
|---|---|---|
| `article` (đủ trường) | 14 ngày | Gom cụm chỉ cần 72 giờ; 14 ngày để làm tin nền |
| `article` sau 14 ngày | Rút còn `url_hash + title + published_at`, giữ 1 năm | ~300 B/bài; đủ để không đọc lại tin cũ |
| `story` + lịch sử điểm | 1 năm | ~36 MB/năm, rẻ và hữu ích |
| Kịch bản `.md` | Vĩnh viễn, gzip theo tháng | ~20 MB/năm sau nén |
| **MP3 bản tin thường** | **48 giờ** | Chốt chặn dung lượng chính (~250 MB) |
| MP3 "điểm tin ngày" (1/ngày) | 30 ngày | ~120 MB |
| Cache TTS | 72 giờ **hoặc** trần LRU 500 MB | Cái nào chạm trước thì cắt |
| Log | 7 ngày, xoay vòng | |

Trạng thái ổn định: **~1,2 GB**, không tăng thêm.

**`VACUUM` hàng tuần là bắt buộc** — SQLite không tự co file sau khi xoá.

Mọi mốc trên nằm trong `retention.json`.

### Công thức tự tính lại

```
Đĩa ổn định ≈ (bài/ngày × 1,5 KB × 14)
            + (bản tin/ngày × 4 MB × 2)
            + cache TTS (trần 500 MB)
            + nhạc nền
```

Hai nút vặn hiệu quả nhất: **số bản tin mỗi ngày** và **số giờ giữ MP3**.

---

## 11. Máy và hệ điều hành

### Cấu hình

| Mức | Máy |
|---|---|
| Tối thiểu | Raspberry Pi 4 / 2 GB, thẻ 32 GB |
| **Khuyến nghị** | **Mini PC Intel N100, 8 GB RAM, SSD 128 GB** — x86 nên thư viện cài trơn, ffmpeg nhanh, idle ~6 W |
| Dư dả | Bất kỳ NAS/máy cũ nào đã luôn bật |

RAM đỉnh toàn pipeline ~500 MB; cộng player và OS dưới 1,5 GB. **Không cần GPU** (đã chốt không chạy LLM local).

Tổng đĩa: OS + phần mềm 3 GB, dữ liệu ổn định 1,2 GB, nhạc nền 1–3 GB, chỗ trống 3 GB → **32 GB thoải mái, 64 GB thì quên luôn chuyện dọn dẹp**.

### Hệ điều hành: Debian stable, không desktop

Idle ~300 MB RAM. Kho gói có đủ mọi thứ cần. Đã cân nhắc và loại: Ubuntu Server (kèm snapd), Alpine (musl gây phiền khi cài wheel Python), DietPi (được, nếu muốn ít dòng lệnh), Windows (idle 2+ GB, tự reboot sau update), Docker/Proxmox (thừa cho máy một mục đích).

```bash
# Debian netinst → bước tasksel BỎ CHỌN "Debian desktop environment",
# chỉ giữ "SSH server" + "standard system utilities"

apt install python3 python3-venv ffmpeg mpv sqlite3 curl ca-certificates

timedatectl set-timezone Asia/Ho_Chi_Minh     # BẮT BUỘC: bản tin đọc mốc giờ ra miệng
timedatectl set-ntp true

# /etc/fstab:  ... ext4  defaults,noatime  0 1
systemctl enable fstrim.timer

# /etc/systemd/journald.conf:  SystemMaxUse=200M

apt install unattended-upgrades               # chỉ vá security, KHÔNG tự reboot

python3 -m venv /opt/newsradio/.venv
/opt/newsradio/.venv/bin/pip install edge-tts # gần như là phụ thuộc Python duy nhất
```

Phụ thuộc Python giữ ở mức tối thiểu: `edge-tts` cho giọng đọc; phần còn lại dùng thư viện chuẩn (`urllib`, `sqlite3`, `xml.etree`, `hashlib`). Không framework, không scikit-learn/numpy.

### systemd thay cron

`cron` bỏ qua mọi lịch trôi qua trong lúc máy tắt. `systemd` không:

```ini
# newsradio-pipeline.timer
[Timer]
OnCalendar=*:0/10
Persistent=true          # máy tắt lúc lịch chạy → chạy bù NGAY khi bật lại
```

Đây chính là lời giải cho bài toán máy tắt: hệ điều hành lo phần chạy bù, nên `wake.py` chỉ còn một việc duy nhất là chọn bản tin đầu tiên là catch-up hay bản thường.

| Unit | Vai trò | Điểm mấu chốt |
|---|---|---|
| `radio.service` | Player, chạy mãi | `Restart=always`, `RestartSec=5` |
| `newsradio-pipeline.timer` | fetch → cluster → score → write → speak | `Persistent=true`, `Nice=10`, `MemoryMax=1G` để pipeline không bóp nghẹt player |
| `newsradio-prune.timer` | Dọn dẹp + `VACUUM` + sinh `status.html` | Chạy 04:00 |

### BIOS

- **Restore on AC Power Loss → Power On.** Mất điện xong có điện lại thì máy tự lên.
- **Wake on RTC → 05:30.** Máy tự bật trước giờ dậy, pipeline chạy bù xong xuôi. Kết hợp `systemctl suspend` lúc khuya thì chỉ tốn điện khi thật sự nghe.

### Ràng buộc lên mã nguồn

Phát triển trên Windows, chạy trên Debian → mã phải trung lập hệ điều hành **ngay từ đầu**: dùng `pathlib` chứ không nối chuỗi đường dẫn; gọi `ffmpeg` qua `subprocess` với danh sách tham số, **không** `shell=True`; mọi đường dẫn đọc từ file cấu hình, không hard-code.

Nếu Pi dùng thẻ SD: ghi các đoạn audio trung gian vào `tmpfs`, chỉ lưu file bản tin cuối xuống đĩa (giảm lượng ghi khoảng một phần ba).

**Băng thông:** ~10 GB/tháng nếu không dùng request có điều kiện; giảm còn vài GB nếu có. Đáng lưu ý khi máy nối 4G.

---

## 12. Xử lý lỗi và quan sát hệ thống

### Phân tầng theo hậu quả

| Tầng | Sự cố | Xử lý |
|---|---|---|
| **0 — cấm xảy ra** | Im sóng | `Restart=always` + luôn còn nhạc trong hàng đợi |
| 1 — giảm chất lượng | LLM lỗi; một nguồn RSS chết; một câu TTS hỏng | Rơi về template; bỏ qua nguồn; bỏ câu đó, **không bỏ cả bản tin** |
| 2 — bỏ một khối | Dịch hỏng | Bỏ khối quốc tế, nói rõ *"tin thế giới tạm gián đoạn"* |
| 3 — không có bản tin mới | Pipeline lỗi nặng | Phát lại bản gần nhất kèm nhãn thời gian |

### Sáu chỉ số bắt hỏng âm thầm

Với hệ chạy nền, thứ nguy hiểm không phải crash (systemd dựng dậy trong 5 giây) mà là hệ thống **vẫn chạy, vẫn phát, nhưng đã sai từ nhiều ngày trước**:

| Hỏng âm thầm | Chỉ số |
|---|---|
| Một báo đổi URL feed → 404 lặng lẽ | Số bài theo nguồn về 0 quá 6 giờ |
| Feed trả nội dung cũ do cache CDN | Tuổi bài mới nhất của nguồn đó |
| Ngưỡng gom cụm trôi → đọc trùng tin | Tỉ lệ cụm chỉ có 1 bài; tổng số cụm mỗi ngày |
| Hết quota LLM → âm thầm dùng template mãi | `bulletin.llm_ratio` |
| `published_at` hỏng → thứ tự tin loạn | Tỉ lệ bài có `time_estimated = 1` |
| Đĩa gần đầy | Ngưỡng 85% |

Ghi vào bảng `health` mỗi lần pipeline chạy. `prune.py` sinh trang **`status.html` tĩnh** (sáu chỉ số, biểu đồ số bài 7 ngày, danh sách nguồn kèm lần cuối có bài), mở bằng điện thoại trong LAN. **Không dựng Prometheus/Grafana** — thừa cho một máy.

### Cảnh báo chủ động

Qua `ntfy.sh` (miễn phí, không cần tài khoản, đẩy bằng một lệnh `curl`). **Đúng bốn điều kiện**: nguồn chết, đĩa đầy, pipeline hỏng 2 lần liên tiếp, hết quota LLM. Báo nhiều hơn thì người dùng sẽ tắt thông báo và mất luôn tác dụng.

### Vòng phản hồi của con người

Nút **"tin này sai"** ghi `story_id` đang phát vào bảng `feedback`. Cuối tuần xem lại rồi chỉnh `pronounce.json`, hạng nguồn, hoặc ngưỡng gom cụm. Đây là cơ chế duy nhất khiến hệ thống tốt lên theo thời gian.

### Kiểm thử

| Thành phần | Cách kiểm tra | Cần mạng |
|---|---|---|
| `cluster.py`, `score.py` | Hàm thuần: bộ 200 bài cố định trong repo → so với kết quả kỳ vọng | Không |
| `eval_cluster.py` | `goldset.json` 50 cặp gán tay → precision/recall/F1 theo ngưỡng | Không |
| `write.py` | Bộ cụm tin mẫu → so cấu trúc kịch bản, ngân sách từ, ràng buộc chọn tin | Không |
| `speak.py` | Kịch bản mẫu + cache TTS mồi sẵn → đúng số đoạn, ghép thành công, thời lượng khớp | Không |
| `radio.py` | Cờ `--dry-run` in playlist thay vì phát; giả lập đồng hồ và trạng thái DB | Không |
| `fetch.py` | Bản ghi HTTP lưu sẵn cho test; chạy thật chỉ khi kiểm tra thủ công | Có (chỉ khi chạy thật) |

Đây là lý do `fetch.py` được tách riêng: phần duy nhất cần mạng cũng là phần duy nhất khó kiểm thử.

---

## 13. Bản quyền

Hệ thống đọc **tóm tắt có dẫn nguồn**, **không đọc toàn văn bài báo** — ranh giới này phải giữ. Dùng trong nhà thì không vấn đề gì, nhưng vì thế **Icecast chỉ mở trong LAN, không port-forward cổng 8000 ra Internet**.

---

## 14. Thứ tự triển khai

| Chặng | Làm gì | Kết quả kiểm chứng được |
|---|---|---|
| **1** | `fetch.py` + SQLite + `sources.json` | Chạy 2 ngày, đếm bài thật theo nguồn → **hiệu chỉnh toàn bộ §10 bằng số thật trước khi mua máy/chọn đĩa** |
| **2** ⭐ | `cluster.py`, `score.py`, `eval_cluster.py` + `goldset.json` | In bảng **top 20 cụm nóng** trên terminal |
| **3** | `write.py` thuần template, chưa LLM | File `.md` đọc bằng mắt, duyệt và chỉnh cấu trúc |
| **4** | `speak.py` + `radio.py` + mpv ra loa | **Lần đầu nghe được tiếng** |
| **5** | LLM dịch/viết lại, catch-up, systemd, Icecast, `prune.py`, `health`, `control.py` | Hệ thống đầy đủ |

**Phạm vi của kế hoạch triển khai đầu tiên: chỉ chặng 1 và 2.** Đó là tới cổng quyết định — lập kế hoạch cho chặng 3–5 trước khi biết bảng cụm nóng có đạt hay không là lập kế hoạch cho một hệ thống có thể sẽ phải sửa lại từ gốc. Mỗi chặng sau nhận kế hoạch riêng.

⭐ **Chặng 2 là cổng quyết định của cả dự án.** Nếu bảng top 20 cụm nóng nhìn không giống danh sách tin đáng đọc thì mọi thứ phía sau vô nghĩa — và điều đó lộ ra khi chưa động đến một dòng nào về audio. **Không vượt qua chặng 2 khi bảng đó chưa đạt.**

---

## 15. Cố ý không làm

Ghi rõ để không phải tranh luận lại: không giao diện quản trị web (chỉ 4 nút + `status.html` tĩnh), không Docker, không Prometheus/Grafana, không CSDL nào ngoài SQLite, không LLM chạy local, không tương tác bằng giọng nói, không tài khoản/đa người dùng, không app điện thoại, không lưu toàn văn bài báo, không phát hiện burst ở bản đầu, không embedding ở bản đầu.

Mỗi thứ trong danh sách đều hấp dẫn, và đều làm chậm ngày đầu tiên nghe được tiếng.

---

## 16. Rủi ro đã biết

| Rủi ro | Mức | Ứng phó |
|---|---|---|
| Ngưỡng gom cụm sai → bản tin đọc trùng hoặc xé lẻ sự kiện | Cao | `eval_cluster.py` + `goldset.json` bắt buộc ở chặng 2 |
| `edge-tts` là endpoint không chính thức, có thể đổi hoặc bị chặn | Trung bình | Cô lập sau một giao diện `synthesize(text, voice) -> bytes`; đường lui là Piper TTS chạy local (chất lượng thấp hơn) |
| Hết quota LLM free tier | Trung bình | Bộ đếm quota + hạ cấp về template; `llm_ratio` giám sát |
| RSS không phủ hết khoảng trống khi máy tắt lâu | Trung bình | Backfill từ trang chuyên mục + Google News RSS; **lời dẫn nói đúng phạm vi, không ngụ ý đầy đủ** |
| Ghép ALSA loopback + Icecast khó dựng | Thấp | Đường lui: bỏ Icecast, chỉ giữ loa |
| Sản lượng bài thật khác xa ước tính | Thấp | Chặng 1 đo trước khi cam kết phần cứng |

---

## 17. Câu hỏi còn mở

1. **Nhà cung cấp LLM cụ thể** (Gemini free tier hay lựa chọn khác) — chốt ở chặng 5, sau khi biết khối lượng gọi thật.
2. **Danh sách nguồn cuối cùng** trong `sources.json` — dựng ở chặng 1, tinh chỉnh bằng số liệu thật.
3. **Nhạc nền** — người dùng cung cấp; cần chuyển sẵn về 24 kHz / 48 kbps / mono và chuẩn hoá EBU R128 lúc cài đặt.
