"""Bộ chuẩn hoá TTS thuần code. Không có test nào ở đây được chạm tới mạng
hay LLM — đó chính là điểm tồn tại của module này."""
import re

import pytest

from newsradio import speak


@pytest.mark.parametrize("n,mong_doi", [
    (0, "không"), (5, "năm"), (10, "mười"), (11, "mười một"),
    (15, "mười lăm"),                       # 'năm' sau 'mười' nghe thành 'nằm'
    (21, "hai mươi mốt"),                   # 'mốt', không phải 'một'
    (24, "hai mươi tư"),
    (25, "hai mươi lăm"),
    (101, "một trăm linh một"),
    (1005, "một nghìn không trăm linh năm"),  # nhóm giữa rỗng vẫn phải đọc đủ
    (3350, "ba nghìn ba trăm năm mươi"),
    (1000000, "một triệu"),
    (2500000000, "hai tỷ năm trăm triệu"),
])
def test_doc_so_nguyen(n, mong_doi):
    assert speak.read_int(n) == mong_doi


def test_so_am_va_so_rat_lon():
    assert speak.read_int(-7) == "âm bảy"
    # Vượt 'tỷ' thì gộp lại đọc 'tỷ', không đẻ ra đơn vị không tồn tại.
    assert "tỷ" in speak.read_int(12_345_678_901)
    assert "tỷ tỷ" not in speak.read_int(10 ** 15)


def test_dau_cham_la_phan_cach_nghin_dau_phay_la_thap_phan():
    """Cách viết Việt ngược với tiếng Anh — đọc nhầm là sai 1000 lần."""
    assert speak.read_number("3.350") == "ba nghìn ba trăm năm mươi"
    assert speak.read_number("3,5") == "ba phẩy năm"
    assert speak.read_number("144,8") == "một trăm bốn mươi tư phẩy tám"


def test_ngay_thang():
    assert "mười bảy tháng tám" in speak.normalize("Sáng 17/8, hội nghị khai mạc.")
    assert "năm hai nghìn" in speak.normalize("Ngày 1/9/2026 có hiệu lực.")


def test_ngay_va_phan_so_phan_biet_bang_ngu_canh():
    """'2/3' vừa có thể là ngày vừa có thể là phân số. Ngày lớn hơn 12 thì chắc
    chắn là ngày; còn lại dựa vào từ dẫn đứng trước."""
    assert "phần ba" in speak.normalize("2/3 số hộ dân đã di dời.")
    assert "tháng ba" in speak.normalize("Ngày 2/3 tới đây.")
    assert "tháng tám" in speak.normalize("Hôm 25/8 vừa qua.")


def test_gio_phut():
    assert speak.normalize("Cháy lúc 7h20 sáng.") == "Cháy lúc bảy giờ hai mươi phút sáng."
    assert speak.normalize("Họp lúc 14h.") == "Họp lúc mười bốn giờ."
    assert speak.normalize("Khởi hành 7h00.") == "Khởi hành bảy giờ."


def test_ty_so_va_khoang_phan_biet_bang_ngu_canh():
    """'3-0' sau từ chỉ thắng thua là tỷ số; '2-3 người' là khoảng."""
    assert "ba không" in speak.normalize("Arsenal thắng Man City 3-0.")
    assert "hai đến ba" in speak.normalize("Từ 2-3 người bị thương.")


def test_manh_moi_ty_so_khong_can_dung_sat_con_so():
    """Tên đội hay chen giữa: 'thắng Man City 3-0'."""
    assert "ba không" in speak.normalize("Đội khách thắng Man City 3-0 chiều qua.")


def test_don_vi():
    assert "sáu trăm mét vuông" in speak.normalize("Xưởng rộng 600m² bị cháy.")
    assert "hai mươi lăm phần trăm" in speak.normalize("Tăng 25% so cùng kỳ.")
    assert "ki lô mét" in speak.normalize("Đoạn đường dài 12km.")


def test_don_vi_khong_khop_trong_tu_tieng_viet():
    """'ha' từng khớp trong 'cha', 'nhà' — đơn vị phải dính ngay sau con số."""
    out = speak.normalize("Người cha nhà ở gần đó.")
    assert "héc ta" not in out and out == "Người cha nhà ở gần đó."
    assert "héc ta" in speak.normalize("Cháy 30ha rừng.")


def test_ten_viet_tat_nguoi_viet_doc_lien_khong_doc_dau_cham():
    assert "en mờ phờ" in speak.normalize("Bị can N.M.Ph. bị bắt.")
    assert "chấm" not in speak.normalize("Bị can N.M.Ph. bị bắt.")


def test_viet_tat_co_quy_uoc_thi_bung_ra():
    assert "Thông tấn xã Việt Nam" in speak.normalize("TTXVN đưa tin.")
    assert "giải phóng mặt bằng" in speak.normalize("Công tác GPMB hoàn tất.")


def test_viet_tat_ngan_thi_danh_van_dai_thi_de_nguyen():
    """'BIGBANG' đánh vần ra thành tràng vô nghĩa — để nguyên còn hơn."""
    assert "u a vê" in speak.normalize("Một chiếc UAV rơi.")
    assert "BIGBANG" in speak.normalize("Vé đêm diễn của BIGBANG đã hết.")


def test_ten_nuoc_ngoai_co_trong_tu_dien_thi_phien_am():
    assert "Mát xơ cơ va" in speak.normalize("Tin từ Moscow.")
    assert "Ác xơ nan" in speak.normalize("Arsenal ra sân.")


def test_ten_la_thi_de_nguyen_chu_khong_doan():
    """Không có luật nào suy ra cách đọc 'Ghalibaf'. Bịa âm còn tệ hơn để nguyên."""
    assert "Ghalibaf" in speak.normalize("Ông Ghalibaf phát biểu.")


def test_bo_url_va_markdown():
    out = speak.normalize("Xem tại https://vnexpress.net/abc để biết thêm.")
    assert "https" not in out and "vnexpress" not in out
    assert speak.normalize("**Quan trọng** nhất") == "Quan trọng nhất"


def test_bo_bien_so_va_so_hieu_van_ban():
    """Người nghe radio không ghi lại được dãy ký tự."""
    assert "29A" not in speak.normalize("Xe 29A-123.45 gây tai nạn.")
    assert "NĐ-CP" not in speak.normalize("Theo Nghị định 168/2024/NĐ-CP.")


def test_khong_con_chu_so_nao_sot_lai():
    """Đây là lời hứa của module: sau normalize, TTS không gặp chữ số nào."""
    mau = ("Sáng 17/8, giá vàng SJC tăng 800.000 đồng lên 144,8 triệu, "
           "diện tích 600m² tăng 25%, tỷ số 3-0 lúc 7h20.")
    assert not re.search(r"\d", speak.normalize(mau))


def test_normalize_script_giu_nguyen_nhan_va_chu_thich():
    script = ("[MUSIC: sting-open]\n"
              "[VOICE: nu] Giá tăng 25%.  <!-- story:7 src:https://a.vn/x -->\n"
              "[PAUSE: 900]\n")
    out, stats = speak.normalize_script(script)
    assert "[MUSIC: sting-open]" in out and "[PAUSE: 900]" in out
    assert "<!-- story:7 src:https://a.vn/x -->" in out   # chú thích không bị đụng
    assert "hai mươi lăm phần trăm" in out and stats["changed"] == 1


def test_chay_lai_lan_hai_khong_doi_gi_them():
    """Chạy sau lượt phiên âm bằng LLM nên phải bất biến khi lặp."""
    mau = "Sáng 17/8, tăng 25% lên 144,8 triệu đồng."
    mot = speak.normalize(mau)
    assert speak.normalize(mot) == mot


# ------------------------------------------- âm tiết thuần Việt

@pytest.mark.parametrize("am", ["nan", "xơ", "va", "tốc", "nguyễn", "thương",
                                "khoảnh", "quy", "giu", "en"])
def test_am_tiet_hop_le(am):
    assert speak.is_vietnamese_syllable(am) is True, am


@pytest.mark.parametrize("am", ["xki", "xcơ", "crai", "xtin", "đrít", "brao",
                                "sting", "ju", "smith", "xra"])
def test_am_tiet_khong_doc_duoc(am):
    """Tiếng Việt không có tổ hợp phụ âm đầu — TTS gặp là vấp hoặc đọc sai."""
    assert speak.is_vietnamese_syllable(am) is False, am


def test_moi_gia_tri_trong_tu_dien_deu_doc_duoc():
    """Chặn hồi quy: bản đầu tiên của chính từ điển này có 10 mục sai
    ('Mát xcơ va', 'Dê len xki', 'U crai na'…) mà không ai phát hiện."""
    hong = []
    for bang in (speak.FOREIGN, speak.ACRONYM):
        for goc, doc in bang.items():
            xau = speak.unreadable_syllables(doc)
            if xau:
                hong.append(f"{goc} -> {doc} (âm sai: {xau})")
    assert not hong, "âm tiết không đọc được: " + "; ".join(hong)


def test_unreadable_syllables_bo_qua_tu_thuan_viet():
    assert speak.unreadable_syllables("Hà Nội mưa lớn, giao thông tê liệt") == []
    assert speak.unreadable_syllables("Dê len xki phát biểu") == ["xki"]


@pytest.mark.parametrize("am", ["gì", "gia", "giếng", "quả", "nghiêng", "khuya",
                                "uống", "yêu", "oanh"])
def test_am_tiet_kho_van_phai_nhan_dung(am):
    """Bản đầu bộ kiểm tra khớp phụ âm đầu dài nhất rồi thôi, nên 'gì' bị ăn hết
    thành 'gi' và một từ thuần Việt bị báo sai. Phải quay lui."""
    assert speak.is_vietnamese_syllable(am) is True, am


def test_bo_gach_ngang_noi_am_tiet():
    """Đo thật: Codex mặc định viết 'Ác-xê-nan', 'Wem-bơ-li' dù prompt đã cấm.
    Chặn bằng code chứ không tin vào lời dặn."""
    assert speak.normalize("Ác-xê-nan thắng Wem-bơ-li.") == "Ác xê nan thắng Wem bơ li."
    assert speak.normalize("Mát-xơ-cơ-va") == "Mát xơ cơ va"
    assert "-" not in speak.normalize("Dê-len-xơ-ki phát biểu.")


def test_gach_ngang_giua_chu_so_da_thanh_chu_cung_bi_bo():
    """Với chữ số đọc thành chữ, gạch ngang làm đọc nhầm ranh giới từ."""
    assert speak.normalize("Tỷ số 3-0 nghiêng về đội khách, thắng 3-0.") \
        .count("-") == 0


def test_khoang_so_van_doc_dung_sau_khi_bo_gach():
    assert "hai đến ba" in speak.normalize("Từ 2-3 người bị thương.")


# ------------------------------------- lỗi tìm ra khi soi bản tin thật 19/8

def test_viet_tat_tieng_viet_bung_ra_chu_khong_danh_van():
    """'CLB' từng đọc thành 'xê e lờ bê' trong bản tin thật — nghe không hiểu gì."""
    assert "câu lạc bộ" in speak.normalize("Đối thủ của CLB Công an Hà Nội.")
    assert "huấn luyện viên" in speak.normalize("HLV tuyển Thái Lan phát biểu.")
    assert "hội đồng quản trị" in speak.normalize("Cuộc họp HĐQT sáng nay.")


def test_ten_chu_cai_chi_mot_am_tiet():
    """Bản đầu ghi 'en nờ', 'em mờ' nên EVN đọc thành bốn âm tiết cho ba chữ cái."""
    assert speak._LETTER["N"] == "nờ" and speak._LETTER["M"] == "mờ"
    assert speak._LETTER["L"] == "lờ" and speak._LETTER["R"] == "rờ"


def test_so_la_ma_sau_tu_dan():
    assert "khóa mười một" in speak.normalize("Hội Nhạc sĩ Việt Nam khóa XI.")
    assert "lần thứ hai" in speak.normalize("Đại hội lần thứ II.")
    assert "thế kỷ hai mươi mốt" in speak.normalize("Bước sang thế kỷ XXI.")


def test_so_la_ma_khong_co_tu_dan_thi_de_nguyen():
    """'I', 'V', 'X' đứng lẻ là tên viết tắt hoặc ký hiệu, không phải số."""
    assert "một" not in speak.normalize("Xe VinFast VF ba ra mắt.")
    assert speak.roman_to_int("XI") == 11 and speak.roman_to_int("IX") == 9
    assert speak.roman_to_int("XXI") == 21 and speak.roman_to_int("MCMXC") == 1990


def test_khoang_nam_giu_duoc_chu_noi():
    """Trần 3 chữ số cũ làm '2026-2031' rơi ra ngoài, rồi bước gỡ gạch ngang
    nuốt luôn chữ nối, thành hai con số dính nhau không rõ quan hệ."""
    ra = speak.normalize("Nhiệm kỳ 2026-2031 có nhiều thay đổi.")
    assert "đến" in ra and "-" not in ra


def test_khong_con_ky_tu_dieu_khien_trong_ma_nguon():
    """Một heredoc từng biến '\b' thành ký tự backspace thật nằm trong regex —
    nhìn mắt thường không thấy, chỉ biểu hiện là regex im lặng không khớp."""
    import inspect
    src = inspect.getsource(speak)
    xau = [hex(ord(c)) for c in src if ord(c) < 32 and c not in "\n\t"]
    assert not xau, f"ký tự điều khiển lọt vào mã nguồn: {xau}"


def test_ngay_viet_bang_gach_ngang():
    """Nhiều báo viết 'sáng 18-8'. Luật cũ chỉ nhận dấu chéo nên nó rơi xuống
    luật khoảng số và đọc thành 'mười tám đến tám'."""
    assert "mười tám tháng tám" in speak.normalize("Tin tức sáng 18-8, Quốc hội họp.")
    assert "hai mươi lăm tháng chín" in speak.normalize("Hạn chót 25-9 năm nay.")


def test_gach_ngang_van_la_ty_so_va_khoang_khi_khong_phai_ngay():
    assert "ba không" in speak.normalize("Arsenal thắng Man City 3-0.")
    assert "mười lăm đến hai mươi" in speak.normalize("Giá 15-20 triệu đồng.")
    assert "hai đến ba" in speak.normalize("Từ 2-3 người bị thương.")


def test_don_vi_dung_mot_minh_khong_co_so_truoc():
    """'mỗi m2' từng đọc thành 'mỗi mhai': luật đơn vị đòi có số ngay trước,
    không khớp, rồi bước đọc số trần cắt lấy chữ '2'."""
    assert "mỗi mét vuông" in speak.normalize("Giá cao nhất 170 triệu đồng mỗi m2.")
    assert "trên ki lô mét vuông" in speak.normalize("Mật độ tính trên km2.")


def test_ma_kem_so_khong_bi_tach_doi():
    """'VN10' từng thành 'VNmười' — một cụm TTS không đọc nổi."""
    assert "vê nờ mười" in speak.normalize("Vụ án ma túy VN10.")
    assert "vê nờ ba mươi tư" in speak.normalize("Chuyến bay VN34 tại Munich.")
    assert "VN" not in speak.normalize("Chuyến bay VN34.")


def test_khoang_ngay_giu_duoc_chu_noi():
    """'18 - 20/8/2026': luật ngày ăn mất vế sau, để lại gạch nối trơ trọi."""
    ra = speak.normalize("Ba ngày vàng 18 - 20/8/2026, khách săn vé.")
    assert "mười tám đến hai mươi tháng tám" in ra
    assert "-" not in ra and "–" not in ra


def test_khong_thay_the_tu_anh_chung_chung():
    """Bản trước có 'World' -> 'Guốt' nên 'Miss World' thành 'Miss Guốt' — hỏng
    hơn để nguyên. Bảng chỉ được chứa CỤM ĐẦY ĐỦ."""
    for tu in ("World", "News", "Times", "Asia", "City", "United"):
        assert tu not in speak.FOREIGN, f"{tu} quá chung chung để tra thẳng"
    assert "Hoa hậu Thế giới" in speak.normalize("Những sắc màu năm châu Miss World.")


def test_cum_ten_bao_day_du_van_doc_duoc():
    for ten in ("The Guardian", "Nikkei Asia", "New York Times", "BBC World"):
        ra = speak.normalize(f"Theo {ten}, sự việc đang được điều tra.")
        assert not speak.unreadable_syllables(ra), f"{ten} -> {ra}"


# ------------------- lỗi lộ ra khi chạy gói trên "máy mới" 20/8

def test_ma_tron_chu_va_so_xen_ke():
    """'E5RON92' từng đọc thành 'EnămRONchín mươi hai' — luật cũ chỉ bắt dạng
    CHỮ-rồi-SỐ, không bắt được chữ-số-chữ-số xen kẽ."""
    ra = speak.normalize("Xăng E5RON92 tăng giá.")
    assert "e năm rôn chín mươi hai" in ra
    assert "RON" not in ra and "92" not in ra


def test_cac_phan_cua_ma_phai_cach_nhau():
    """Thay tại chỗ thì 'VN34' ra 'vê nờba mươi tư', dính liền không đọc được."""
    assert "vê nờ ba mươi tư" in speak.normalize("Chuyến bay VN34.")
    assert "vê ép ba" in speak.normalize("Xe VF3 ra mắt.")


def test_gach_cheo_giua_hai_chu_doc_la_moi():
    assert "đồng mỗi lít" in speak.normalize("Tăng 600 đồng/lít.")
    assert "đồng mỗi mét vuông" in speak.normalize("Giá 295 triệu đồng/m2.")


def test_don_vi_ghep_san_khong_bi_luat_gach_cheo_dung_vao():
    """km/h đã có cách đọc riêng trong bảng đơn vị, đừng biến thành 'mỗi'."""
    assert "ki lô mét trên giờ" in speak.normalize("Xe chạy 80 km/h.")
    assert "mỗi giờ" not in speak.normalize("Xe chạy 80 km/h.")


def test_ngay_thang_khong_bi_luat_gach_cheo_an_mat():
    assert "hai mươi tháng tám" in speak.normalize("Kể từ 15h ngày 20/8.")
