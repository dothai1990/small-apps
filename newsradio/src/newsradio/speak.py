"""Chuẩn hoá văn bản tiếng Việt cho TTS — thuần code, không mạng, không LLM.

Vì sao có module này: khâu chuẩn hoá trước đây chỉ tồn tại dưới dạng prompt gửi
Codex. Tắt LLM là bản tin còn nguyên "3.350 tỷ", "17/8", "2-0", "%" — TTS đọc sai
hoặc bỏ qua. Đo trên một bản tin thật: 37/72 dòng dính lỗi này.

Ranh giới: cái gì có LUẬT thì code làm (số, ngày, giờ, đơn vị, ký hiệu, viết tắt).
Cách đọc một tên riêng lạ thì KHÔNG có luật — "Ghalibaf" không suy ra được. Những
tên hay gặp nằm trong FOREIGN; ngoài đó để nguyên. Để nguyên một tên còn hơn bịa
âm sai cho mọi tên.

Thứ tự các bước là có chủ ý, xem chú thích trong normalize().
"""
import re
import unicodedata

# ------------------------------------------------------------------ đọc số

_DIGIT = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")
_SCALE = ("", " nghìn", " triệu", " tỷ")


def _under_thousand(n: int, force_hundreds: bool) -> str:
    """0..999. force_hundreds: nhóm đứng sau nhóm lớn hơn thì phải đọc đủ
    'không trăm' — 1.005 là 'một nghìn không trăm linh năm', không phải
    'một nghìn năm'."""
    tram, du = divmod(n, 100)
    chuc, dv = divmod(du, 10)
    out = []
    if tram or force_hundreds:
        out.append(_DIGIT[tram] + " trăm")
    if chuc == 0:
        if dv:
            if tram or force_hundreds:
                out.append("linh")
            out.append(_DIGIT[dv])
    elif chuc == 1:
        out.append("mười")
        if dv == 5:
            out.append("lăm")
        elif dv:
            out.append(_DIGIT[dv])
    else:
        out.append(_DIGIT[chuc] + " mươi")
        if dv == 1:
            out.append("mốt")          # hai mươi mốt, không phải 'hai mươi một'
        elif dv == 4:
            out.append("tư")           # hai mươi tư — cách nói của phát thanh
        elif dv == 5:
            out.append("lăm")          # 'năm' sau 'mươi' nghe thành 'nằm'
        elif dv:
            out.append(_DIGIT[dv])
    return " ".join(out)


def read_int(n: int) -> str:
    """Số nguyên thành chữ. Âm và số rất lớn đều xử lý được."""
    if n < 0:
        return "âm " + read_int(-n)
    if n == 0:
        return "không"
    # Tách thành các nhóm 3 chữ số, nhóm thấp trước.
    groups = []
    while n:
        n, r = divmod(n, 1000)
        groups.append(r)
    if len(groups) > len(_SCALE):
        # Vượt 'tỷ' thì gộp phần cao lại rồi đọc 'tỷ' — 1.000 tỷ, không phải 'nghìn tỷ tỷ'.
        high = 0
        for g in reversed(groups[len(_SCALE) - 1:]):
            high = high * 1000 + g
        groups = groups[:len(_SCALE) - 1] + [high]
    parts = []
    top = len(groups) - 1
    for i in range(top, -1, -1):
        if groups[i] == 0 and i != top:
            continue                    # nhóm rỗng ở giữa thì bỏ, trừ nhóm cao nhất
        if i == top and groups[i] >= 1000:
            parts.append(read_int(groups[i]) + _SCALE[i])
        else:
            parts.append(_under_thousand(groups[i], force_hundreds=(i != top))
                         + _SCALE[i])
    return " ".join(p for p in parts if p.strip())


def read_decimal(text: str) -> str:
    """'3,5' → 'ba phẩy năm'. Phần thập phân đọc từng chữ số như tiếng Việt vẫn đọc."""
    whole, _, frac = text.partition(",")
    out = read_int(int(whole or 0))
    if frac:
        out += " phẩy " + " ".join(_DIGIT[int(c)] for c in frac if c.isdigit())
    return out


def read_number(token: str) -> str:
    """Một cụm số nguyên văn như trong bài báo: '3.350', '3,5', '1.234,56'."""
    t = token.strip()
    # Dấu chấm là phân cách nghìn trong cách viết Việt; dấu phẩy là thập phân.
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", t):
        t = t.replace(".", "")
    elif re.fullmatch(r"\d+\.\d+", t) and not re.fullmatch(r"\d{1,3}\.\d{3}", t):
        t = t.replace(".", ",")         # '3.5' kiểu Anh — hiếm, coi là thập phân
    else:
        t = t.replace(".", "")
    return read_decimal(t) if "," in t else read_int(int(t or 0))


# ------------------------------------------------------------- bảng tra sẵn

# Chữ cái đọc theo tên trong bảng chữ cái — dùng cho từ viết tắt (UAV, BIDV).
# MỘT âm tiết mỗi chữ. Bản đầu ghi "en nờ", "em mờ", "e lờ" nên EVN đọc thành
# "e vê en nờ" — bốn âm tiết cho ba chữ cái, nghe như đọc vấp.
_LETTER = {
    "A": "a", "B": "bê", "C": "xê", "D": "dê", "Đ": "đê", "E": "e", "F": "ép",
    "G": "giê", "H": "hát", "I": "i", "J": "gi", "K": "ca", "L": "lờ",
    "M": "mờ", "N": "nờ", "O": "o", "P": "pê", "Q": "quy", "R": "rờ",
    "S": "ét", "T": "tê", "U": "u", "V": "vê", "W": "vê kép", "X": "ích",
    "Y": "i", "Z": "dét",
}
# Tên viết tắt của người Việt đọc kiểu phụ âm + 'ờ', không đọc dấu chấm:
# "N.M.Ph." thành "en mờ phờ". Khác hẳn cách đọc từ viết tắt ở trên.
_INITIAL = {
    "B": "bờ", "C": "cờ", "D": "dờ", "Đ": "đờ", "G": "gờ", "H": "hờ",
    "K": "khờ", "L": "lờ", "M": "mờ", "N": "en", "P": "pờ", "Q": "quờ",
    "R": "rờ", "S": "sờ", "T": "tờ", "V": "vờ", "X": "xờ",
    "CH": "chờ", "GH": "gờ", "KH": "khờ", "NG": "ngờ", "NGH": "ngờ",
    "NH": "nhờ", "PH": "phờ", "TH": "thờ", "TR": "trờ", "GI": "giờ", "QU": "quờ",
}

# Viết tắt có cách đọc quy ước, hoặc nên bung ra cho người nghe hiểu ngay.
ACRONYM = {
    "TTXVN": "Thông tấn xã Việt Nam", "VTV": "vê tê vê", "VOV": "vê o vê",
    "GPMB": "giải phóng mặt bằng", "UBND": "Uỷ ban nhân dân",
    "HĐND": "Hội đồng nhân dân", "TAND": "Toà án nhân dân",
    "VKSND": "Viện kiểm sát nhân dân", "CSGT": "cảnh sát giao thông",
    "PCCC": "phòng cháy chữa cháy", "BHXH": "bảo hiểm xã hội",
    "BHYT": "bảo hiểm y tế", "GDP": "giê đê pê", "CPI": "xê pê i",
    "USD": "đô la Mỹ", "EUR": "ơ rô", "VND": "đồng", "ATM": "a tê em",
    "COVID": "cô vít", "AI": "ây ai", "UAV": "u a vê", "GPS": "giê pê ét",
    "SIM": "sim", "TP": "thành phố", "HCM": "Hồ Chí Minh",
    "TPHCM": "Thành phố Hồ Chí Minh", "THPT": "trung học phổ thông",
    "THCS": "trung học cơ sở", "ĐH": "đại học", "CĐ": "cao đẳng",
    "NĐ": "nghị định", "QĐ": "quyết định", "TT": "thông tư",
    "KCN": "khu công nghiệp", "BOT": "bê o tê", "ODA": "o đê a",
    "FDI": "ép đê i", "WHO": "vê kép hát o", "WTO": "vê kép tê o",
    # Viết tắt TIẾNG VIỆT phải BUNG RA CHỮ, đánh vần thì người nghe không hiểu:
    # "CLB" từng đọc thành "xê e lờ bê" trong một bản tin thật.
    "CLB": "câu lạc bộ", "HLV": "huấn luyện viên", "VĐV": "vận động viên",
    "CĐV": "cổ động viên", "DN": "doanh nghiệp", "HĐQT": "hội đồng quản trị",
    "BCH": "ban chấp hành", "CAND": "công an nhân dân",
    "QĐND": "quân đội nhân dân", "BĐS": "bất động sản",
    "TNHH": "trách nhiệm hữu hạn", "CTCP": "công ty cổ phần",
    "GTVT": "giao thông vận tải", "NHNN": "ngân hàng nhà nước",
    "ATGT": "an toàn giao thông", "KHCN": "khoa học công nghệ",
    "PGS": "phó giáo sư", "ThS": "thạc sĩ", "TTCK": "thị trường chứng khoán",
    "SGK": "sách giáo khoa", "HTX": "hợp tác xã", "NSNN": "ngân sách nhà nước",
    "CEO": "tổng giám đốc", "RON": "rôn", "VF": "vê ép",
    # Thương hiệu và tổ chức hay gặp, đọc theo quy ước quen tai:
    "SJC": "ét giây xi", "PNJ": "pê en giây", "DOJI": "đô gi",
    "VETC": "vê tê xê", "BIDV": "bê i đê vê", "MSB": "mờ ét bê",
    "EVN": "e vê nờ", "FPT": "ép pê tê", "FIFA": "phi pha", "BBC": "bê bê xê",
    "ADN": "a đê nờ",
    "UAE": "u a e", "ASEAN": "a xê an", "APEC": "a pếc", "EU": "e u", "UN": "liên hợp quốc",
    "NATO": "na tô", "IMF": "i em ép", "ADB": "a đê bê",
}

# Tên riêng nước ngoài hay gặp trong bản tin Việt. Ngoài bảng này thì để nguyên
# chứ không đoán — không có luật nào suy ra cách đọc một tên lạ.
#
# MỌI giá trị phải chia được thành âm tiết tiếng Việt đọc được — có test chặn.
# Tiếng Việt không có tổ hợp phụ âm đầu, nên "xcơ" (Moscow), "xki" (Zelensky),
# "crai" (Ukraine) làm TTS vấp hoặc đọc sai. Phá tổ hợp bằng nguyên âm đệm
# "ơ"/"ờ", đúng cách người Việt vẫn làm khi nói tên nước ngoài.
FOREIGN = {
    # Tên báo và thương hiệu Việt xuất hiện ở MỌI bản tin qua câu dẫn nguồn,
    # nên sai một lần là sai suốt cả bản tin.
    "VnExpress": "vê nờ ét xơ pờ rét", "VietnamNet": "Việt Nam nét",
    "VinFast": "Vin phát", "Vietjet": "Việt giét", "CafeF": "ca phê ép",
    "Al Jazeera": "An Gia di ra", "Channel News Asia": "Chen nồ Niu A si a",
    # CHỈ đưa CỤM ĐẦY ĐỦ vào bảng, không đưa từ Anh chung chung. Bản trước có
    # "World": "Guốt" nên "Miss World" biến thành "Miss Guốt" — hỏng hơn để nguyên.
    "The Guardian": "Ga đi ân", "Nikkei Asia": "Ních kây A si a",
    "New York Times": "Niu Oóc Thai mờ", "BBC World": "bê bê xê Uôn",
    "Miss World": "Hoa hậu Thế giới", "Miss Universe": "Hoa hậu Hoàn vũ",
    "Vietnam Airlines": "Việt Nam E lai", "World Cup": "Guốt Cắp",
    # Từ mượn đã quen tai, có cách viết tiếng Việt chuẩn:
    "video": "vi đê ô", "game": "gêm", "container": "công ten nơ",
    "laptop": "láp tốp", "smartphone": "xì mát phôn", "internet": "in tơ nét",
    "Moscow": "Mát xơ cơ va", "Washington": "Oa sinh tơn", "London": "Luân Đôn",
    "Paris": "Pa ri", "Berlin": "Béc lin", "Tokyo": "Tô ky ô",
    "Seoul": "Xê un", "Beijing": "Bắc Kinh", "New York": "Niu Oóc",
    "Ukraine": "U cờ rai na", "Iran": "I ran", "Iraq": "I rắc",
    "Israel": "Ít xơ ra en", "Gaza": "Ga da", "Syria": "Xy ri",
    "Palestine": "Pa le xơ tin", "Lebanon": "Li băng", "Yemen": "Y ê men",
    "Qatar": "Ca ta", "Dubai": "Đu bai", "Singapore": "Xinh ga po",
    "Malaysia": "Ma lai xi a", "Indonesia": "In đô nê xi a",
    "Thailand": "Thái Lan", "Philippines": "Phi líp pin",
    "Trump": "Trăm", "Biden": "Bai đơn", "Putin": "Pu tin",
    "Zelensky": "Dê len xơ ki", "Macron": "Ma cờ rông", "Netanyahu": "Nê tan ya hu",
    "Google": "Gu gồ", "Facebook": "Phây búc", "YouTube": "Diu túp",
    "TikTok": "Tích tốc", "Apple": "Áp bồ", "iPhone": "ai phôn",
    "Samsung": "Sam sung", "Microsoft": "Mai cờ rô sốp", "Amazon": "A ma dôn",
    "Tesla": "Tét la", "Toyota": "Tô y ô ta", "Honda": "Hon đa",
    "Arsenal": "Ác xơ nan", "Chelsea": "Chen xi", "Liverpool": "Li vơ pun",
    "Barcelona": "Bác xơ lô na", "Real Madrid": "Rê an Ma đờ rít",
    "Manchester": "Man chét xơ tơ", "Bayern": "Bai ơn", "Juventus": "Giu ven tút",
    "Messi": "Mét xi", "Ronaldo": "Rô nan đô", "Neymar": "Nây ma",
}

# Đơn vị dính liền số. Đọc đủ chữ, không để TTS tự đoán ký hiệu.
UNIT = [
    ("km/h", "ki lô mét trên giờ"), ("m/s", "mét trên giây"),
    ("kWh", "ki lô oát giờ"), ("MWh", "mê ga oát giờ"), ("MW", "mê ga oát"),
    ("kW", "ki lô oát"), ("km²", "ki lô mét vuông"), ("km2", "ki lô mét vuông"),
    ("m²", "mét vuông"), ("m2", "mét vuông"), ("m³", "mét khối"),
    ("m3", "mét khối"), ("cm²", "xăng ti mét vuông"), ("mm", "mi li mét"),
    ("cm", "xăng ti mét"), ("km", "ki lô mét"), ("kg", "ki lô gam"),
    ("mg", "mi li gam"), ("ha", "héc ta"), ("GB", "gi ga bai"),
    ("TB", "tê ra bai"), ("MB", "mê ga bai"), ("°C", "độ C"), ("℃", "độ C"),
    ("%", "phần trăm"),
]

# Số La Mã: chỉ đổi khi có TỪ DẪN đứng trước. Không có điều kiện đó thì "I", "V",
# "X" đứng lẻ (tên viết tắt, ký hiệu) sẽ bị đọc thành số. "khóa XI" từng bị đánh
# vần thành "i i" trong bản tin thật.
_ROMAN_CUE = (r"(khóa|khoá|lần thứ|thứ|kỳ|kì|thế kỷ|thế kỉ|quý|đợt|vòng|chương|"
              r"phần|mục|tập|cấp|hạng|nhóm|loại|giai đoạn|Đại hội|đại hội)")
_ROMAN = re.compile(_ROMAN_CUE + r"\s+([IVXLCDM]{1,8})\b", re.IGNORECASE)
_ROMAN_VAL = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def roman_to_int(s: str) -> int:
    tong, truoc = 0, 0
    for c in reversed(s.upper()):
        v = _ROMAN_VAL.get(c, 0)
        tong += v if v >= truoc else -v
        truoc = max(truoc, v)
    return tong


def _romans(text: str) -> str:
    def sub(m):
        n = roman_to_int(m.group(2))
        return f"{m.group(1)} {read_int(n)}" if 0 < n < 4000 else m.group(0)
    return _ROMAN.sub(sub, text)


_MONTH_ORD = {1: "một", 2: "hai", 3: "ba", 4: "tư", 5: "năm", 6: "sáu",
              7: "bảy", 8: "tám", 9: "chín", 10: "mười", 11: "mười một",
              12: "mười hai"}


# ------------------------------------------------------------------ luật

_URL = re.compile(r"https?://\S+|\bwww\.\S+")
_MD = re.compile(r"\*\*|__|\*|`|^#{1,6}\s*", re.MULTILINE)
# Biển số xe, số hiệu văn bản, mã hồ sơ: người nghe radio không ghi lại được,
# đọc ra chỉ làm câu dài. Bỏ hẳn rồi dọn dấu câu thừa.
_PLATE = re.compile(r"\b\d{2}[A-Z]{1,2}\d?[-\s]?\d{3}\.?\d{2}\b")
_DOCNO = re.compile(r"\b\d+/\d{4}/[A-ZĐ]+(?:-[A-ZĐ]+)*\b")

_DATE_CUE = re.compile(r"(ngày|sáng|trưa|chiều|tối|đêm|hôm|rạng|từ|đến|vào)\s*$",
                       re.IGNORECASE)
# Với gạch ngang phải dùng bộ từ dẫn HẸP HƠN: "từ", "đến", "vào" báo hiệu một
# KHOẢNG chứ không phải ngày — "Từ 2-3 người bị thương" không phải ngày 2 tháng 3.
_DATE_CUE_HEP = re.compile(r"(ngày|sáng|trưa|chiều|tối|đêm|hôm|rạng)\s*$",
                           re.IGNORECASE)
# Manh mối tỷ số hiếm khi đứng ngay sát con số — "thắng Man City 3-0" có tên đội
# chen giữa. Quét lùi một cửa sổ thay vì đòi liền kề.
_SCORE_CUE = re.compile(r"(thắng|thua|hoà|hòa|tỷ số|tỉ số|dẫn|gỡ|ngược dòng|"
                        r"đánh bại|vượt qua|chung cuộc|hiệp|bàn)", re.IGNORECASE)
_SCORE_WINDOW = 45

# Nhận CẢ hai kiểu ngăn cách. Nhiều báo viết ngày bằng gạch ngang ("sáng 18-8"),
# luật cũ chỉ nhận dấu chéo nên "18-8" rơi xuống luật khoảng số và đọc thành
# "mười tám đến tám".
_DATE = re.compile(r"\b(\d{1,2})([-/])(\d{1,2})(?:\2(\d{4}))?\b")
_TIME_H = re.compile(r"\b(\d{1,2})h(\d{2})?\b")
_TIME_C = re.compile(r"\b(\d{1,2}):(\d{2})\b")
# Nhận tới 4 chữ số để bắt cả khoảng năm ("nhiệm kỳ 2026-2031"). Trần 3 chữ số cũ
# làm khoảng năm rơi ra ngoài, rồi bước gỡ gạch ngang nuốt luôn chữ nối.
_PAIR = re.compile(r"\b(\d{1,4})\s*[-–]\s*(\d{1,4})\b")
_INITIALS = re.compile(r"\b((?:[A-ZĐ][a-zđ]{0,2}\.){2,})")
_UPPER = re.compile(r"\b([A-ZĐ][A-ZĐ0-9]{1,7})\b")
_NUM_TOK = re.compile(r"\d[\d.,]*\d|\d")


def _strip_noise(text: str) -> str:
    text = _URL.sub(" ", text)
    text = _MD.sub("", text)
    text = _DOCNO.sub(" ", text)
    text = _PLATE.sub(" ", text)
    return text


def _dates(text: str) -> str:
    def sub(m):
        d, sep = int(m.group(1)), m.group(2)
        mo, y = int(m.group(3)), m.group(4)
        truoc = text[:m.start()]
        co_dan = bool((_DATE_CUE_HEP if sep == "-" else _DATE_CUE).search(truoc))
        hop_le = 1 <= d <= 31 and 1 <= mo <= 12
        # Với gạch ngang phải chặt hơn: "3-0" là tỷ số, "15-20" là khoảng giá.
        # Chỉ nhận là ngày khi có từ dẫn, hoặc ngày lớn hơn 12 nên không thể là
        # vế đầu của một tỷ số hay khoảng thông thường.
        is_date = hop_le and (co_dan or d > 12)
        if not is_date:
            if sep == "-":
                return m.group(0)      # nhường cho luật tỷ số / khoảng
            # Dấu chéo mà không phải ngày thì là phân số: "2/3 số hộ dân".
            return f"{read_int(d)} phần {read_int(mo)}"
        out = f"{read_int(d)} tháng {_MONTH_ORD[mo]}"
        if y:
            out += f" năm {read_int(int(y))}"
        return out
    return _DATE.sub(sub, text)


def _times(text: str) -> str:
    def h(m):
        gio, phut = int(m.group(1)), m.group(2)
        if gio > 23:
            return m.group(0)
        out = f"{read_int(gio)} giờ"
        if phut and int(phut):
            out += f" {read_int(int(phut))} phút"
        return out
    text = _TIME_H.sub(h, text)

    def c(m):
        gio, phut = int(m.group(1)), int(m.group(2))
        if gio > 23 or phut > 59:
            return m.group(0)
        return f"{read_int(gio)} giờ" + (f" {read_int(phut)} phút" if phut else "")
    return _TIME_C.sub(c, text)


def _pairs(text: str) -> str:
    """'3-0' sau từ chỉ thắng thua là tỷ số; còn lại là khoảng '2-3 người'."""
    def sub(m):
        a, b = int(m.group(1)), int(m.group(2))
        if _SCORE_CUE.search(text[max(0, m.start() - _SCORE_WINDOW):m.start()]):
            return f"{read_int(a)} {read_int(b)}"
        return f"{read_int(a)} đến {read_int(b)}"
    return _PAIR.sub(sub, text)


# Khoảng ngày kiểu "18 - 20/8/2026". Phải chạy TRƯỚC luật ngày, nếu không luật
# ngày ăn mất "20/8/2026" và vế "18 -" còn trơ lại một gạch nối vô nghĩa.
_DATE_RANGE = re.compile(r"\b(\d{1,2})\s*[-–]\s*(?=(\d{1,2})[-/](\d{1,2}))")


def _date_ranges(text: str) -> str:
    def sub(m):
        d1, d2, mo = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if not (1 <= d1 <= 31 and 1 <= d2 <= 31 and 1 <= mo <= 12):
            return m.group(0)
        return f"{read_int(d1)} đến "
    return _DATE_RANGE.sub(sub, text)


# Mã trộn chữ và số: VN10, VF5, K20, E5RON92, A95. Không được tách rời — bước
# đọc số trần biến "VN10" thành "VNmười" và "E5RON92" thành "EnămRONchín mươi hai",
# những cụm TTS không đọc nổi. Bắt cả dạng chữ-số-chữ-số xen kẽ.
_CODE = re.compile(r"\b(?=[A-Za-zĐđ]*\d)(?=\d*[A-Za-zĐđ])(?:[A-Za-zĐđ]|\d){2,12}\b")
_CODE_PHAN = re.compile(r"[A-Za-zĐđ]+|\d+")


# Đơn vị đứng MỘT MÌNH, không có số ngay trước: "giá mỗi m2", "tính trên km2".
_UNIT_ALONE = [(u, w) for u, w in UNIT if u[0].isalpha()]


def _initials(text: str) -> str:
    def sub(m):
        parts = [x for x in m.group(1).split(".") if x]
        return " ".join(_INITIAL.get(x.upper(), _LETTER.get(x[:1].upper(), x))
                        for x in parts)
    return _INITIALS.sub(sub, text)


def _acronyms(text: str) -> str:
    def sub(m):
        w = m.group(1)
        if w in ACRONYM:
            return ACRONYM[w]
        # Chỉ đánh vần từ NGẮN. "BIGBANG" đánh vần ra thành tràng vô nghĩa,
        # để nguyên còn hơn.
        if len(w) <= 4 and w.isalpha():
            return " ".join(_LETTER.get(c, c) for c in w)
        return w
    return _UPPER.sub(sub, text)


def _foreign(text: str) -> str:
    # Cụm DÀI trước: "New York Times" phải khớp trước "New York".
    for name in sorted(FOREIGN, key=len, reverse=True):
        text = re.sub(r"\b" + re.escape(name) + r"\b", FOREIGN[name], text)
    return text


def _units(text: str) -> str:
    for sym, words in UNIT:
        # Chỉ đổi khi dính ngay sau một con số — tránh "ha" khớp trong "cha", "nhà".
        text = re.sub(r"(\d[\d.,]*)\s*" + re.escape(sym)
                      + r"(?![\w²³])",
                      lambda m, w=words: f"{read_number(m.group(1))} {w}", text)
    return text


def _units_alone(text: str) -> str:
    for sym, words in _UNIT_ALONE:
        text = re.sub(r"(?<![\w])" + re.escape(sym) + r"(?![\w²³])",
                      words, text)
    return text


def _bare_numbers(text: str) -> str:
    return _NUM_TOK.sub(lambda m: read_number(m.group(0)), text)

def _codes(text: str) -> str:
    def doc_phan(x):
        if x.isdigit():
            return read_int(int(x))
        hoa = x.upper()
        if hoa in ACRONYM:
            return ACRONYM[hoa]
        if len(x) <= 4 and x.isupper():
            return " ".join(_LETTER.get(c, c) for c in x)
        return x

    def sub(m):
        # GHÉP bằng dấu cách. Thay tại chỗ thì "VN34" ra "vê nờba mươi tư" —
        # dính liền thành một cụm không đọc được, tệ hơn cả lúc chưa sửa.
        return " ".join(doc_phan(x) for x in _CODE_PHAN.findall(m.group(0)))
    return _CODE.sub(sub, text)

_SYMBOL = [("&", " và "), ("+", " cộng "), ("@", " a còng "), ("~", " khoảng "),
           ("×", " nhân "), ("÷", " chia "), ("±", " cộng trừ "), ("°", " độ ")]


# "600 đồng/lít", "295 triệu đồng/mét vuông": dấu gạch chéo giữa hai CHỮ nghĩa là
# "mỗi". Chỉ chạy sau khi ngày tháng và đơn vị đã xử xong, nếu không "20/8" cũng
# dính. Đơn vị ghép sẵn như km/h đã có cách đọc riêng trong bảng UNIT.
_SLASH_CHU = re.compile(r"(?<=[^\W\d_])\s*/\s*(?=[^\W\d_])", re.UNICODE)


def _slashes(text: str) -> str:
    return _SLASH_CHU.sub(" mỗi ", text)


def _symbols(text: str) -> str:
    for sym, words in _SYMBOL:
        text = text.replace(sym, words)
    return text


# Gạch ngang nối âm tiết: bỏ, thay bằng khoảng trắng.
# Chặn bằng CODE chứ không chỉ dặn trong prompt — đo thật cho thấy Codex mặc
# định viết "Ác-xê-nan", "Wem-bơ-li" dù prompt đã cấm. Và với chữ số đọc thành
# chữ thì gạch ngang còn dễ làm đọc nhầm ranh giới từ.
# Chỉ đụng gạch ngang nằm GIỮA HAI CHỮ CÁI: lúc này số đã thành chữ hết rồi,
# nhưng giữ điều kiện đó cho chắc, phòng khi thứ tự các bước thay đổi.
_JOIN_HYPHEN = re.compile(r"(?<=[^\W\d_])[-‐‑–]+(?=[^\W\d_])", re.UNICODE)


def strip_syllable_hyphens(text: str) -> str:
    return _JOIN_HYPHEN.sub(" ", text or "")


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\s+([,.;:!?])", r"\1", text)
    text = re.sub(r"([,;:])\s*(?=[,.;:])", "", text)     # dấu câu dính nhau
    text = re.sub(r"\(\s*\)", "", text)
    return text.strip()


def normalize(text: str) -> str:
    """Văn bản tiếng Việt bất kỳ thành bản TTS đọc được.

    Thứ tự CÓ CHỦ Ý: ngày/giờ/tỷ số/đơn vị phải chạy TRƯỚC bước đọc số trần,
    nếu không '17/8' đã thành 'mười bảy trên tám' rồi thì không cứu lại được.
    Tên riêng và viết tắt chạy trước nữa, vì bảng tra chứa cả chữ lẫn số.
    """
    t = _strip_noise(text)
    t = _foreign(t)
    t = _initials(t)
    t = _romans(t)          # trước _acronyms, nếu không "XI" bị đánh vần
    t = _acronyms(t)
    t = _date_ranges(t)     # trước _dates, xem chú thích ở _DATE_RANGE
    t = _dates(t)
    t = _times(t)
    t = _pairs(t)
    t = _units(t)
    t = _units_alone(t)     # trước _codes: "m2" là đơn vị, không phải mã
    t = _codes(t)           # trước _bare_numbers, nếu không "VN10" thành "VNmười"
    t = _slashes(t)         # sau đơn vị: km/h có cách đọc riêng, đừng đụng vào
    t = _bare_numbers(t)
    t = _symbols(t)
    t = strip_syllable_hyphens(t)
    return _tidy(t)


_SPOKEN = re.compile(r"^(\[VOICE:\s*\w+\]\s*)(.*?)(\s*<!--.*?-->)?$")


def normalize_script(script: str) -> tuple:
    """Chuẩn hoá đúng phần LỜI của kịch bản, giữ nguyên nhãn [MUSIC]/[PAUSE]
    và chú thích nguồn ở cuối dòng. Trả (kịch bản mới, thống kê)."""
    out, changed = [], 0
    for ln in script.splitlines():
        m = _SPOKEN.match(ln) if ln.startswith("[VOICE") else None
        if not m:
            out.append(ln)
            continue
        new = normalize(m.group(2))
        if new != m.group(2):
            changed += 1
        out.append(f"{m.group(1)}{new}{m.group(3) or ''}")
    return "\n".join(out) + "\n", {"changed": changed}


# ------------------------------------------- kiểm tra âm tiết thuần Việt

# Phụ âm đầu hợp lệ của tiếng Việt. Xếp dài trước để khớp 'ngh' trước 'ng'.
_ONSET = ("ngh", "ng", "nh", "ch", "gh", "gi", "kh", "ph", "th", "tr", "qu",
          "b", "c", "d", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x")
# Phụ âm cuối hợp lệ. Ngoài danh sách này thì âm tiết không đọc được.
_CODA = ("ngh", "ng", "nh", "ch", "c", "m", "n", "p", "t")
_VOWELS = set("aeiouy")


def is_vietnamese_syllable(s: str) -> bool:
    """Âm tiết này người Việt đọc được không.

    Vì sao cần: phiên âm hay đẻ ra những cụm như "xki" (Zelensky), "xcơ"
    (Moscow) — tiếng Việt không có tổ hợp phụ âm đầu, nên TTS vấp hoặc đọc sai.

    PHẢI QUAY LUI khi thử phụ âm đầu và phụ âm cuối. Bản đầu tiên chỉ khớp dài
    nhất rồi thôi, nên "gì" bị ăn hết thành phụ âm đầu "gi", không còn nguyên âm,
    và một từ thuần Việt bị báo là không đọc được. "gi" chỉ là phụ âm đầu khi
    còn nguyên âm theo sau (gia, giếng); đứng một mình thì đó là "g" + "i".

    Bỏ dấu trước khi xét: dấu thanh và dấu phụ không đổi cấu trúc âm tiết.
    """
    w = _deaccent(s).lower().strip()
    if not w or not w.isalpha():
        return False
    if len(w) == 1:
        return True          # chữ cái đơn lẻ: TTS đọc theo tên chữ, không vấp
    for on in ("",) + _ONSET:
        if on and not w.startswith(on):
            continue
        rest = w[len(on):]
        for co in ("",) + _CODA:
            if co and not rest.endswith(co):
                continue
            nuc = rest[:len(rest) - len(co)] if co else rest
            if nuc and all(c in _VOWELS for c in nuc):
                return True
    return False

def _deaccent(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if unicodedata.category(c) != "Mn")


def unreadable_syllables(text: str) -> list:
    """Những âm tiết trong text mà tiếng Việt không đọc được."""
    return [w for w in re.findall(r"[^\W\d_]+", text, re.UNICODE)
            if len(w) > 1 and not is_vietnamese_syllable(w)]
