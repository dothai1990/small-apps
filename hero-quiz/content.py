# -*- coding: utf-8 -*-
"""Static game content: topic taxonomy, level profiles, avatars, power-ups.
Everything shown to players is Vietnamese."""

# ---------------------------------------------------------------- topic taxonomy
# category -> sub-topics. The generator gets ONE sub-topic per question slot (random,
# avoiding recently used categories) so questions rotate across a broad range.
TOPICS = {
    "Khoa học tự nhiên": ["vật lý đời sống", "hóa học quanh ta", "ánh sáng và âm thanh",
                          "điện và nam châm", "thời tiết và khí hậu", "nước và các thể của vật chất"],
    "Cơ thể người": ["các giác quan", "xương và cơ", "tim, máu và hô hấp", "dinh dưỡng và sức khỏe",
                     "răng và vệ sinh"],
    "Thiên nhiên": ["cây cối và hoa", "rừng và biển", "núi lửa và động đất", "đá, đất và khoáng vật",
                    "các mùa trong năm"],
    "Động vật": ["động vật có vú", "loài chim", "côn trùng", "sinh vật biển", "bò sát và lưỡng cư",
                 "khủng long", "động vật Việt Nam", "tập tính và kỷ lục của động vật"],
    "Địa lý Việt Nam": ["tỉnh thành và vùng miền", "sông, núi, vịnh, đảo", "di sản và danh thắng",
                        "đặc sản vùng miền"],
    "Địa lý thế giới": ["châu lục và đại dương", "quốc gia và thủ đô", "sông núi nổi tiếng",
                        "công trình nổi tiếng thế giới", "cờ và biểu tượng quốc gia"],
    "Lịch sử Việt Nam": ["các vua và triều đại", "anh hùng dân tộc", "trận đánh và chiến thắng lịch sử",
                         "truyền thuyết dựng nước", "di tích lịch sử"],
    "Lịch sử thế giới": ["nền văn minh cổ đại", "nhà thám hiểm và phát kiến", "phát minh làm thay đổi thế giới",
                         "nhân vật lịch sử thế giới"],
    "Văn hóa Việt Nam": ["Tết và lễ hội", "truyện cổ tích", "ca dao, tục ngữ, thành ngữ",
                         "trò chơi dân gian", "nhạc cụ và nghệ thuật truyền thống"],
    "Văn hóa thế giới": ["thần thoại các nước", "truyện và nhân vật nổi tiếng", "phong tục các nước",
                         "hội họa và kiến trúc"],
    "Toán học": ["tính nhẩm", "hình học", "đo lường và đơn vị", "số học và dãy số", "đố vui logic",
                 "thời gian và lịch"],
    "Ngôn ngữ": ["từ đồng nghĩa và trái nghĩa", "từ vựng tiếng Anh", "bảng chữ cái và dấu thanh",
                 "từ Hán Việt thông dụng", "tên gọi con vật và đồ vật"],
    "Vũ trụ": ["các hành tinh", "Mặt Trời và Mặt Trăng", "sao và chòm sao", "du hành vũ trụ"],
    "Thể thao": ["bóng đá", "Thế vận hội", "các môn thể thao và luật chơi", "võ thuật",
                 "thể thao Việt Nam"],
    "Ẩm thực": ["món ăn Việt Nam", "món ăn thế giới", "trái cây và rau củ", "nguyên liệu và gia vị"],
    "Âm nhạc": ["nhạc cụ", "âm nhạc truyền thống Việt Nam", "nhạc sĩ và nhà soạn nhạc",
               "kiến thức âm nhạc (nốt, nhịp, khuông nhạc)"],
    "Đời sống": ["an toàn giao thông", "đồ dùng trong nhà", "nghề nghiệp", "tiền và mua sắm",
                 "phép lịch sự", "an toàn khi ở nhà"],
    "Công nghệ": ["máy tính và internet", "phương tiện giao thông", "robot và máy móc",
                  "phát minh hằng ngày"],
    "Nghệ thuật": ["màu sắc và hội họa", "điện ảnh và hoạt hình", "sách và nhà văn", "kiến trúc"],
}

# ---------------------------------------------------------------- level profiles
# Vietnamese school grade at each age (6 -> lớp 1 ... 15 -> lớp 10) plus what a child that age
# can be expected to know. Goes verbatim into the generator prompt.
AGE_PROFILES = {
    6: "trẻ 6 tuổi (lớp 1): mới tập đọc, đếm và cộng trừ trong phạm vi 20, biết màu sắc, hình cơ bản, "
       "con vật quen thuộc, đồ vật trong nhà, các mùa, bộ phận cơ thể. Câu hỏi RẤT ngắn, từ ngữ đơn giản.",
    7: "trẻ 7 tuổi (lớp 2): cộng trừ trong phạm vi 100, bắt đầu học phép nhân chia bảng 2 và 5, xem giờ, "
       "biết con vật và cây cối gần gũi, truyện cổ tích quen thuộc, Tết, an toàn cơ bản. Câu ngắn, dễ hiểu.",
    8: "trẻ 8 tuổi (lớp 3): bảng nhân chia 2–9, đo độ dài và khối lượng, biết các tỉnh lớn, con vật, "
       "hiện tượng thiên nhiên đơn giản, truyện cổ tích và nhân vật lịch sử rất nổi tiếng.",
    9: "trẻ 9 tuổi (lớp 4): số lớn, phân số đơn giản, khoa học cơ bản (nước, không khí, ánh sáng), "
       "lịch sử và địa lý Việt Nam nhập môn, thủ đô một số nước nổi tiếng.",
    10: "trẻ 10 tuổi (lớp 5): số thập phân, phần trăm, diện tích, hệ Mặt Trời, cơ thể người, "
        "lịch sử Việt Nam cơ bản, địa lý thế giới cơ bản, từ vựng tiếng Anh đơn giản.",
    11: "trẻ 11 tuổi (lớp 6): kiến thức THCS năm đầu: số nguyên, hình học phẳng, sinh học tế bào nhập môn, "
        "lịch sử cổ đại thế giới và Việt Nam thời dựng nước.",
    12: "trẻ 12 tuổi (lớp 7): tỉ lệ thức, thống kê đơn giản, vật lý ánh sáng và âm thanh, "
        "lịch sử trung đại, địa lý các châu lục.",
    13: "thiếu niên 13 tuổi (lớp 8): đại số cơ bản, hóa học nhập môn, cơ thể người, lịch sử cận đại, "
        "văn học trung đại Việt Nam.",
    14: "thiếu niên 14 tuổi (lớp 9): hàm số bậc nhất, hình học, điện học, di truyền cơ bản, "
        "lịch sử hiện đại, tác phẩm văn học lớp 9.",
    15: "thiếu niên 15 tuổi (lớp 10): kiến thức THPT năm đầu: vật lý chuyển động, hóa học nguyên tử, "
        "sinh học tế bào, địa lý tự nhiên và kinh tế, lịch sử thế giới.",
}
ADULT_PROFILE = ("người lớn có học vấn. Câu hỏi ở tầm các vòng GIỮA của một chương trình đố vui truyền hình: "
                 "kiến thức tổng quát có chiều sâu, rõ ràng khó hơn câu của trẻ em, nhưng KHÔNG cần là chi tiết "
                 "hiếm mà rất ít người biết. Tránh câu quá hiển nhiên ai cũng biết, đồng thời tránh câu đánh đố "
                 "kiểu chỉ chuyên gia mới trả lời được.")

# Tier difficulty is RELATIVE to the level, as a share of people AT THAT LEVEL who answer
# correctly. The SAME bands are given to the generator (target) and to the fact-checker
# (measure), so both use one scale. (low, high) in percent.
KID_BANDS = {"easy": (70, 95), "medium": (40, 70), "hard": (15, 40)}
ADULT_BANDS = {"easy": (68, 90), "medium": (45, 68), "hard": (22, 45)}


def band_text(level, tier, aim=False):
    """aim=True (generator): the HARDER half of the band. Measured: the generator writes easier
    than asked, so it aims low while the fact-checker accepts the whole band."""
    lo, hi = (ADULT_BANDS if level == "adult" else KID_BANDS)[tier]
    if aim:
        hi = (lo + hi) // 2
    who = "người lớn có học vấn" if level == "adult" else "người ở đúng độ tuổi này"
    return "%d–%d%% %s trả lời đúng" % (lo, hi, who)


# Generator targets (aim=True). The verifier prompt builds its own full-band text with band_text().
TIER_GUIDE = {t: "%s (so với trình độ này): %s." % (lbl, band_text("k10", t, aim=True))
              for t, lbl in (("easy", "Dễ"), ("medium", "Vừa"), ("hard", "Khó"))}
TIER_GUIDE["hard"] += " Chỉ những em giỏi, ham đọc nhất mới biết, nhưng vẫn trong tầm hiểu biết của lứa tuổi."
ADULT_TIER_GUIDE = {
    "easy": "Dễ (mức người lớn — dễ nhưng đừng quá hiển nhiên kiểu ai cũng biết): %s." % band_text("adult", "easy", aim=True),
    "medium": "Vừa (mức người lớn): %s." % band_text("adult", "medium", aim=True),
    "hard": "Khó (mức người lớn): %s — cần suy nghĩ, không hiển nhiên." % band_text("adult", "hard", aim=True),
}
TIER_LABEL = {"easy": "Dễ", "medium": "Vừa", "hard": "Khó"}

# Calibration anchors for the generator (it is told NOT to reuse them verbatim).
ADULT_CALIBRATION = (
    "QUÁ DỄ cho người lớn (nên tránh, trừ khi đang làm mức 'Dễ'): thủ đô nước Pháp; tổng ba góc tam giác; "
    "một năm có mấy tháng.\n"
    "Đúng mức 'Dễ' người lớn: người đầu tiên đặt chân lên Mặt Trăng (Neil Armstrong); nguyên tố có ký hiệu O (oxy); "
    "kim cương được tạo từ nguyên tố nào (cacbon).\n"
    "Đúng mức 'Vừa' người lớn: thủ đô của Úc (Canberra); Chihiro bị đổi tên thành gì trong 'Vùng đất linh hồn' (Sen).\n"
    "Đúng mức 'Khó' người lớn: nguyên tố có ký hiệu W là gì (vonfram); nhà toán học chứng minh Định lý Fermat lớn "
    "năm 1994 (Andrew Wiles); kinh đô nhà Hồ (Tây Đô / Thành nhà Hồ, Thanh Hóa).")
KID_CALIBRATION = (
    "Ví dụ với trẻ 7 tuổi: 'Dễ' = con gì kêu 'ò ó o' buổi sáng (con gà trống); "
    "'Vừa' = một tuần có mấy ngày (7); 'Khó' = con vật nào là loài thú biết bay (con dơi).\n"
    "Với tuổi khác, tự điều chỉnh theo lớp học tương ứng: 'Khó' của trẻ lớn vẫn phải nằm trong chương trình/"
    "hiểu biết của tuổi đó, 'Dễ' của trẻ lớn không được là câu dành cho trẻ nhỏ hơn nhiều.")

# ---------------------------------------------------------------- characters (avatar + name)
# Loaded from characters.json so the pools are easy to extend. Each character is one
# (emoji avatar, Vietnamese character name) pair; a player IS a character for the match
# (shown as "🦹 Chúa Tể Bóng Đêm · Bố"). Kids: heroes only. Adults: villains + ~1 in 5 heroes.
import json as _json
from pathlib import Path as _Path

CHARACTERS_FILE = _Path(__file__).resolve().parent / "characters.json"

# Procedural 3D model families built in web/chars3d.js. Every character maps to one of
# these plus a 3-color palette (primary = body/suit, secondary = cape/trim/hat,
# accent = emblem/eyes/glow). Heroes should use the bright archetypes
# (caped_hero / knight / mascot / scholar), villains the dark ones
# (dark_lord / witch / monster / vampire / dark_scholar). scholar / dark_scholar render a
# professional figure (lab coat, glasses, book/flask) so a doctor/scientist is not a caped hero.
ARCHETYPES = ("caped_hero", "knight", "mascot", "scholar",
              "dark_lord", "witch", "monster", "vampire", "dark_scholar")
PALETTE_KEYS = ("primary", "secondary", "accent")

# Optional swappable accessory / variation parts (see AGENTS.md §12). Each character MAY set a
# `parts` object choosing one value per slot; a missing slot (or a missing `parts`) falls back
# to the archetype's default look in web/chars3d.js. Combinatorial parts make characters that
# share an archetype look clearly different (e.g. several scholars: doctor, physicist, student).
PART_SLOTS = {
    "head": ("none", "glasses", "round_glasses", "cap", "wizard_hat", "crown", "horns", "helmet", "hair_tuft", "hood"),
    "hold": ("none", "book", "flask", "wand", "staff", "sword", "shield", "tool_wrench", "ball", "brush"),
    "body": ("slim", "normal", "round"),
    "ears": ("none", "cat", "wolf", "elf"),
    "extra": ("none", "cape", "wings", "tail", "backpack"),
}


def _valid_palette(p):
    return (isinstance(p, dict) and set(p) == set(PALETTE_KEYS) and
            all(isinstance(p[k], str) and len(p[k]) == 7 and p[k][0] == "#" and
                all(ch in "0123456789abcdefABCDEF" for ch in p[k][1:]) for k in PALETTE_KEYS))


def _valid_parts(p):
    """parts is optional; when present it must be a dict of known slot -> known value."""
    if p is None:
        return True
    return (isinstance(p, dict) and
            all(k in PART_SLOTS and isinstance(v, str) and v in PART_SLOTS[k] for k, v in p.items()))


def load_characters(path=CHARACTERS_FILE):
    """Read + validate the pools. Raises ValueError with a clear message on a bad file."""
    raw = _json.loads(_Path(path).read_text(encoding="utf-8"))
    pools, seen = {}, set()
    for key in ("kid", "adult_villain", "adult_hero"):
        items = raw.get(key)
        if not isinstance(items, list) or not items:
            raise ValueError("characters.json: '%s' must be a non-empty list" % key)
        out = []
        for c in items:
            if not (isinstance(c, dict) and all(isinstance(c.get(f), str) and c[f].strip()
                                                for f in ("id", "emoji", "name"))):
                raise ValueError("characters.json: bad entry in '%s': %r" % (key, c))
            if c["id"] in seen:
                raise ValueError("characters.json: duplicate id %r" % c["id"])
            seen.add(c["id"])
            if c.get("archetype") not in ARCHETYPES:
                raise ValueError("characters.json: %r has no valid 'archetype' (one of %s)"
                                 % (c["id"], ", ".join(ARCHETYPES)))
            if not _valid_palette(c.get("palette")):
                raise ValueError("characters.json: %r needs 'palette' = "
                                 "{primary, secondary, accent: '#rrggbb'}" % c["id"])
            if not _valid_parts(c.get("parts")):
                raise ValueError("characters.json: %r has invalid 'parts' (each key must be one of "
                                 "%s with an allowed value)" % (c["id"], ", ".join(PART_SLOTS)))
            out.append({"id": c["id"], "emoji": c["emoji"], "name": c["name"].strip(),
                        "hero": key != "adult_villain",
                        "archetype": c["archetype"], "palette": dict(c["palette"]),
                        "parts": dict(c.get("parts") or {})})
        pools[key] = out
    return {"kid": pools["kid"], "adult": pools["adult_villain"] + pools["adult_hero"]}


CHARACTERS = load_characters()


def avatar_pool(kind):
    """List of character dicts {id, emoji, name, hero} for 'kid' or 'adult'."""
    return CHARACTERS["kid" if kind == "kid" else "adult"]


def avatar_ids(kind):
    return {c["id"] for c in avatar_pool(kind)}


def character(kind, char_id):
    for c in avatar_pool(kind):
        if c["id"] == char_id:
            return c
    return None


# ---------------------------------------------------------------- double power-up
POWERUPS = {
    "kid": {"icon": "⭐", "name": "Ngôi Sao Anh Hùng",
            "desc": "Nhân đôi điểm câu này! Đúng: ×2 điểm. Sai: bị trừ số điểm của câu. Mỗi ván dùng 1 lần."},
    "adult": {"icon": "🔥", "name": "Lời Nguyền Nhân Đôi",
              "desc": "Đặt cược gấp đôi! Đúng: ×2 điểm. Sai: bị trừ số điểm của câu. Mỗi ván dùng 1 lần."},
}


