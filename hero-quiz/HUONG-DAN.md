# ⚔️ Đại Chiến Đố Vui — Hướng dẫn chơi

Trò đố vui cả nhà cùng chơi trên **một màn hình**, 2–4 người, chuyền tay nhau.
Trẻ em làm **Anh Hùng Nhí**, người lớn làm **Trùm Phản Diện**. Mỗi người nhận câu hỏi
**đúng trình độ của mình** (bé 7 tuổi nhận câu cho bé 7 tuổi, người lớn nhận câu khó thật sự),
nên bé hoàn toàn có thể thắng bố mẹ!

Câu hỏi do AI soạn mới mỗi lần, được một "chuyên gia" AI khác kiểm tra lại, và
**gần như không bao giờ lặp lại** giữa các ván.

## Bắt đầu

1. Bấm đúp **`play.bat`**. Một cửa sổ đen hiện ra (đừng tắt nó), trình duyệt tự mở trang trò chơi.
   Nếu không tự mở, vào `http://localhost:8347`.
2. Mỗi người: nhập **tên**, chọn **Trẻ em** (và chọn **tuổi** 6–15) hoặc **Người lớn**.
3. Mỗi người có một **nhân vật** (ví dụ "⚡ Siêu Nhân Sấm Sét · Bé Na", "🦹 Chúa Tể Bóng Đêm · Bố").
   Máy chọn sẵn ngẫu nhiên; bấm **🎲 Ngẫu nhiên** để đổi, hoặc **Chọn nhân vật** để tự chọn.
   Hai người không trùng nhân vật.
4. Bấm **🚀 Bắt đầu!**

Mẹo: trong lúc cả nhà nhập tên, máy đã bắt đầu soạn câu hỏi. Dòng chữ dưới nút Bắt đầu cho biết
đã có bao nhiêu câu soạn sẵn. Chờ thêm chút là vào chơi sẽ nhanh hơn.

## Luật chơi

- **Mỗi lượt**, người chơi chọn mức **trước khi xem câu hỏi**:
  **Dễ = 1 điểm · Vừa = 2 điểm · Khó = 3 điểm.** Khó hay dễ là tính theo trình độ của chính bạn
  (câu "Dễ" của người lớn vẫn khó!).
- Trả lời **đúng** được điểm, trả lời **sai** được 0 điểm.
- Có câu **trắc nghiệm** (bấm chọn A/B/C/D) và câu **tự gõ** đáp án. Câu tự gõ có **trọng tài AI**
  chấm: viết không dấu, sai chính tả nhẹ, viết tắt, tên gọi khác đều được hiểu
  (ví dụ "CO2", "khí cacbonic", "xê ô 2" đều đúng). Nhưng sai kiến thức thì vẫn là sai.
- Không biết thì bấm **🏳️ Chịu thua**.

### Sức mạnh nhân đôi (mỗi người 1 lần mỗi ván)

- Trẻ em có **⭐ Ngôi Sao Anh Hùng**, người lớn có **🔥 Lời Nguyền Nhân Đôi**.
- Bật nó **trước khi chọn mức**. Trả lời đúng: **được gấp đôi điểm** (câu 3 điểm → +6). Trả lời sai: **bị trừ đúng số điểm của câu** (câu 3 điểm → −3), không phải gấp đôi.
  Điểm có thể bị **âm** (hiện màu đỏ).
- Lỡ bật mà câu hỏi chưa hiện ra thì bấm "Chọn lại mức", sức mạnh vẫn còn nguyên.

### Cột điểm và nhân vật 3D

- Điểm của mỗi người là một **cột nước dâng dần lên đích** (vạch "🎯 ĐÍCH 12" trên đỉnh). Được điểm
  là cột dâng lên kèm pháo hoa và chữ **+3** bay lên; con số nhỏ trên cột là điểm chính xác.
- Chạm đỉnh là cột **phát sáng "🏁 CHẠM ĐÍCH!"** — nhưng vẫn chơi nốt vòng đó như luật ở dưới nhé.
- Bị điểm **âm** (do nhân đôi phản đòn): đáy cột **nứt đỏ** kèm rung màn hình — nhìn là biết ngay ai vừa "thua đau".
- Mỗi người có một **nhân vật 3D** đứng cạnh cột điểm: biết suy nghĩ khi đến lượt, nhảy múa khi ghi điểm,
  ủ rũ khi sai, run rẩy khi đối thủ sắp về đích, và quẩy tưng bừng khi thắng. Phản diện thì cười đắc thắng
  và giậm chân tức giận đúng kiểu phản diện 😈.
- Trên điện thoại / cửa sổ hẹp, cột điểm chuyển thành **thanh ngang gọn** và nhân vật 3D tạm ẩn cho nhẹ máy.
  Máy không chạy được 3D thì nhân vật hiện lại bằng emoji như cũ — trò chơi vẫn chạy bình thường.

### Ai thắng?

- Một **vòng** là mỗi người trả lời một câu.
- Khi có người đạt **12 điểm**, cả nhà **chơi nốt vòng đó** (để ai cũng được số lượt bằng nhau),
  rồi người **cao điểm nhất** thắng.
- Tối đa **10 vòng**. Hết 10 vòng mà chưa ai đủ 12 điểm thì ai cao điểm nhất thắng.
- **Hòa điểm?** Những người đang hòa đấu thêm **loạt đấu phụ** cho đến khi có người hơn điểm.

## Nếu có trục trặc

- **"Bậc thầy câu đố đang soạn câu hỏi…"**: câu hỏi mới thường mất khoảng 5–10 giây, lúc đầu ván
  có thể lâu hơn. Nút mức nào ghi **⚡ có sẵn** là sẽ hiện ngay. Có thể bấm **↩ Chọn lại mức**.
- **Nút "Thử lại"** hiện ra khi AI tạm bận: bấm là được. Máy không bao giờ tự chấm bừa đúng hay sai.
- **"Mất kết nối với máy chủ"**: kiểm tra cửa sổ đen của `play.bat` còn mở không, rồi bấm đúp `play.bat` lại.
  Ván đang chơi được lưu, mở lại vẫn còn.
- Muốn bỏ ván: bấm **🏠 Ván mới** ở góc trên.

## Cần có trên máy

- Python 3 và công cụ **Claude Code** (lệnh `claude`) đã đăng nhập. Trò chơi dùng gói thuê bao Claude,
  không cần khóa API. Mỗi câu hỏi và mỗi lần chấm đều tốn một chút lượt dùng của gói.
- **Đóng cửa sổ đen = tắt trò chơi.**
