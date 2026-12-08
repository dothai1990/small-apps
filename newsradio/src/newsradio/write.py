"""Soạn kịch bản bản tin. Xem DESIGN.md §7.

Hai đường soạn nội dung:
  LLM      llm_pass() gộp cả bản tin vào MỘT lệnh gọi, viết lại thành văn phát
           thanh. Mỗi tin qua được bộ kiểm tra chống bịa (§7.4) thì dùng bản này.
  template Sapo do chính toà soạn viết, ghép bằng khuôn. Là lưới đỡ cho mọi tin
           LLM không viết được, và cho cả lúc LLM tắt / hỏng / hết quota.

Bản tin luôn ra đúng giờ: LLM không bao giờ nằm trên đường găng (§3.1).

Chỉ đưa lên sóng bài tiếng Việt. Tin tiếng Anh phải chờ khâu dịch; đọc bản dịch
máy đáng ngờ hoặc chen tiếng Anh vào đều bị §7.5 cấm.
"""
import json
import re
import sys
import time
from datetime import timedelta

from . import console, extract, llm, llmwrite, speak, translit, vectors, vntime
from .clock import ISO_FMT, parse_iso, utcnow_iso
from .db import connect, get_state, migrate, set_state
from .paths import project_root
from .settings import load as load_settings
from .textnorm import load_stopwords, normalize
from .textnorm import split_sentences as _split_sentences

_SENT_SPLIT = re.compile(r"(?<=[.!?…])\s+")
# Dùng chung với extract.py — xem textnorm.split_sentences.
split_sentences = _split_sentences


# Sapo của nhiều báo mở đầu bằng nhãn toà soạn: '(Dân trí) - ', '(TTXVN) – '
_OUTLET_PREFIX = re.compile(r"^\(\s*[^)]{1,24}\s*\)\s*[-–—:]\s*")
_ENDS_SENTENCE = ("。", ".", "!", "?", "…")
# Nhãn định dạng và nhãn giật tít ở đầu tiêu đề: '[Video] ', '[Ảnh] ', 'NÓNG 14/8: '
_TITLE_BADGE = re.compile(r"^\s*(\[[^\]]{1,12}\]|NÓNG\s+\d{1,2}/\d{1,2}|TRỰC TIẾP|VIDEO)\s*[:\-–]?\s*",
                          re.IGNORECASE)
_SPACE_BEFORE_PUNCT = re.compile(r"\s+([,.;:!?])")
BRIEF_MARKER = "Và một số tin ngắn."
RECAP_MARKER = "Điểm lại những tin đã phát trong ngày."
NO_NEW_NOTICE = ("Tính đến giờ này chưa có tin mới so với bản tin trước. "
                 "Sau đây xin điểm lại những tin đã phát trong ngày.")

# Bản tin nào TÍNH LÀ ĐÃ PHÁT. Hai vế, theo đúng lựa chọn của người dùng:
#   - played_at khác NULL: đã thật sự bấm nghe.
#   - là bản mới nhất: bản đang hiện hành. Soạn bản mới nữa thì bản này bị
#     thay thế và rơi ra, nên soạn thử mười lần không nghe lần nào cũng chỉ
#     còn đúng một bản trong lịch sử.
# Không có luật này thì 8 lượt chạy thử ngày 18/8 biến thành 155 tiêu đề
# "đã phát hôm qua", làm prompt phình lên và lọc mất tin người nghe chưa nghe.
_AIRED_BULLETIN = ("(b.played_at IS NOT NULL"
                   " OR b.id = (SELECT MAX(id) FROM bulletin))")

# Câu nối giữa các tin. TTS đọc liền một mạch, không có khái niệm dòng trống, nên
# ranh giới giữa hai tin phải nghe thấy được: một khoảng lặng cộng một câu dẫn.
# Chọn theo việc tin kế có cùng nhóm chủ đề hay không — thông tin đã có sẵn từ
# group_by_topic, nên không cần AI để viết câu nối.
LINK_SAME = ("Cũng liên quan đến chuyện này, ", "Vẫn quanh sự việc này, ",
             "Cùng chủ đề, ")
LINK_NEXT = ("Tin tiếp theo. ", "Sang một tin khác. ", "Tiếp tục bản tin. ",
             "Một tin khác. ")
# Câu dẫn người đọc sang thứ chỉ nhìn mới thấy — radio không có màn hình.
_VISUAL_SENT = re.compile(
    r"(sau đây là|dưới đây là|xem (thêm |lại )?(video|clip|ảnh)|mời (quý vị |bạn )?xem"
    r"|xem chi tiết|ảnh dưới|chùm ảnh|loạt ảnh|infographic|đồ hoạ|đồ họa)", re.IGNORECASE)


def is_visual_story(title: str, markers) -> bool:
    """Bài mà bản thân hình ảnh LÀ nội dung — đọc lên thì không còn gì.

    Phân biệt với tin thật có kèm video: '[Video] Bố trí hành trình cho 240 hành
    khách' là tin bình thường, nhãn trong ngoặc chỉ báo có clip đính kèm và đã
    bị _TITLE_BADGE cắt. Còn 'Video: Tuyệt phẩm bay người đánh đầu' thì clip
    chính là bài — không có ngoặc, và bỏ nhãn đi thì chẳng còn tin nào.
    """
    # CHỈ bỏ nhãn trong ngoặc. _TITLE_BADGE cũng nuốt 'Video:' không ngoặc, mà
    # đó chính là dấu hiệu cần giữ để phân biệt hai loại bài.
    stripped = re.sub(r"^\s*\[[^\]]{1,14}\]\s*", "", title).lower().strip()
    return any(stripped.startswith(m) for m in markers)


def tidy(text: str) -> str:
    """Dọn rác gõ máy trong văn bản báo trước khi đưa cho TTS."""
    return _SPACE_BEFORE_PUNCT.sub(r"\g<1>", " ".join(text.split()))


def _clean_title(title: str) -> str:
    """Bỏ nhãn đầu tiêu đề và dấu chấm thừa; giữ nguyên tiêu đề kết bằng ? hoặc !.

    '[Video] TP Hồ Chí Minh...' mà đọc nguyên thì TTS phát ra chữ 'video' —
    nhãn định dạng dành cho mắt, không dành cho tai.
    """
    t = tidy(_TITLE_BADGE.sub("", title)).rstrip(" .")
    return t if t.endswith(("?", "!", "…")) else t + "."


# ---------------------------------------------------------------- chọn tin

def _eligible(con, cfg: dict, now_iso: str) -> list[dict]:
    """Cụm đủ điều kiện lên sóng: tiếng Việt, trong cửa sổ, chưa đọc gần đây."""
    window = load_settings()["cluster"]["process_window_hours"]
    floor = (parse_iso(now_iso) - timedelta(hours=window)).strftime(ISO_FMT)
    cooldown = (parse_iso(now_iso)
                - timedelta(hours=cfg["aired_cooldown_hours"])).strftime(ISO_FMT)

    day_start = vntime.start_of_vn_day(now_iso)
    # ĐÃ LÊN SÓNG HÔM NAY HOẶC HÔM QUA — tra nhật ký phát, không chỉ dựa vào mốc
    # hạ nhiệt. Hạ nhiệt 3 giờ chỉ chặn được trong buổi; sang hôm sau tin cũ ùa
    # về hết (đo ngày 19/8: 16 trong 27 tin đưa vào bản tin là tin đã phát 18/8).
    # Trước đây chỉ LLM bắt được bằng cách trả chữ TRÙNG, nên bản thuần code
    # phát lại nguyên xi tin hôm qua.
    lookback = cfg.get("aired_lookback_days", 2)
    aired_floor = (parse_iso(day_start)
                   - timedelta(days=lookback - 1)).strftime(ISO_FMT)
    aired_ids = {r["story_id"] for r in con.execute(
        "SELECT DISTINCT bs.story_id FROM bulletin_story bs"
        "  JOIN bulletin b ON b.id = bs.bulletin_id"
        " WHERE b.created_at >= ? AND " + _AIRED_BULLETIN, (aired_floor,))}
    rows = con.execute(
        "SELECT st.id, st.title, st.section, st.hotness, st.n_articles, st.n_domains,"
        "       st.last_seen_at, st.aired_at, st.aired_n_articles,"
        "       a.summary, a.url, a.published_at, a.lang, s.name AS source_name"
        "  FROM story st"
        "  JOIN article a ON a.id = st.rep_article_id"
        "  JOIN source s ON s.id = a.source_id"
        " WHERE st.last_seen_at >= ? AND st.hotness > 0"
        " ORDER BY st.hotness DESC", (floor,),
    ).fetchall()

    min_dom = cfg.get("min_domains", 2)
    out = []
    for r in rows:
        if r["lang"] != "vi":
            continue                              # chờ khâu dịch, xem docstring
        if is_visual_story(r["title"], cfg["visual_markers"]):
            continue                              # bài ảnh/video, không có gì để đọc
        if r["n_domains"] < min_dom:
            # SÀN SỐ TOÀ SOẠN — đòn lọc mạnh nhất của cả hệ thống.
            # Không có sàn thì 17/23 tin trong bản tin là tin một nguồn, và đó là
            # nơi lọt vào: quảng cáo Vietjet, PR Viettel Cloud (ở mục tin chính),
            # tai nghe khử khuẩn, mục hẹn hò "Tìm cô gái trưởng thành, tốt tính".
            # Đo trên cửa sổ 72 giờ: bỏ sàn có 881 cụm, sàn 2 còn 103 cụm — vẫn
            # thừa cho bản tin 23 tin, mà top 12 sạch hoàn toàn.
            # Cái giá: tin độc quyền chỉ một báo có sẽ bị bỏ.
            continue
        developing = False
        if r["id"] in aired_ids or (r["aired_at"] and r["aired_at"] > cooldown):
            grown = (r["aired_n_articles"] or 0) * (1 + cfg["developing_growth_ratio"])
            if r["n_articles"] < grown:
                continue                          # đã đọc gần đây, chưa có diễn biến mới
            developing = True
        out.append(dict(r, developing=developing,
                        aired_today=bool(r["aired_at"] and r["aired_at"] >= day_start)))

    # Tin CHƯA phát hôm nay lên trước, trong mỗi nhóm mới xếp theo điểm nóng.
    # Xếp thuần theo điểm nóng thì một tin đã đọc buổi sáng, điểm còn cao, vẫn
    # chen lên trước tin vừa xảy ra — người nghe cả ngày sẽ thấy lặp.
    out.sort(key=lambda r: (r["aired_today"], -r["hotness"]))
    return out


def recap_stories(con, cfg: dict, now_iso: str, used: set) -> list:
    """Tin đã phát trong ngày mà KHÔNG có trong bản tin này — để điểm lại.

    Đọc từ NHẬT KÝ phát chứ không từ story.aired_at, và chỉ tính bản tin thật
    sự đã phát (xem _AIRED_BULLETIN). Dựa vào aired_at thì mọi lượt soạn thử
    đều thành "đã phát" và mục điểm lại kể những tin chưa ai nghe.

    "Trong ngày" tính theo ngày dương lịch giờ Việt Nam, không phải 24 giờ trượt.
    """
    day_start = vntime.start_of_vn_day(now_iso)
    rows = con.execute(
        "SELECT st.id, st.title, st.hotness, st.aired_at, st.aired_count,"
        "       a.url, a.published_at, a.lang, s.name AS source_name,"
        "       MAX(b.created_at) AS phat_luc"
        "  FROM bulletin_story bs"
        "  JOIN bulletin b ON b.id = bs.bulletin_id"
        "  JOIN story st ON st.id = bs.story_id"
        "  JOIN article a ON a.id = st.rep_article_id"
        "  JOIN source s ON s.id = a.source_id"
        " WHERE b.created_at >= ? AND " + _AIRED_BULLETIN +
        " GROUP BY st.id ORDER BY st.hotness DESC", (day_start,),
    ).fetchall()
    out = []
    for r in rows:
        if r["id"] in used or r["lang"] != "vi":
            continue
        out.append(dict(r, developing=False, aired_today=True))
        if len(out) >= cfg.get("recap_count", 6):
            break
    return out

def _take(pool: list[dict], used: set[int], sections: list[str], count: int) -> list[dict]:
    picked = []
    for s in pool:
        if len(picked) >= count:
            break
        if s["id"] in used or s["section"] not in sections:
            continue
        picked.append(s)
        used.add(s["id"])
    return picked


def group_by_topic(con, stories: list, threshold: float, stopwords=None) -> list:
    """Xếp lại để tin cùng chủ đề đứng liền nhau, nhóm nào nóng hơn đứng trước.

    Xếp thuần theo điểm nóng thì hai tin bóng đá bị một tin Trump chen vào giữa —
    người nghe mất mạch. Dùng lại centroid của cụm để đo độ gần chủ đề.
    """
    stopwords = load_stopwords() if stopwords is None else stopwords
    cents = {}
    for s in stories:
        row = con.execute("SELECT centroid FROM story WHERE id=?", (s["id"],)).fetchone()
        cent = json.loads(row["centroid"]) if row else {}
        # Cụm thiếu centroid (chưa qua cluster.run) thì lùi về vector tiêu đề,
        # để việc xếp nhóm không âm thầm biến thành xếp theo điểm nóng.
        cents[s["id"]] = cent or vectors.vectorize(s["title"], {}, stopwords)

    out, remaining = [], list(stories)
    while remaining:
        lead = remaining.pop(0)
        out.append(dict(lead, same_topic_as_previous=False))
        same = [r for r in remaining
                if vectors.similarity(cents[lead["id"]], cents[r["id"]]) >= threshold]
        for r in same:
            remaining.remove(r)
            out.append(dict(r, same_topic_as_previous=True))
    return out


def build_rundown(con, cfg: dict, now_iso: str) -> dict:
    pool = _eligible(con, cfg, now_iso)
    used: set[int] = set()

    headlines, per_section = [], {}
    for s in pool:
        if len(headlines) >= cfg["headline_count"]:
            break
        if per_section.get(s["section"], 0) >= cfg["headline_max_per_section"]:
            continue                              # đừng để top tin toàn một chuyên mục
        headlines.append(s)
        per_section[s["section"]] = per_section.get(s["section"], 0) + 1

    blocks = [
        dict(b, stories=group_by_topic(
            con, _take(pool, used, b["sections"], b["count"]),
            cfg["group_similarity"], load_stopwords()))
        for b in cfg["blocks"]
    ]
    # Tin ngắn chỉ đọc tiêu đề, nên tiêu đề nguyên một câu hỏi sẽ treo lơ lửng —
    # không có câu nội dung nào theo sau để trả lời. Nhường chỗ cho tin kế tiếp.
    # Sàn số toà soạn đã áp ở _eligible cho toàn bộ pool, không cần sàn riêng.
    brief = [s for s in pool
             if s["id"] not in used
             and not spoken_title(s["title"]).rstrip().endswith("?")
             ][: cfg["brief_count"]]
    used.update(s["id"] for s in brief)

    recap = recap_stories(con, cfg, now_iso, used)
    # Không còn cụm nào đủ điều kiện nghĩa là mọi tin đều đã lên sóng rồi.
    # Phải nói thẳng ra, không được im lặng phát lại tin cũ như thể tin mới.
    return {"headlines": headlines, "blocks": blocks, "brief": brief, "recap": recap,
            "no_new": not pool,
            "n_held_foreign": sum(1 for r in con.execute(
                "SELECT a.lang FROM story st JOIN article a ON a.id=st.rep_article_id"
                " WHERE st.hotness > 0").fetchall() if r["lang"] != "vi")}


# ---------------------------------------------------------------- soạn chữ

def _sentences(summary: str | None, limit: int) -> list[str]:
    """Chỉ lấy câu HOÀN CHỈNH — câu phải tự kết thúc bằng dấu câu trong bản gốc.

    Nhiều báo dán khối 'tin liên quan' vào cuối sapo, và khối đó là một chuỗi
    tiêu đề nối nhau không có dấu chấm. Nếu tự thêm dấu chấm rồi đọc lên thì
    thành một câu dài vô nghĩa — đây là lỗi nghe rõ nhất trong bản thử đầu tiên.
    """
    text = _OUTLET_PREFIX.sub("", (summary or "").strip())
    if not text:
        return []
    out = []
    for s in split_sentences(text):
        s = s.strip()
        if len(s) < 15 or not s.endswith(_ENDS_SENTENCE):
            continue
        out.append(tidy(s))
        if len(out) >= limit:
            break
    return out


def _line(voice: str, text: str, story: dict | None = None) -> str:
    tag = ""
    if story is not None:
        tag = f"  <!-- story:{story['id']} src:{story['url']} -->"
    return f"[VOICE: {voice}] {text}{tag}"


def known_titles(con, min_chars: int = 28) -> set:
    """Tiêu đề đã chuẩn hoá của mọi bài, dùng để nhận ra khối 'tin liên quan'."""
    return {t for t in (normalize(r["title"]) for r in
                        con.execute("SELECT title FROM article"))
            if len(t) >= min_chars}


def body_sentences(con, story: dict, limit: int, stopwords, dedup: float,
                   max_age_hours: int = 18, max_chars: int = 320,
                   titles: set | None = None) -> list[tuple]:
    """Gom câu nội dung từ MỌI toà soạn trong cụm, bỏ câu trùng ý.

    Sapo một bài chỉ cho trung bình ~1,2 câu dùng được (đo trên 17 nguồn), nên
    đọc riêng bài đại diện thì tin nào cũng cụt. Nhưng một cụm có 4–10 bài, tổng
    4–22 câu — các toà soạn viết cùng sự kiện dưới góc khác nhau nên phần lớn là
    thông tin bổ sung thật, không phải lặp.

    CHỈ lấy bài đăng trong max_age_hours quanh mốc mới nhất của cụm. Cụm giá vàng
    gom bài nhiều ngày, và câu rút khỏi bài cũ có thể MÂU THUẪN với tiêu đề hôm nay
    ('giảm 1 triệu' rồi ngay sau đó 'tăng thêm 500 nghìn') — lỗi nặng hơn cụt lủn.

    Trả danh sách (câu, tên toà soạn) theo thứ tự hạng nguồn, bài mới trước.
    """
    floor = (parse_iso(story["last_seen_at"])
             - timedelta(hours=max_age_hours)).strftime(ISO_FMT)
    rows = con.execute(
        "SELECT a.summary, a.title, s.name FROM article a JOIN source s ON s.id=a.source_id"
        " WHERE a.story_id=? AND a.published_at >= ?"
        " ORDER BY s.rank DESC, a.published_at DESC", (story["id"], floor),
    ).fetchall()

    titles = titles if titles is not None else set()
    kept: list[tuple] = []
    seen = [vectors.vectorize(story["title"], {}, stopwords)]   # đừng đọc lại tiêu đề
    for r in rows:
        own = normalize(r["title"])
        for sent in _sentences(r["summary"], 99):
            if len(sent) > max_chars:            # câu quá dài không thở nổi khi đọc
                continue
            if _VISUAL_SENT.search(sent):
                continue                          # "Sau đây là 10 pha bóng..." — radio chịu
            norm = normalize(sent)
            # Khối 'tin liên quan' chính là tiêu đề bài khác nối vào nhau. Dò bằng
            # chính kho tiêu đề trong DB — chính xác hơn hẳn mọi mẹo đoán chữ hoa,
            # vốn bỏ nhầm 37% câu thật vì tên riêng tiếng Việt viết hoa khắp nơi.
            if any(t != own and t in norm for t in titles):
                continue
            vec = vectors.vectorize(sent, {}, stopwords)
            if any(vectors.similarity(vec, v) >= dedup for v in seen):
                continue
            kept.append((sent, r["name"]))
            seen.append(vec)
            if len(kept) >= limit:
                return kept
    return kept


def split_title(title: str) -> tuple:
    """Tách tiêu đề tại dấu hai chấm thành câu dẫn và câu bổ nghĩa.

    Tiêu đề báo viết cho mắt: 'X: Y' đọc lên cùng lúc với 'theo <nguồn>' và mốc
    giờ thì thành một câu nặng với hai mệnh đề phụ.

    Nhưng KHÔNG tách khi vế đầu quá ngắn — 'Đắk Lắk: Đã tìm thấy thi thể…' mà
    tách thì câu dẫn còn mỗi 'Đắk Lắk'. Vế đầu ngắn là tiền tố địa danh, chỉ đổi
    dấu hai chấm thành dấu phẩy cho câu chảy hơn.
    """
    if ": " not in title:
        return title, None
    head, tail = title.split(": ", 1)
    if len(head.split()) < 5 or len(tail.split()) < 4:
        return title.replace(": ", ", ", 1), None
    if tail.rstrip().endswith("?"):
        # Vế hỏi là câu nhử của tiêu đề, viết để dụ click chứ không mang thông tin.
        # Đọc lên thì treo lơ lửng, mà câu nội dung ngay sau đó thường đã trả lời rồi.
        return head, None
    if not tail.endswith(("!", "…", ".")):
        tail += "."
    return head, tail[0].upper() + tail[1:]


def spoken_title(title: str) -> str:
    """Tiêu đề dạng đọc được: tách dấu hai chấm thành hai câu (dùng cho tin chính,
    tin ngắn — nơi tiêu đề đứng một mình thành một dòng)."""
    head, tail = split_title(_clean_title(title).rstrip("."))
    head = head if head.endswith(("?", "!", "…", ".")) else head + "."
    return f"{head} {tail}" if tail else head


def _attribute(name: str, sent: str) -> str:
    """Gắn tên toà soạn vào câu mà không đụng tới chữ hoa của câu gốc.

    Hạ chữ đầu câu sẽ phá tên riêng ('Ủy ban' -> 'ủy ban'), còn ghép
    'Theo X, theo báo cáo...' thì lặp từ 'theo'. Nên tách làm hai câu khi
    câu gốc đã mở đầu bằng 'Theo'.
    """
    if sent.lower().startswith("theo "):
        return f"{name} đưa tin. {sent}"
    return f"Theo {name}, {sent}"


def _story_lines(con, s: dict, voice: str, n_sentences: int, now_iso: str,
                 cfg: dict, stopwords, titles: set, prefix: str = "") -> list[str]:
    head, tail = split_title(_clean_title(s["title"]).rstrip("."))
    if s["developing"]:
        prefix += "Diễn biến mới nhất: "
    age = (parse_iso(now_iso) - parse_iso(s["published_at"])).total_seconds() / 3600.0
    stamp = (f", {vntime.stamp_phrase(s['published_at'], now_iso)}"
             if age >= cfg["stale_stamp_hours"] else "")
    lines = [_line(voice, f"{prefix}{head}, theo {s['source_name']}{stamp}.", s)]
    if tail:
        lines.append(_line(voice, tail))

    said_by = s["source_name"]
    for sent, name in body_sentences(con, s, n_sentences, stopwords,
                                     cfg["dedup_similarity"],
                                     cfg["body_max_age_hours"], cfg["max_sentence_chars"],
                                     titles):
        lines.append(_line(voice, sent if name == said_by else _attribute(name, sent)))
        said_by = name
    return lines


def tts_segments(script: str) -> list:
    """Tách kịch bản thành các đoạn cho bộ đọc: giọng, khoảng lặng, nhạc.

    Làm ở Python thay vì JavaScript để kiểm thử được — đây là chỗ quyết định
    thứ gì thật sự phát ra loa, nên không được để nó không có test.
    """
    out = []
    for raw in script.splitlines():
        ln = raw.strip()
        if not ln:
            continue
        m = re.match(r"^\[MUSIC:\s*([^\]]+)\]$", ln)
        if m:
            out.append({"kind": "music", "name": m.group(1).strip()})
            continue
        m = re.match(r"^\[PAUSE:\s*(\d+)\]$", ln)
        if m:
            out.append({"kind": "pause", "ms": int(m.group(1))})
            continue
        m = re.match(r"^\[VOICE:\s*(\w+)\]\s*(.*)$", ln)
        if m:
            text = re.sub(r"\s*<!--.*?-->\s*$", "", m.group(2)).strip()
            src = re.search(r"<!--\s*story:(\d+)\s+src:(\S+)\s*-->", ln)
            if text:
                out.append({"kind": "speech", "voice": m.group(1), "text": text,
                            "story_id": int(src.group(1)) if src else None,
                            "source_url": src.group(2) if src else None})
    return out


def spoken_words(lines: list[str]) -> int:
    return sum(len(ln.split()) - 2 for ln in lines if ln.startswith("[VOICE"))


def fit_budget(lines: list[str], target_words: int, brief_marker: str) -> list[str]:
    """Cắt bản tin về đúng ngân sách từ, bỏ phần ít giá trị nhất trước.

    Lượng tin mỗi giờ dao động mạnh, nên nếu chốt cứng 'mỗi tin N câu' thì thời
    lượng trôi từ 13 tới 17 phút. Thứ tự hy sinh: tin ngắn cuối danh sách trước,
    rồi tới câu nội dung cuối cùng của các tin xếp sau — không bao giờ đụng tới
    tiêu đề, nhãn khối hay nhạc hiệu.
    """
    lines = list(lines)
    while spoken_words(lines) > target_words:
        brief_at = next((i for i, ln in enumerate(lines) if brief_marker in ln), None)
        victim = None

        if brief_at is not None:                       # 1) tin ngắn, từ cuối lên
            tail = [i for i in range(len(lines) - 1, brief_at, -1)
                    if lines[i].startswith("[VOICE") and "<!-- story:" in lines[i]]
            if len(tail) > 1:                          # giữ lại ít nhất một tin ngắn
                victim = tail[0]

        if victim is None:                             # 2) câu nội dung, từ cuối lên
            victim = next((i for i in range(len(lines) - 1, 0, -1)
                           if lines[i].startswith("[VOICE")
                           and "<!-- story:" not in lines[i]), None)

        if victim is None:                             # hết chỗ cắt an toàn
            break
        lines.pop(victim)
    return lines


def _sapo_facts(con, st: dict, cfg: dict, stopwords, titles: set) -> list:
    return [t for t, _ in body_sentences(
        con, st, cfg["sentences_lead"], stopwords, cfg["dedup_similarity"],
        cfg["body_max_age_hours"], cfg["max_sentence_chars"], titles)]


def rundown_stories(rundown: dict) -> list:
    """Mọi tin SẼ ĐƯỢC ĐỌC NỘI DUNG: khối chính + tin ngắn. Mục tin chính và mục
    điểm lại chỉ đọc tiêu đề nên không cần LLM."""
    return ([st for block in rundown["blocks"] for st in block["stories"]]
            + list(rundown.get("brief", [])))


def collect_for_llm(con, rundown: dict, cfg: dict, stopwords, titles: set,
                    skip: set | None = None) -> list:
    """Gộp mẻ: mọi tin ở các khối chính đi trong MỘT lệnh gọi.

    Gọi từng tin một thì 22 tin mất hơn ba phút và đốt quota vô ích — DESIGN §7.3
    đã định là phải gộp.

    Dữ kiện lấy từ THÂN BÀI khi `bulletin.use_fulltext` bật: sapo RSS chỉ cho ~39
    từ, thân bài cho ~600. Bóc hỏng bài nào thì bài đó lùi về sapo, không mất tin.
    Tải song song vì 16 bài × 0,5 giây tuần tự là 8 giây chờ vô ích.
    """
    # Gom CẢ khối tin ngắn: trước đây chỉ gom rundown["blocks"], nên 6 tin ngắn
    # luôn là sapo thô — đúng hai tin "cụt lủn" mà người nghe bắt được.
    # Tin đã bị lượt lọc trùng loại thì KHÔNG tải thân bài: mỗi bài là một lượt
    # HTTP và cả nghìn ký tự prompt, bỏ ra không dùng là lãng phí hai lần.
    stories = [st for st in rundown_stories(rundown)
               if not skip or st["id"] not in skip]
    if not stories:
        return []

    full = {}
    _t_ex = time.time()
    if cfg.get("use_fulltext") and extract.config().get("enabled"):
        import concurrent.futures as _cf
        workers = max(1, int(extract.config().get("parallel", 4)))
        with _cf.ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(extract.article_sentences, st["url"], None,
                                stopwords, extract.conditional_get,
                                st["title"]): st["id"] for st in stories}
            for fut in _cf.as_completed(futs):
                sents = fut.result()
                if sents:
                    full[futs[fut]] = sents
        print(f"extract: bóc được thân bài {len(full)}/{len(stories)} tin "
              f"trong {time.time() - _t_ex:.1f}s")

    out = []
    for st in stories:
        facts = full.get(st["id"]) or _sapo_facts(con, st, cfg, stopwords, titles)
        out.append({"id": st["id"], "title": _clean_title(st["title"]).rstrip("."),
                    "facts": facts, "from_fulltext": st["id"] in full})
    return out


def aired_titles(con, now_iso: str, today_limit: int = 300,
                 prev_limit: int = 200) -> dict:
    """Tiêu đề tin đã lên sóng, tách theo HÔM NAY và HÔM QUA.

    Đọc từ NHẬT KÝ bulletin_story chứ không từ story.aired_at. aired_at chỉ là
    một mốc duy nhất và bị GHI ĐÈ mỗi lần tin lên sóng lại: một tin phát chiều
    qua rồi phát lại sáng nay sẽ có aired_at của hôm nay, và biến mất khỏi danh
    sách "hôm qua" — đúng lúc cần nó nhất. bulletin_story chỉ ghi thêm, không sửa.

    Ranh giới ngày tính theo giờ Việt Nam, không phải UTC.
    """
    day_start = vntime.start_of_vn_day(now_iso)
    prev_start = (parse_iso(day_start) - timedelta(days=1)).strftime(ISO_FMT)

    def grab(lo, hi, limit, label):
        sql = ("SELECT DISTINCT st.title, MAX(b.created_at) AS at"
               "  FROM bulletin_story bs"
               "  JOIN bulletin b ON b.id = bs.bulletin_id"
               "  JOIN story st ON st.id = bs.story_id"
               " WHERE b.created_at >= ? AND " + _AIRED_BULLETIN)
        args = [lo]
        if hi:
            sql += " AND b.created_at < ?"
            args.append(hi)
        sql += " GROUP BY st.title ORDER BY at DESC"
        rows = [r["title"] for r in con.execute(sql, args)]
        if len(rows) > limit:
            print(f"  CẢNH BÁO: {len(rows)} tin đã phát {label}, cắt còn {limit} "
                  f"— lọc trùng sẽ bỏ sót {len(rows) - limit} tin")
            rows = rows[:limit]
        return rows

    return {"HÔM NAY": grab(day_start, None, today_limit, "hôm nay"),
            "HÔM QUA": grab(prev_start, day_start, prev_limit, "hôm qua")}

def aired_today_titles(con, now_iso: str, limit: int = 40) -> list:
    """Giữ lại cho chỗ gọi cũ và cho test."""
    return aired_titles(con, now_iso, today_limit=limit)["HÔM NAY"]

def llm_pass(con, rundown: dict, cfg: dict, stopwords, titles: set,
             now_iso: str = "") -> tuple:
    """Hai lượt gọi LLM. Trả ({story_id: văn bản}, {story_id trùng}). Không bao giờ ném.

    LƯỢT 1 lọc trùng bằng TIÊU ĐỀ. LƯỢT 2 biên tập, chỉ nhận tin sống sót.

    Vì sao tách: gộp một lượt thì thân bài của cả 27 tin đều phải gửi đi — 38
    nghìn ký tự — trong đó phần lớn là tin sẽ bị loại vì trùng. Tách ra thì lượt
    lọc chỉ tốn vài trăm ký tự tiêu đề, và tin trùng còn không phải tải thân bài.
    """
    if not llm.is_enabled():
        return {}, set()
    if get_state(con, "llm_quota_exhausted_at"):
        return {}, set()                # đã cạn ví, thử lại vô ích

    def het_quota(exc):
        set_state(con, "llm_quota_exhausted_at", utcnow_iso())
        set_state(con, "llm_quota_message", str(exc)[:220])
        print(f"LLM: HẾT QUOTA — {exc}. Chuyển sang template.")

    candidates = [{"id": st["id"], "title": _clean_title(st["title"]).rstrip(".")}
                  for st in rundown_stories(rundown)]
    aired = aired_titles(con, now_iso or utcnow_iso())
    tokens = 0
    try:
        d = llmwrite.dedup(candidates, aired)
    except llm.LLMQuotaExhausted as exc:
        het_quota(exc)
        return {}, set()
    dups = d["duplicates"]
    tokens += d["stats"]["tokens"]
    print(f"LLM lượt 1 lọc trùng: xét {d['stats']['asked']} tin, "
          f"loại {len(dups)}, {d['stats']['tokens']} token"
          + (f", lỗi: {d['stats']['error']}" if d["stats"]["error"] else ""))

    stories = collect_for_llm(con, rundown, cfg, stopwords, titles, skip=dups)
    try:
        res = llmwrite.rewrite(stories, cfg["sentences_lead"])
    except llm.LLMQuotaExhausted as exc:
        het_quota(exc)
        return {}, dups

    st = res["stats"]
    tokens += st.get("tokens", 0)
    dups |= res.get("duplicates", set())      # lưới an toàn của lượt 2
    used = int(get_state(con, "llm_tokens_total") or 0) + tokens
    set_state(con, "llm_tokens_total", str(used))
    set_state(con, "llm_last_stats", json.dumps(
        {"asked": st["asked"], "returned": st["returned"], "kept": st["kept"],
         "duplicates": len(dups), "tokens": tokens, "error": st["error"]},
        ensure_ascii=False))
    print(f"LLM lượt 2 biên tập: xin {st['asked']} tin, nhận {st['returned']}, "
          f"giữ {st['kept']}, {st.get('tokens', 0)} token"
          + (f", lỗi: {st['error']}" if st.get("error") else ""))
    for r in st["rejected"]:
        print(f"  loại tin {r['id']}: {r['why']}")
    return res["texts"], dups

def drop_duplicates(con, rundown: dict, dups: set, now_iso: str) -> None:
    """Bỏ tin LLM đánh dấu trùng khỏi bản tin, và chặn nó quay lại.

    Đánh dấu aired_at nhưng KHÔNG tăng aired_count: sự việc đã được đưa rồi,
    còn bản thân cụm này thì chưa từng lên sóng. Nhờ aired_at mà luật chống
    đọc lại ở §7.2 chặn nó ở các bản tin kế tiếp.
    """
    for block in rundown["blocks"]:
        block["stories"] = [s for s in block["stories"] if s["id"] not in dups]
    rundown["brief"] = [s for s in rundown["brief"] if s["id"] not in dups]
    rundown["headlines"] = [s for s in rundown["headlines"] if s["id"] not in dups]
    for sid in dups:
        con.execute("UPDATE story SET aired_at=?, aired_n_articles=n_articles"
                    " WHERE id=?", (now_iso, sid))
    print(f"  bỏ {len(dups)} tin trùng với tin đã phát trong ngày")


def _section_open(label: str, voice: str, cfg: dict) -> list:
    """Mở một chuyên mục: nghỉ — nhạc — xướng mục — nghỉ.

    Chuyển mục mà không có nhịp nghỉ thì TTS đọc liền mạch từ tin cuối mục trước
    sang tên mục mới, người nghe không kịp đổi mạch. Nhạc hiệu chưa có file nên
    hiện tại khoảng lặng chính là toàn bộ ranh giới nghe được.
    """
    ms = cfg.get("pause_ms", {}).get("section", 1200)
    return [f"[PAUSE: {ms}]",
            "[MUSIC: sting-section]",
            _line(voice, label + "."),
            f"[PAUSE: {ms // 2}]"]


def render(con, rundown: dict, cfg: dict, now_iso: str, llm_texts=None) -> str:
    stopwords = load_stopwords()
    titles = known_titles(con)
    llm_texts = {} if llm_texts is None else llm_texts
    lines = ["[MUSIC: sting-open]"]
    lines.append(_line("nu", f"Bản tin thời sự lúc {vntime.clock_phrase(now_iso)}, "
                             f"{vntime.date_phrase(now_iso)}."))

    if rundown.get("no_new"):
        lines.append(f"[PAUSE: {cfg['pause_ms']['story']}]")
        lines.append(_line("nu", NO_NEW_NOTICE))

    if rundown["headlines"]:
        lines.append(_line("nu", "Trước hết là những tin chính."))
        for k, s in enumerate(rundown["headlines"]):
            if k:
                lines.append(f"[PAUSE: {cfg['pause_ms']['headline']}]")
            lines.append(_line("nu", spoken_title(s["title"]), s))

    for i, block in enumerate(rundown["blocks"]):
        if not block["stories"]:
            continue
        lines += _section_open(block["label"], block["voice"], cfg)
        for rank, s in enumerate(block["stories"]):
            n = cfg["sentences_lead"] if (i == 0 and rank < cfg["lead_story_count"]) \
                else cfg["sentences_rest"]
            link = ""
            if rank:
                lines.append(f"[PAUSE: {cfg['pause_ms']['story']}]")
                pool = LINK_SAME if s.get("same_topic_as_previous") else LINK_NEXT
                link = pool[rank % len(pool)]
            written = llm_texts.get(s["id"])
            if written:
                lines += _llm_story_lines(s, block["voice"], written, now_iso, cfg,
                                          prefix=link)
            else:
                lines += _story_lines(con, s, block["voice"], n, now_iso, cfg, stopwords,
                                      titles, prefix=link)

    if rundown["brief"]:
        lines += _section_open(BRIEF_MARKER.rstrip("."), "nu", cfg)
        for k, s in enumerate(rundown["brief"]):
            if k:
                lines.append(f"[PAUSE: {cfg['pause_ms']['brief']}]")
            written = llm_texts.get(s["id"])
            if written:
                lines += _llm_story_lines(s, "nu", written, now_iso, cfg)
            else:
                lines += _story_lines(con, s, "nu", cfg["brief_sentences"], now_iso,
                                      cfg, stopwords, titles)

    if rundown.get("recap"):
        lines += _section_open(RECAP_MARKER.rstrip("."), "nu", cfg)
        for k, s in enumerate(rundown["recap"]):
            if k:
                lines.append(f"[PAUSE: {cfg['pause_ms']['brief']}]")
            # KHÔNG gắn "— phát lúc ...": câu dẫn khối đã nói "đã phát trong ngày",
            # nhắc giờ ở từng tin thành điệp khúc nghe rất mệt.
            lines.append(_line("nu", spoken_title(s["title"]), s))

    nxt_iso = (parse_iso(now_iso) + timedelta(minutes=30)).strftime(ISO_FMT)
    lines.append(_line("nu", f"Bản tin tiếp theo lúc {vntime.clock_24h_phrase(nxt_iso)}. "
                             f"Xin cảm ơn quý vị đã lắng nghe."))
    lines.append("[MUSIC: sting-close]")
    lines = fit_budget(lines, cfg["target_words"], BRIEF_MARKER)
    return "\n".join(lines) + "\n"


def _llm_story_lines(s: dict, voice: str, written: str, now_iso: str, cfg: dict,
                     prefix: str = "") -> list:
    """Bản LLM viết lại: đã là văn nói liền mạch nên KHÔNG gắn 'theo <báo>' vào
    từng câu nữa — nguồn là siêu dữ liệu, không phải nội dung."""
    if s["developing"]:
        prefix += "Diễn biến mới nhất: "
    age = (parse_iso(now_iso) - parse_iso(s["published_at"])).total_seconds() / 3600.0
    stamp = (f" ({vntime.stamp_phrase(s['published_at'], now_iso)})"
             if age >= cfg["stale_stamp_hours"] else "")
    sents = [tidy(x) for x in split_sentences(written.replace("\n", " ")) if x.strip()]
    if not sents:
        return []
    lines = [_line(voice, f"{prefix}{sents[0]}", s)]
    lines += [_line(voice, x) for x in sents[1:]]
    if stamp:
        lines[0] = lines[0].replace("  <!--", f"{stamp}  <!--", 1)
    return lines


def render_sources(con, rundown: dict, now_iso: str) -> str:
    """Bản đối chiếu cho người đọc — KHÔNG đưa vào TTS."""
    out = [f"# Nguồn của bản tin {now_iso}", ""]
    seen: set[int] = set()
    groups = [("Tin chính", rundown["headlines"])]
    groups += [(b["label"], b["stories"]) for b in rundown["blocks"]]
    groups += [("Tin ngắn", rundown["brief"])]

    for label, stories in groups:
        if not stories:
            continue
        out.append(f"## {label}")
        for s in stories:
            if s["id"] in seen:
                continue
            seen.add(s["id"])
            out.append(f"\n**[#{s['id']}] {s['title']}**  ")
            out.append(f"điểm nóng {s['hotness']:.2f} · {s['n_domains']} toà soạn · "
                       f"{s['n_articles']} bài · chuyên mục `{s['section']}`")
            for a in con.execute(
                "SELECT a.title, a.url, a.published_at, s.name FROM article a "
                "JOIN source s ON s.id=a.source_id WHERE a.story_id=? "
                "ORDER BY a.published_at", (s["id"],),
            ):
                out.append(f"- [{a['name']}] [{a['title']}]({a['url']}) "
                           f"— {vntime.clock_phrase(a['published_at'])}")
        out.append("")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- ghi ra đĩa

def _mark_aired(con, rundown: dict, bulletin_id: int, now_iso: str) -> None:
    """Mỗi cụm chỉ được tính lên sóng MỘT lần cho mỗi bản tin.

    Một tin thường vừa nằm ở mục tin chính vừa nằm trong khối nội dung; cộng
    aired_count hai lần sẽ làm sai lịch sử phát và quy tắc chống đọc lại ở §7.2.
    Khối nội dung được ghi làm vị trí chính vì nó mang nội dung đầy đủ.
    """
    placement: dict[int, tuple[str, int, dict]] = {}
    ordered = [(b["key"], b["stories"]) for b in rundown["blocks"]]
    ordered += [("brief", rundown["brief"]), ("headline", rundown["headlines"])]
    # KHÔNG tính khối điểm lại: nó chỉ nhắc lại tin đã phát, không phải lần phát mới.
    # Tính vào sẽ làm aired_at trôi theo mỗi bản tin và luật chống đọc lại vô hiệu.
    for slot, stories in ordered:
        for rank, s in enumerate(stories):
            placement.setdefault(s["id"], (slot, rank, s))

    for story_id, (slot, rank, s) in placement.items():
        con.execute(
            "INSERT OR IGNORE INTO bulletin_story(bulletin_id, story_id, slot, rank)"
            " VALUES(?,?,?,?)", (bulletin_id, story_id, slot, rank))
        con.execute(
            "UPDATE story SET aired_at=?, aired_count=aired_count+1, aired_n_articles=?"
            " WHERE id=?", (now_iso, s["n_articles"], story_id))


def mark_played(con, bulletin_id: int, when: str | None = None) -> None:
    """Ghi nhận bản tin đã thật sự lên sóng. Gọi khi người nghe bấm phát.

    Chỉ ghi lần ĐẦU: nghe lại một bản tin không phải là một lần phát mới.
    """
    con.execute("UPDATE bulletin SET played_at=? WHERE id=? AND played_at IS NULL",
                (when or utcnow_iso(), bulletin_id))


def run(con, now: str | None = None, kind: str = "regular",
        use_llm: bool = True, use_fulltext: bool | None = None) -> dict:
    cfg = load_settings()["bulletin"]
    if use_fulltext is not None:
        cfg = dict(cfg, use_fulltext=use_fulltext)   # nút trên UI đè cấu hình
    now_iso = now or utcnow_iso()
    rundown = build_rundown(con, cfg, now_iso)
    # use_llm=False: soạn thuần template. Ví quota Codex Free tính theo tháng nên
    # phải có đường bấm-mà-không-đốt, nếu không mỗi lần thử UI là mất một bản tin.
    timing = {}
    t0 = time.time()
    llm_texts, dups = ((llm_pass(con, rundown, cfg, load_stopwords(),
                                 known_titles(con), now_iso))
                       if use_llm else ({}, set()))
    timing["viet_lai"] = round(time.time() - t0, 1)
    if dups:
        drop_duplicates(con, rundown, dups, now_iso)
    script = render(con, rundown, cfg, now_iso, llm_texts)
    # Giữ nguyên bản TRƯỚC phiên âm để đối chiếu trên UI: nhìn cạnh nhau mới thấy
    # được lượt phiên âm làm đúng hay làm hỏng chỗ nào.
    script_goc = script

    # LƯỢT CUỐI: phiên âm tiếng nước ngoài, chạy trên kịch bản đã hoàn chỉnh.
    # Phải sau bộ kiểm tra chống bịa ở §7.4 — phiên âm làm tên riêng thành "lạ"
    # và sẽ khiến cả tin bị loại nếu gộp vào lượt viết lại.
    tl = {"candidates": 0, "changed": 0, "rejected": 0, "tokens": 0,
          "kho_doc": 0, "error": None}
    if use_llm and llm.is_enabled() and not get_state(con, "llm_quota_exhausted_at"):
        try:
            t0 = time.time()
            script, tl = translit.apply(script)
            timing["phien_am"] = round(time.time() - t0, 1)
            print(f"phiên âm: {tl['changed']}/{tl['candidates']} dòng, "
                  f"{tl['tokens']} token"
                  + (f", loại {tl['rejected']} dòng đáng ngờ" if tl["rejected"] else "")
                  + (f", CÒN {tl['kho_doc']} dòng có âm tiết TTS khó đọc"
                     if tl.get("kho_doc") else "")
                  + (f", lỗi: {tl['error']}" if tl["error"] else ""))
        except llm.LLMQuotaExhausted as exc:
            set_state(con, "llm_quota_exhausted_at", utcnow_iso())
            set_state(con, "llm_quota_message", str(exc)[:220])
            print(f"phiên âm: HẾT QUOTA — {exc}")

    # LƯỚI AN TOÀN, CHẠY LUÔN LUÔN — kể cả khi LLM tắt, hỏng hay hết quota.
    # Thuần code nên không bao giờ trượt: sau bước này không còn con số hay ký
    # hiệu nào lọt tới TTS. Đặt CUỐI để dọn cả những gì lượt phiên âm bỏ sót.
    t0 = time.time()
    script, sp = speak.normalize_script(script)
    timing["doc_so"] = round(time.time() - t0, 1)
    print(f"chuẩn hoá: {sp['changed']} dòng đọc được")

    out_dir = project_root() / "audio" / "bulletins"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = now_iso.replace(":", "").replace("-", "")[:15]
    script_path = out_dir / f"{stem}.md"
    script_path.write_text(script, encoding="utf-8")
    (out_dir / f"{stem}-goc.md").write_text(script_goc, encoding="utf-8")
    (out_dir / f"{stem}-sources.md").write_text(
        render_sources(con, rundown, now_iso), encoding="utf-8")

    n_stories = len({s["id"] for s in rundown["headlines"]}
                    | {s["id"] for b in rundown["blocks"] for s in b["stories"]}
                    | {s["id"] for s in rundown["brief"]})
    words = spoken_words(script.splitlines())
    n_spoken = (sum(len(b["stories"]) for b in rundown["blocks"])
                + len(rundown.get("brief", []))) or 1
    llm_ratio = round(len(llm_texts) / n_spoken, 3)
    cur = con.execute(
        "INSERT INTO bulletin(kind, created_at, window_to, script_path, n_stories, llm_ratio)"
        " VALUES(?,?,?,?,?,?)", (kind, now_iso, now_iso, str(script_path), n_stories,
                                llm_ratio))
    _mark_aired(con, rundown, cur.lastrowid, now_iso)

    mode = ("thân bài" if cfg.get("use_fulltext") else "sapo") if use_llm else "template"
    (out_dir / f"{stem}.json").write_text(json.dumps({
        "created_at": now_iso, "kind": kind, "n_stories": n_stories, "words": words,
        "est_minutes": round(words / 145, 1), "llm_ratio": llm_ratio,
        "held_foreign_stories": rundown["n_held_foreign"], "source_mode": mode,
        "timing": timing,
        "translit": {k: tl[k] for k in ("candidates", "changed", "rejected")},
        "speak": sp,
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    print("thời gian: " + ", ".join(f"{k} {v}s" for k, v in timing.items()))
    return {"bulletin_id": cur.lastrowid, "n_stories": n_stories, "words": words,
            "est_minutes": round(words / 145, 1), "script": str(script_path),
            "held_foreign": rundown["n_held_foreign"], "llm_ratio": llm_ratio}


def main() -> int:
    console.setup()
    con = connect()
    migrate(con)
    stats = run(con)
    print(f"write: {stats}")
    if "--print" in sys.argv:
        print()
        print(open(stats["script"], encoding="utf-8").read())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
