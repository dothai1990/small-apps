"""Phiên âm và LÀM MƯỢT câu — lượt CUỐI trên kịch bản đã hoàn chỉnh.

Vì sao tách riêng thay vì gộp vào lượt viết lại: bộ kiểm tra chống bịa ở §7.4 đòi
mọi tên riêng trong bản LLM phải có trong dữ liệu gốc. Phiên âm "Arsenal" thành
"Ác xơ nal" thì tên đó thành "lạ" và cả tin bị loại. Chạy sau khi đã kiểm chứng
xong thì không còn xung đột.

Chỉ gửi những dòng THẬT SỰ có chữ nước ngoài, không gửi cả kịch bản: một bản tin
2.150 từ mà gửi hết thì tốn thêm gần bằng cả lượt viết lại.

Lượt này cũng làm mượt câu, vì nó là chỗ DUY NHẤT thấy cả kịch bản theo đúng thứ
tự sẽ đọc — lượt biên tập chỉ thấy từng tin rời. Nhưng chỉ mượt được TRONG từng
dòng: cơ chế ghép lại đòi số dòng không đổi, nên không gộp hay tách câu được.

Đánh đổi phải biết: bộ chống bịa ở §7.4 đã chạy xong ở lượt trước, nên nội dung
sửa ở đây không còn được kiểm chứng lại. Chốt chặn còn lại là hai phép thử máy móc:
không được thêm con số mới, và không được phình quá _PHINH_TOI_DA lần.

Hỏng thì giữ nguyên kịch bản cũ — chưa phiên âm vẫn đọc được, mất cấu trúc thì không.
"""
import re

from . import llm, speak

PROMPT = """Tôi không đọc được tiếng nước ngoài. Hãy chuyển toàn bộ văn bản thành phiên bản TTS-ready bằng chữ Việt, để chỉ cần đọc đúng nguyên văn là được. Phiên âm toàn bộ tên riêng, tiếng nước ngoài, thương hiệu, website; chuyển toàn bộ số, ngày tháng, giờ, tỷ số, đơn vị, viết tắt và các ký hiệu như 17/8, 7h20, 2-0, 500m², %... thành cách đọc đầy đủ bằng chữ Việt. Không dùng dấu gạch ngang để nối âm tiết. Không để lại bất kỳ dạng viết tắt, ký hiệu hoặc cách viết nào cần suy đoán khi đọc. Giữ nguyên nội dung và ý nghĩa. Đầu ra chỉ chứa văn bản cần đọc, không giải thích, không chú thích, không Markdown và không URL.

BẮT BUỘC về âm tiết: mỗi âm tiết viết ra phải là âm tiết tiếng Việt đọc được — một phụ âm đầu hợp lệ, rồi nguyên âm, rồi phụ âm cuối hợp lệ. Tiếng Việt KHÔNG có tổ hợp phụ âm đầu: tuyệt đối không viết "xki", "xcơ", "crai", "xtin", "đrít", "br", "st", "tr" kiểu nước ngoài. Gặp tổ hợp như vậy thì chèn nguyên âm đệm "ơ" hoặc "ờ" để tách ra: Zelensky thành "Dê len xơ ki", Moscow thành "Mát xơ cơ va", Ukraine thành "U cờ rai na". Thà thêm một âm tiết còn hơn để lại cụm không đọc được.

Hai trường hợp riêng:
- Tên viết tắt của người Việt (N.M.Ph., B.T.H.N.) đọc LIỀN các chữ cái, TUYỆT ĐỐI không đọc dấu chấm: "N.M.Ph." thành "en mờ phờ". Những lần nhắc lại sau trong cùng tin thì gọi ngắn tự nhiên như "người này", "nạn nhân", "ông ấy" thay vì lặp lại cụm chữ cái.
- Biển số xe, mã hồ sơ, số hiệu văn bản, mã căn hộ, mã lô đất: BỎ HẲN khỏi câu, viết lại câu cho trọn nghĩa mà không cần chúng. Người nghe radio không ghi lại được dãy ký tự, đọc ra chỉ làm câu dài và khó theo.

LÀM MƯỢT CÂU (quan trọng, để TTS không đọc nghe như máy):
- Đây là văn NÓI cho radio. Người nghe không có màn hình, không xem lại được.
- Sửa những câu cụt, khô, xếp cạnh nhau rời rạc thành câu chảy tự nhiên: đổi trật tự cho thuận miệng, thay từ khô cứng của văn viết bằng cách nói thường ngày, bỏ chữ thừa, thêm liên từ hoặc trạng ngữ ngắn ở đầu câu nếu nhờ đó câu nối vào câu trước mượt hơn.
- Tránh lối liệt kê đơn điệu: nhiều câu liền nhau cùng một khuôn ("Chủ ngữ + động từ + số liệu") nghe như đọc bảng biểu. Đổi cách mở đầu cho khác nhau.
- TUYỆT ĐỐI không thêm sự việc, con số, tên riêng, nhận định hay bình luận nào không có trong câu gốc. Chỉ được đổi CÁCH NÓI, không đổi NỘI DUNG.
- Không kéo dài câu ra cho hoa mỹ. Câu gốc ngắn thì bản mới cũng phải ngắn.
- Dòng chỉ có tên chuyên mục ("Tin trong nước.", "Và một số tin ngắn.") thì giữ nguyên, không việt vị thêm chữ.

Cách trả về (bắt buộc, để tôi ghép lại đúng chỗ):
- Mỗi dòng vào có số thứ tự dạng "12| ". Trả về ĐÚNG số dòng đó, giữ nguyên số thứ tự.
- Không gộp, không tách, không đảo thứ tự dòng.

CÁC DÒNG CẦN XỬ LÝ:

{lines}"""

# Ký tự có dấu tiếng Việt: từ nào có dấu thì gần như chắc chắn là từ Việt.
_VN_MARK = re.compile(r"[ăâêôơưđáàảãạắằẳẵặấầẩẫậéèẻẽẹếềểễệíìỉĩị"
                      r"óòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ]", re.IGNORECASE)
# Tách từ theo UNICODE, không phải ASCII: dùng [A-Za-z]... thì "Nghệ" bị cắt thành
# "Ngh" — không dấu, viết hoa — và bị nhận là tên nước ngoài. Mọi câu tiếng Việt
# đều thành ứng viên phiên âm.
_WORD = re.compile(r"[^\W\d_][\w.\-]*", re.UNICODE)
_NUM = re.compile(r"\d[\d.,]*")


# Đơn vị PHẢI có ranh giới từ: thiếu \b thì 'ha' khớp trong 'hai', 'cha', 'nhà'.
_UNREADABLE = re.compile(r"[\d%°²³/@&+±×÷~]|\b(km|kg|mm|cm|ha|m2|kwh|gb|tb)\b",
                         re.IGNORECASE)


def needs_translit(text: str) -> bool:
    """Dòng cần chuẩn hoá trước khi đưa cho TTS.

    Hai loại: chữ nước ngoài (tên riêng, thương hiệu, tên miền, viết tắt), và
    thứ đọc lên phải suy đoán (17/8, 7h20, 2-0, 500m², %, 144,8).

    Bỏ qua từ có dấu tiếng Việt: "Hà Nội", "Nguyễn", "Tô Lâm" không cần đổi.
    """
    if _UNREADABLE.search(text or ""):
        return True
    for w in _WORD.findall(text or ""):
        if _VN_MARK.search(w) or len(w) < 3:
            continue
        if (w.isupper() or "." in w or "-" in w
                or re.search(r"[fjwzFJWZ]", w)
                or (w[0].isupper() and w[1:].islower())):
            return True
    return False


def build_prompt(numbered: list) -> str:
    body = "\n".join(f"{i}| {t}" for i, t in numbered)
    return PROMPT.format(lines=body)


# Tỷ lệ dài ra tối đa của một dòng sau khi phiên âm và làm mượt.
_PHINH_TOI_DA = 2.5

_LINE = re.compile(r"^\s*(\d+)\s*\|\s*(.*)$")
_VOICE_LINE = re.compile(r"^(\[VOICE:\s*\w+\]\s*)(.*?)(\s*<!--.*?-->)?$")


def parse(reply: str) -> dict:
    out = {}
    for raw in (reply or "").splitlines():
        m = _LINE.match(raw)
        if m and m.group(2).strip():
            out[int(m.group(1))] = m.group(2).strip()
    return out


def _same_numbers(before: str, after: str) -> bool:
    """Phiên âm được phép BỎ số (đọc thành chữ) nhưng không được THÊM số mới."""
    src = {re.sub(r"[.,]", "", n) for n in _NUM.findall(before)}
    return all(re.sub(r"[.,]", "", n) in src for n in _NUM.findall(after))


def apply(script: str, cfg: dict | None = None) -> tuple:
    """Trả (kịch bản mới, thống kê). Không bao giờ ném.

    Chỉ thay những dòng qua được kiểm tra; dòng nào đáng ngờ thì giữ bản gốc.
    """
    stats = {"candidates": 0, "changed": 0, "rejected": 0, "tokens": 0,
             "residual": 0, "kho_doc": 0, "phinh": 0, "error": None}
    lines = script.splitlines()

    # Bóc lời ra TRƯỚC khi xét: nhãn "[VOICE: nu]" có chữ VOICE viết hoa, xét cả
    # dòng thì dòng nào cũng bị coi là có chữ nước ngoài.
    payload, meta = [], {}
    for i, ln in enumerate(lines):
        if not ln.startswith("[VOICE"):
            continue
        m = _VOICE_LINE.match(ln)
        if not m or not needs_translit(m.group(2)):
            continue
        n = len(payload) + 1
        meta[n] = (i, m.group(1), m.group(3) or "")
        payload.append((n, m.group(2)))

    stats["candidates"] = len(payload)
    if not payload or not llm.is_enabled(cfg or llm.config()):
        return script, stats

    try:
        raw, info = llm.complete_ex(build_prompt(payload), cfg)
    except llm.LLMQuotaExhausted:
        raise
    except llm.LLMUnavailable as exc:
        stats["error"] = str(exc)[:200]
        return script, stats

    stats["tokens"] = info.get("tokens", 0)
    got = parse(raw or "")
    for n, original in payload:
        new = got.get(n)
        if not new or new == original:
            continue
        if not _same_numbers(original, new):
            stats["rejected"] += 1
            continue
        # Cho phép làm mượt, nhưng không cho phép viết thêm. Đọc số thành chữ đã
        # làm câu dài ra đáng kể ("25%" -> "hai mươi lăm phần trăm"), nên ngưỡng
        # phải rộng; vượt hẳn ngưỡng đó là dấu hiệu model tự thêm nội dung.
        if len(new) > len(original) * _PHINH_TOI_DA + 40:
            stats["phinh"] += 1
            continue
        i, prefix, tail = meta[n]
        lines[i] = f"{prefix}{new}{tail}"
        stats["changed"] += 1
        # Prompt đòi KHÔNG còn ký hiệu nào phải suy đoán. Còn thì đếm lại để
        # biết mức tuân thủ, nhưng vẫn giữ — vẫn hơn bản chưa xử lý.
        if _UNREADABLE.search(new):
            stats["residual"] += 1
        # Âm tiết không có trong tiếng Việt ("xki", "xcơ") làm TTS vấp. Đếm chứ
        # KHÔNG loại: giữ bản gốc thì vẫn còn nguyên tên nước ngoài, không hơn.
        if speak.unreadable_syllables(new):
            stats["kho_doc"] += 1
    return "\n".join(lines) + "\n", stats
