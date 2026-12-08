# Nhúng newsradio vào dự án khác

Bản thuần code: **không LLM, không API key, không thư viện ngoài**. Toàn bộ chạy
bằng thư viện chuẩn Python 3.10+. Mạng chỉ dùng để tải RSS.

## Cài

```bash
pip install /đường/dẫn/newsradio        # hoặc: pip install -e .
```

Không kéo theo dependency nào. Cấu hình mặc định (nguồn tin, chuyên mục, trọng số,
stopwords) nằm sẵn trong gói, cài xong là chạy.

## Dùng

```python
from newsradio import api

with api.Radio(home="/var/lib/myapp/radio") as radio:
    radio.fetch()                  # quét RSS, gán chuyên mục, gom cụm, chấm điểm
    ban_tin = radio.compose()      # soạn kịch bản
    print(ban_tin["text"])
```

Hoặc một dòng:

```python
from newsradio import api
print(api.make_bulletin(home="/var/lib/myapp/radio"))
```

`home` quyết định chỗ đặt SQLite, cache và file kịch bản. **Luôn đặt nó** khi cài
bằng pip — bỏ trống thì dữ liệu rơi vào `site-packages`.

## Kịch bản trả ra

```
[MUSIC: sting-open]
[VOICE: nu] Bản tin thời sự lúc tám giờ mười lăm phút sáng, thứ Tư ngày mười chín tháng tám.
[PAUSE: 400]
[VOICE: nam] Hà Nội kích hoạt kịch bản ứng phó cao nhất trước mưa lớn.  <!-- story:41 src:https://... -->
```

- `[VOICE: nu|nam]` — giọng đọc dòng đó
- `[PAUSE: <mili giây>]` — khoảng nghỉ
- `[MUSIC: <tên>]` — chỗ chèn nhạc hiệu
- `<!-- story:.. src:.. -->` — truy vết nguồn, **không đọc lên**

Đưa vào TTS thì bỏ nhãn và chú thích, giữ phần lời.

## Chỉ cần bộ chuẩn hoá TTS

Dùng lại được độc lập cho bất kỳ văn bản tiếng Việt nào:

```python
from newsradio import api
api.normalize_for_tts("Sáng 17/8, giá tăng 25% lên 3.350 tỷ đồng.")
# 'Sáng mười bảy tháng tám, giá tăng hai mươi lăm phần trăm lên ba nghìn ba trăm năm mươi tỷ đồng.'
```

Xử lý: số (kể cả `3.350` là ba nghìn ba trăm năm mươi, không phải ba phẩy ba lăm),
thập phân, ngày, giờ, tỷ số, khoảng, đơn vị, phần trăm, viết tắt, tên viết tắt
người Việt, biển số và số hiệu văn bản (bỏ hẳn), URL và Markdown (bỏ).

**Cái nó không làm:** đoán cách đọc một tên riêng lạ. Tên hay gặp nằm trong
`speak.FOREIGN`; ngoài đó để nguyên. Đây là chủ ý — bịa âm cho mọi tên tệ hơn
nhiều so với đọc sai một tên. Thêm tên riêng của bạn bằng cách cập nhật
`speak.FOREIGN` / `speak.ACRONYM`.

## Đổi cấu hình

Tạo thư mục `config/` cạnh `home` rồi chép các file từ `newsradio/defaults/` ra
và sửa. Có `config/` ở ngoài thì gói dùng bản ngoài; không có thì dùng bản đi kèm.

- `sources.json` — danh sách RSS
- `sections.json` — luật gán chuyên mục
- `config.json` — độ dài bản tin, trọng số chấm điểm nóng, khoảng nghỉ, giọng đọc

## Bật LLM (không bắt buộc)

`api.Radio(use_llm=True)` cộng với mục `llm` trong `config.json`. LLM chỉ là lớp
nâng chất: hỏng, tắt hay hết quota thì bản tin vẫn ra bằng template, và lượt chuẩn
hoá TTS thuần code vẫn chạy sau cùng nên không con số nào lọt tới TTS.

## Lệnh dòng lệnh

```bash
newsradio-fetch     # quét nguồn tin
newsradio-write     # soạn bản tin
newsradio-ui        # giao diện web kèm TTS
```
