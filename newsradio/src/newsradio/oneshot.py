"""Một lệnh gọi làm tất cả: lọc trùng, chọn tin, biên tập, chuẩn hoá TTS.

Khác đường hai lượt (llmwrite + translit) ở chỗ gộp mọi việc vào một prompt.
Được: rẻ hơn một lệnh gọi, và LLM thấy toàn cảnh nên lọc trùng chính xác hơn.

MẤT: bộ kiểm tra chống bịa ở §7.4 không dùng được nữa. Nó đối chiếu con số và tên
riêng trong bản viết lại với dữ liệu gốc — mà ở đây đầu ra đã chuyển số thành chữ
và phiên âm hết tên riêng, nên không còn gì để đối chiếu. Xem `verify_shape()` để
biết chính xác những gì CÒN kiểm được.

Quy ước dòng: mỗi tin vào là MỘT dòng "n| <tiêu đề>. <chi tiết>". Tin bị loại thì
không có dòng ra; tin giữ lại giữ nguyên số n. Đây là cách hoá giải mâu thuẫn
giữa "lọc bỏ và gộp tin" với "không gộp, tách hoặc đảo dòng" trong cùng một yêu
cầu — lọc thể hiện bằng dòng vắng mặt, không bằng việc đánh số lại.
"""
import re

from . import llm

PROMPT = """Bạn là biên tập viên bản tin phát thanh tiếng Việt.

Dựa trên danh sách tin đã phát hôm qua, tin đã phát hôm nay và tin mới, hãy lọc bỏ \
các tin đã phát hoặc trùng cùng một sự kiện, gộp các bài báo nói về cùng sự kiện, sau \
đó chọn và biên tập các tin mới đáng phát sóng. Ưu tiên thông tin mới nhất, quan trọng \
và đa dạng; không tự suy diễn hoặc thêm thông tin không có trong nguồn.

QUAN TRỌNG: Toàn bộ nội dung đầu ra phải TTS-ready bằng tiếng Việt. Không chỉ phiên âm \
tên nước ngoài, mà phải chuyển toàn bộ văn bản thành dạng có thể đọc nguyên văn: tên \
người, địa danh, tiếng nước ngoài, thương hiệu, website, số, ngày tháng, giờ, tỷ số, \
đơn vị, viết tắt và mọi ký hiệu như 17/8, 7h20, 2-0, 500m², % đều phải chuyển thành \
cách đọc đầy đủ bằng chữ Việt. Không để lại bất kỳ chữ viết tắt, ký hiệu, URL hoặc cách \
viết nào khiến TTS phải tự suy đoán. Không dùng dấu gạch ngang để nối các âm tiết phiên âm.

Ngoại lệ: Tên viết tắt người Việt như N.M.Ph. hoặc B.T.H.N. đọc liền tên chữ cái, không \
đọc dấu chấm, ví dụ N.M.Ph. thành en mờ phờ. Sau khi đã giới thiệu đầy đủ trong cùng một \
tin, các lần sau dùng cách gọi tự nhiên như người này, nạn nhân, ông ấy, bà ấy thay vì lặp lại.

Biển số xe, mã hồ sơ, số hiệu văn bản, mã căn hộ, mã lô đất và các chuỗi ký tự không cần \
thiết với người nghe: bỏ khỏi lời đọc và viết lại câu cho trọn nghĩa.

Giữ nguyên nội dung, sự kiện và ý nghĩa; chỉ biên tập cho ngắn gọn, tự nhiên và dễ nghe. \
Không được để bất kỳ phần nào của output ở dạng chưa xử lý TTS.

Đầu ra: Mỗi dòng giữ nguyên số thứ tự dạng "12| ". Không gộp, tách hoặc đảo dòng. Tin nào \
bị loại vì đã phát hoặc trùng thì BỎ HẲN dòng đó, không trả về số thứ tự của nó. Mỗi tin \
giữ lại viết {n_sent} câu, mỗi câu 12 đến 20 từ. Chỉ trả về nội dung cần đọc, không giải \
thích, không chú thích, không Markdown, không URL.

Đã phát hôm qua:
{yesterday}
Đã phát hôm nay:
{today}
Tin mới:
{fresh}"""


def build_prompt(stories: list, yesterday: list, today: list,
                 n_sent: int = 3) -> tuple:
    """Trả (prompt, {số thứ tự: story_id}).

    stories: [{'id', 'title', 'facts'}] — 'facts' là các câu nguyên văn từ bài báo.
    """
    nl = chr(10)
    mapping, lines = {}, []
    for n, st in enumerate(stories, 1):
        mapping[n] = st["id"]
        body = " ".join(st.get("facts") or []).strip()
        lines.append("{}| {}. {}".format(n, st["title"].rstrip(". "), body))

    def listing(titles):
        return nl.join("- " + t for t in titles) if titles else "(không có)"

    return PROMPT.format(n_sent=n_sent, yesterday=listing(yesterday),
                         today=listing(today), fresh=nl.join(lines)), mapping


_LINE = re.compile(r"^\s*(\d+)\s*\|\s*(.*)$")


def parse(reply: str) -> dict:
    """{số thứ tự: văn bản}. Dòng nào LLM bỏ thì không có mặt — đó là tin bị loại."""
    out = {}
    for raw in (reply or "").splitlines():
        m = _LINE.match(raw)
        if m and m.group(2).strip():
            out[int(m.group(1))] = m.group(2).strip()
    return out


# Còn ký hiệu nào phải suy đoán thì prompt chưa được tuân thủ.
_UNREADABLE = re.compile(r"[\d%°²³/@&+±×÷~]|\b(km|kg|mm|cm|ha|m2|kwh|gb|tb)\b",
                         re.IGNORECASE)


def verify_shape(n: int, text: str, mapping: dict) -> tuple:
    """Những gì CÒN kiểm được khi gộp một lượt.

    Không kiểm được: số liệu có đúng không (đã thành chữ), tên riêng có thật không
    (đã phiên âm). Bộ chống bịa ở §7.4 mất tác dụng hoàn toàn ở chế độ này.

    Kiểm được: số thứ tự có thuộc danh sách gửi đi không (LLM bịa ra một tin
    không tồn tại thì bắt được), và đầu ra đã sạch ký hiệu chưa.
    """
    if n not in mapping:
        return False, "số thứ tự không có trong danh sách gửi đi"
    if len(text) < 20:
        return False, "quá ngắn, nhiều khả năng là lỗi định dạng"
    return True, ""


def run(stories: list, yesterday: list, today: list, n_sent: int = 3,
        cfg: dict | None = None) -> dict:
    """Trả {'texts': {story_id: văn bản}, 'dropped': [story_id], 'stats': {...}}."""
    stats = {"asked": 0, "returned": 0, "kept": 0, "dropped": 0, "residual": 0,
             "rejected": [], "tokens": 0, "error": None}
    if not stories or not llm.is_enabled(cfg or llm.config()):
        return {"texts": {}, "dropped": [], "stats": stats}

    prompt, mapping = build_prompt(stories, yesterday, today, n_sent)
    stats["asked"] = len(mapping)
    try:
        raw, meta = llm.complete_ex(prompt, cfg)
    except llm.LLMQuotaExhausted:
        raise
    except llm.LLMUnavailable as exc:
        stats["error"] = str(exc)[:200]
        return {"texts": {}, "dropped": [], "stats": stats}

    stats["tokens"] = meta.get("tokens", 0)
    got = parse(raw or "")
    stats["returned"] = len(got)

    texts = {}
    for n, text in got.items():
        ok, why = verify_shape(n, text, mapping)
        if not ok:
            stats["rejected"].append({"n": n, "why": why})
            continue
        texts[mapping[n]] = text
        if _UNREADABLE.search(text):
            stats["residual"] += 1

    dropped = [sid for n, sid in mapping.items() if n not in got]
    stats["kept"] = len(texts)
    stats["dropped"] = len(dropped)
    return {"texts": texts, "dropped": dropped, "stats": stats}
