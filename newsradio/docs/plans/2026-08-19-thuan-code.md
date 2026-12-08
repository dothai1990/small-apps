# Bản thuần code, đóng gói để tích hợp nơi khác

## Vì sao cần

Tắt LLM thì pipeline vẫn chạy (0,2 giây thay vì 5–6 phút) nhưng mất sạch khâu
chuẩn hoá cho TTS: đo trên bản tin 18/8 có 37/72 dòng chứa số hoặc ký hiệu đọc
sai (`3.350 tỷ`, `17/8`, `13`, `%`) và 35 từ nước ngoài/viết tắt. Toàn bộ khâu
này hiện chỉ tồn tại dưới dạng prompt gửi Codex.

## Việc

1. `speak.py` — bộ chuẩn hoá thuần code, không mạng, không LLM:
   số, ngày, giờ, tỷ số, đơn vị, tiền, viết tắt, tên viết tắt người Việt,
   biển số/mã hồ sơ. Tên riêng nước ngoài tra từ điển kèm sẵn; không có trong
   từ điển thì để nguyên chứ không đoán.
2. Nối vào `write.run` làm lượt CUỐI, chạy **luôn luôn** — kể cả khi có LLM.
   LLM chỉ còn phải lo tên riêng nước ngoài, nên gửi ít token hơn hẳn.
3. Gói lại: `pyproject.toml`, một API công khai gọn, README tích hợp.

## Ranh giới thành thật

Code làm được: mọi thứ có luật (số, ngày, giờ, đơn vị, ký hiệu).
Code KHÔNG làm được: đoán cách đọc một tên riêng lạ. "Ghalibaf" không có luật
nào suy ra được. Từ điển phủ tên hay gặp; ngoài đó thì để nguyên — TTS đọc sai
một tên còn hơn code bịa ra âm sai cho mọi tên.
