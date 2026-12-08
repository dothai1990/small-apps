"""Viết lại tin thành văn phát thanh bằng LLM. Xem DESIGN.md §7.3 và §7.4.

Nguyên tắc không đổi: LLM là lớp NÂNG CHẤT, không phải đường găng. Mỗi tin viết
lại được thì dùng bản LLM, tin nào không thì dùng template — bản tin luôn ra đúng
giờ dù LLM tắt, hỏng, hay hết quota.

Chống bịa bằng KIỂM TRA MÁY MÓC, không tin lời hứa trong prompt: mọi con số và
tên riêng trong văn bản LLM trả về phải có trong dữ liệu gốc của chính tin đó.
Không qua kiểm tra thì loại, rơi về template.
"""
import re
import unicodedata

from . import llm

# Phải đủ cho MỌI tin được đọc lên (khối chính + tin ngắn). Trần 12 cũ khiến
# 4 tin cuối khối chính và toàn bộ khối tin ngắn rơi về sapo thô.
# Cấu hình hiện tại cho tối đa 21 + 6 = 27 tin, nên trần 24 vẫn cắt mất tin:
# lượt chạy 19/8 có 25 tin sống sót mà chỉ 24 tin được gửi, tin thứ 25 âm thầm
# rơi về sapo. Để dư và kêu lên khi phải cắt.
MAX_STORIES = 32

DEDUP_PROMPT = """Bạn là biên tập viên bản tin phát thanh tiếng Việt.

Dưới đây là danh sách tin ĐÃ LÊN SÓNG và danh sách TIN ĐANG XÉT. Với mỗi tin
đang xét, xác định nó có nói về CÙNG MỘT SỰ VIỆC với bất kỳ tin nào đã lên sóng
hay không — dù tiêu đề khác, dù viết theo góc khác.

- TRÙNG: cùng một sự việc, không có tình tiết gì mới.
- KHÔNG trùng: diễn biến mới của sự việc cũ (thêm số liệu, thêm bước xử lý,
  thêm nhân vật, kết quả mới), hoặc là sự việc khác hẳn.
- Không chắc thì coi là KHÔNG trùng. Thà đưa lại một tin còn hơn bỏ mất tin mới.

Trả về ĐÚNG một dòng: các mã tin trùng, cách nhau bởi dấu phẩy.
Không tin nào trùng thì trả về đúng một chữ KHÔNG.
Không giải thích, không thêm bất cứ chữ nào khác.

{aired}TIN ĐANG XÉT:
{items}"""


PROMPT = """Bạn là biên tập viên bản tin phát thanh tiếng Việt.

Với MỖI tin dưới đây, viết lại thành 2 đến {n_sent} câu để phát thanh:
- Câu đầu nêu ý chính. Câu sau bổ sung chi tiết MỚI, chưa nói ở câu trước.
- Dữ liệu ít thì viết ÍT CÂU. Tuyệt đối không nhắc lại cùng một thông tin bằng
  cách diễn đạt khác để cho đủ số câu — thà hai câu còn hơn năm câu lặp.
- Mỗi câu 12 đến 20 từ. Văn nói, mạch lạc, người nghe không có màn hình.
- ĐƯỢC PHÉP viết lại hoàn toàn cho mượt: đổi trật tự, gộp hoặc tách câu, thay từ
  khô cứng của văn viết bằng cách nói tự nhiên, bỏ chữ thừa. Miễn là mọi sự việc,
  con số và tên riêng vẫn đúng như dữ liệu.
- CHỈ dùng thông tin trong phần dữ liệu của chính tin đó. Không thêm bối cảnh,
  không suy đoán, không bình luận.
- Phần dữ liệu có thể lẫn câu nói về MỘT SỰ VIỆC KHÁC (địa phương khác, nhân vật
  khác, vụ việc khác) do bài báo chèn tin liên quan. BỎ QUA hẳn những câu đó —
  chỉ viết về đúng sự việc trong tiêu đề.
- Giữ nguyên mọi con số và tên riêng, đúng như trong dữ liệu.
- Không nhắc tên báo, không viết "theo ...", không dùng dấu ngoặc hay gạch đầu dòng.

Trả về ĐÚNG định dạng sau, không thêm bất cứ chữ nào khác:
### <mã tin>
<các câu>

DỮ LIỆU:

{blocks}"""


def _aired_block(aired) -> str:
    """Khối liệt kê tin đã lên sóng. Nhận cả dạng list (hiểu là hôm nay) cho gọn."""
    nl = chr(10)
    if isinstance(aired, (list, tuple)):
        aired = {"HÔM NAY": list(aired)}
    out = ""
    for label, titles in (aired or {}).items():
        if not titles:
            continue
        out += ("ĐÃ PHÁT " + label + ":" + nl
                + nl.join("- " + t for t in titles) + nl + nl)
    return out


def build_dedup_prompt(stories: list, aired=None) -> str:
    """LƯỢT 1 — chỉ tiêu đề, không thân bài.

    Tách khỏi lượt biên tập vì thân bài đắt: gửi cả 27 tin kèm thân bài mất
    38 nghìn ký tự, trong đó phần lớn là tin sẽ bị loại vì trùng. Lọc bằng tiêu
    đề trước rồi mới bơm thân bài cho tin sống sót thì rẻ hơn hẳn, và còn tiết
    kiệm được cả những lượt tải thân bài không dùng đến.
    """
    nl = chr(10)
    items = nl.join(f"- {st['id']} | {st['title']}" for st in stories)
    return DEDUP_PROMPT.format(aired=_aired_block(aired), items=items)


_ID = re.compile(r"\d+")


def parse_dedup(reply: str, known: set | None = None) -> set:
    """Mã tin bị coi là trùng. Chỉ nhận mã CÓ TRONG danh sách đã hỏi —
    câu trả lời lan man kèm số lạ không được phép loại nhầm tin nào."""
    ids = {int(m) for m in _ID.findall(reply or "")}
    return ids & known if known is not None else ids

def build_prompt(stories: list, n_sent: int = 3) -> str:
    """LƯỢT 2 — biên tập. stories: [{'id', 'title', 'facts'}].

    Không còn khối lọc trùng: lượt 1 đã lọc xong, nhắc lại chỉ tốn chỗ và làm
    loãng chỉ dẫn biên tập.
    """
    nl = chr(10)
    blocks = []
    for st in stories:
        facts = " ".join(st.get("facts") or []).strip()
        blocks.append("### {}{}Tiêu đề: {}{}Chi tiết: {}".format(
            st["id"], nl, st["title"], nl, facts or "(không có)"))
    return PROMPT.format(n_sent=n_sent, blocks=(nl + nl).join(blocks))

_BLOCK = re.compile(r"^###\s*(\d+)\s*$", re.MULTILINE)


def parse_response(text: str) -> dict:
    """Tách '### <id>' thành {id: văn bản}. Bỏ qua mọi thứ trước khối đầu tiên."""
    out = {}
    marks = list(_BLOCK.finditer(text or ""))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = text[m.end():end].strip()
        if body:
            out[int(m.group(1))] = body
    return out


# ---------------------------------------------------------------- chống bịa

_NUM = re.compile(r"\d[\d.,]*")
# Từ mở đầu câu hay viết hoa mà không phải tên riêng — bỏ qua để đỡ báo động giả.
_SENTENCE_OPENERS = {
    "ngày", "sáng", "trưa", "chiều", "tối", "đêm", "hôm", "theo", "trong", "tại",
    "một", "hai", "ba", "các", "nhiều", "sau", "trước", "khi", "với", "về", "từ",
    "đến", "này", "đó", "và", "nhưng", "tuy", "vì", "do", "để", "cùng", "hiện",
    "vào", "trên", "dưới", "ông", "bà", "anh", "chị", "cơ", "công", "người",
}


def _norm_num(s: str) -> str:
    return re.sub(r"[.,]", "", s).rstrip("0").rstrip(".") or "0"


def _deaccent_lower(s: str) -> str:
    s = s.replace("Đ", "D").replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn").lower()


_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _capitalised_words(text: str) -> list:
    """Từ viết hoa GIỮA câu — đó mới là tên riêng.

    Không dùng char-class kiểu [A-ZĐ...Ạ-Ỹ]: dải Ạ-Ỹ trong Unicode lẫn 45 ký tự
    CHỮ THƯỜNG (ạ, ả, ị…), nên "lịch sử" từng bị đọc thành tên riêng "ịch" và
    loại oan 4 tin trong lượt chạy đầu. Dùng isupper() cho chắc.

    Từ đứng đầu câu bị bỏ qua: viết hoa ở đó là quy tắc chính tả, không phải
    tên riêng — "Đây", "Việc", "Địa phương" đều từng bị loại oan vì lẽ đó.
    """
    out = []
    for m in _WORD.finditer(text):
        w = m.group(0)
        if len(w) < 3 or not w[0].isupper():
            continue
        before = text[:m.start()].rstrip()
        if not before or before[-1] in ".!?…:":
            continue                          # đầu câu
        if w.lower() in _SENTENCE_OPENERS:
            continue
        out.append(w)
    return out


def verify(source_text: str, written: str) -> tuple:
    """(qua_hay_không, lý_do). Con số và tên riêng lạ là loại ngay."""
    src_nums = {_norm_num(n) for n in _NUM.findall(source_text)}
    for n in _NUM.findall(written):
        if _norm_num(n) not in src_nums:
            return False, f"số lạ: {n}"

    src = _deaccent_lower(source_text)
    for w in _capitalised_words(written):
        if _deaccent_lower(w) not in src:
            return False, f"tên riêng lạ: {w}"
    return True, ""


# ---------------------------------------------------------------- chạy

def _is_duplicate_marker(text: str) -> bool:
    """Thân tin chỉ có đúng chữ TRÙNG.

    So sánh sau khi bỏ dấu: chữ "Ù" trong file nguồn ở dạng tổ hợp còn chuỗi LLM
    trả về ở dạng dựng sẵn, regex khớp thẳng sẽ trượt.

    Đòi TOÀN BỘ thân là một chữ, không chỉ mở đầu: một tin viết lại bắt đầu bằng
    "Trung Quốc..." sẽ bị hiểu nhầm là trùng nếu chỉ xét phần đầu.
    """
    body = _deaccent_lower(text or "").strip().strip(".!:,;").strip()
    return body == "trung"


def dedup(stories: list, aired=None, cfg: dict | None = None) -> dict:
    """LƯỢT 1 — lọc trùng bằng tiêu đề. Trả {'duplicates': {id}, 'stats': {...}}.

    Hỏng thì trả rỗng: không lọc được thì cứ đưa tin lên, thà nghe lại một tin
    còn hơn im lặng bỏ mất tin mới. Riêng hết quota thì ném lên để người gọi ghi cờ.
    """
    stats = {"asked": len(stories), "duplicates": 0, "tokens": 0, "error": None}
    if not stories or not llm.is_enabled(cfg or llm.config()):
        return {"duplicates": set(), "stats": stats}
    if not any((aired or {}).values() if isinstance(aired, dict) else (aired or [])):
        return {"duplicates": set(), "stats": stats}   # chưa phát gì thì khỏi hỏi

    known = {st["id"] for st in stories}
    try:
        raw, meta = llm.complete_ex(build_dedup_prompt(stories, aired), cfg)
    except llm.LLMQuotaExhausted:
        raise
    except llm.LLMUnavailable as exc:
        stats["error"] = str(exc)[:200]
        return {"duplicates": set(), "stats": stats}

    stats["tokens"] = meta.get("tokens", 0)
    dups = parse_dedup(raw, known)
    # Loại sạch cả mẻ gần như chắc chắn là câu trả lời hỏng, không phải sự thật.
    # Vẫn tôn trọng kết quả (có ngày thật sự không có tin mới) nhưng phải kêu lên.
    if len(dups) == len(known) and len(known) > 3:
        print(f"  CẢNH BÁO: lượt lọc trùng loại HẾT {len(dups)} tin — "
              f"kiểm tra lại câu trả lời: {(raw or '').strip()[:80]}")
    stats["duplicates"] = len(dups)
    return {"duplicates": dups, "stats": stats}

def rewrite(stories: list, n_sent: int = 3, cfg: dict | None = None) -> dict:
    """Trả {'texts': {id: văn bản}, 'duplicates': {id}, 'stats': {...}}.

    Không bao giờ ném vì lỗi LLM thường: gọi hỏng thì trả rỗng và ghi lý do, phía
    gọi cứ dùng template. Riêng LLMQuotaExhausted thì ném lên để người gọi ghi cờ.
    """
    stats = {"asked": 0, "returned": 0, "kept": 0, "duplicates": 0, "rejected": [],
             "tokens": 0, "error": None}
    if not stories or not llm.is_enabled(cfg or llm.config()):
        return {"texts": {}, "duplicates": set(), "stats": stats}

    batch = stories[:MAX_STORIES]
    if len(stories) > MAX_STORIES:
        print(f"  CẢNH BÁO: {len(stories)} tin vượt trần {MAX_STORIES}, "
              f"{len(stories) - MAX_STORIES} tin cuối sẽ dùng sapo thô")
    stats["asked"] = len(batch)
    try:
        raw, meta = llm.complete_ex(build_prompt(batch, n_sent), cfg)
    except llm.LLMQuotaExhausted:
        raise
    except llm.LLMUnavailable as exc:
        stats["error"] = str(exc)[:200]
        return {"texts": {}, "duplicates": set(), "stats": stats}

    stats["tokens"] = meta.get("tokens", 0)
    parsed = parse_response(raw or "")
    stats["returned"] = len(parsed)

    by_id = {s["id"]: s for s in batch}
    kept, dups = {}, set()
    for sid, text in parsed.items():
        s = by_id.get(sid)
        if not s:
            stats["rejected"].append({"id": sid, "why": "mã tin không có trong yêu cầu"})
            continue
        if _is_duplicate_marker(text):
            # Lượt 1 đã lọc trùng rồi; đây chỉ là lưới an toàn phòng khi model
            # vẫn trả chữ TRÙNG — để lọt thì chữ đó thành nội dung tin đọc lên.
            dups.add(sid)
            continue
        source = s["title"] + " " + " ".join(s.get("facts") or [])
        ok, why = verify(source, text)
        if ok:
            kept[sid] = text
        else:
            stats["rejected"].append({"id": sid, "why": why})
    stats["kept"] = len(kept)
    stats["duplicates"] = len(dups)
    return {"texts": kept, "duplicates": dups, "stats": stats}
