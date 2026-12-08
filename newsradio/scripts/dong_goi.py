"""Đóng gói bản sẵn sàng chép sang máy khác.

    python scripts/dong_goi.py [--out THU_MUC]

Chỉ chép thứ CẦN để chạy. Ba thứ tuyệt đối không chép, vì chúng là dữ liệu của
riêng máy này và cộng lại gần một gigabyte:

    audio/cache/     852 MB giọng đã tổng hợp — máy mới tự sinh lại
    data/            48 MB cơ sở dữ liệu tin — máy mới tự quét lại
    audio/bulletins/ bản tin đã soạn — không có ý nghĩa ở máy khác

Kiểm tra luôn trước khi đóng: không được lọt đường dẫn tuyệt đối của máy này.
Gói sai kiểu đó thì sang máy mới chạy được mà im lặng dùng sai cấu hình.
"""
import argparse
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

GOC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GOC / "src"))
from newsradio import console            # noqa: E402  — cần GOC trước khi import

# Chép nguyên thư mục.
THU_MUC = ["src", "config", "docs", "tests"]
# Chép từng file lẻ.
# KHÔNG chép prompt-*.txt: đó là bản prompt sinh ra lúc gỡ lỗi, chứa nguyên tin
# tức của hôm đóng gói. 120 KB nội dung cũ, sang máy mới không dùng vào việc gì.
FILE = ["pyproject.toml", "requirements-dev.txt", "launch.py"]
# Nhạc: chép cả file lẫn phần ghi công. CC BY bắt buộc ghi công nên hai thứ này
# phải đi cùng nhau, thiếu một là vi phạm điều kiện dùng.
NHAC = "audio/music"

BO = {"__pycache__", ".pytest_cache", ".git", ".venv", "node_modules"}
BO_DUOI = {".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".log"}

# Dấu hiệu đường dẫn riêng của máy đóng gói.
# Chữ cái ổ đĩa phải KHÔNG có chữ cái đứng trước, nếu không "https://" cũng khớp
# (phần "s:/") và báo động giả tràn ra hàng trăm dòng, che mất lỗi thật.
# Chuỗi thoát trong mã nguồn cũng khớp kiểu ngây thơ: chữ cái, dấu hai chấm rồi
# gạch chéo ngược cũng có trong "lỗi:\n". Nên đòi thêm: ổ đĩa phải đứng đầu
# dòng hoặc sau khoảng trắng/dấu nháy, và sau dấu gạch phải là ký tự tên thư mục.
_O_DIA = '(?:^|[\\s"(=])[A-Za-z]:[\\\\/][\\w.$-]'
_NHA = '/(?:home|Users)/[A-Za-z]'
RIENG = re.compile(_O_DIA + "|" + _NHA)

def _bo_qua(p: Path) -> bool:
    return (any(x in BO for x in p.parts) or p.suffix.lower() in BO_DUOI
            or p.name.startswith("."))


def thu_thap() -> list[Path]:
    ra = []
    for d in THU_MUC:
        for f in sorted((GOC / d).rglob("*")):
            if f.is_file() and not _bo_qua(f.relative_to(GOC)):
                ra.append(f)
    for f in FILE:
        if (GOC / f).is_file():
            ra.append(GOC / f)
    md = GOC / NHAC
    if md.is_dir():
        ra += [f for f in sorted(md.iterdir()) if f.is_file() and not _bo_qua(f)]
    return ra


def soi_duong_dan_rieng(files: list[Path]) -> list[str]:
    """Đường dẫn tuyệt đối của máy đóng gói lọt vào gói là lỗi im lặng: máy mới
    vẫn chạy nhưng trỏ sai chỗ. Soi trước khi đóng."""
    xau = []
    for f in files:
        if f.suffix.lower() not in {".py", ".json", ".html", ".toml", ".txt", ".md"}:
            continue
        try:
            noi_dung = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        for i, dong in enumerate(noi_dung.splitlines(), 1):
            if RIENG.search(dong) and "example" not in dong.lower():
                xau.append(f"{f.relative_to(GOC)}:{i}: {dong.strip()[:90]}")
    return xau


def viet_readme(dich: Path) -> None:
    (dich / "CHAY-O-MAY-MOI.md").write_text(README, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(GOC.parent / "newsradio-ban-chay"))
    ap.add_argument("--zip", action="store_true", help="nén thành .zip")
    ap.add_argument("--bo-qua-soi", action="store_true",
                    help="đóng gói kể cả khi còn đường dẫn riêng (không khuyến khích)")
    a = ap.parse_args()
    console.setup()

    files = thu_thap()
    xau = soi_duong_dan_rieng(files)
    if xau:
        print("ĐƯỜNG DẪN RIÊNG CỦA MÁY NÀY CÒN TRONG GÓI:")
        for d in xau:
            print("   ", d)
        if not a.bo_qua_soi:
            print("\nSửa những chỗ trên rồi đóng lại. Muốn bỏ qua: --bo-qua-soi")
            return 1

    dich = Path(a.out).resolve()
    if dich.exists():
        shutil.rmtree(dich)
    tong = 0
    for f in files:
        ra = dich / f.relative_to(GOC)
        ra.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, ra)
        tong += f.stat().st_size
    # Thư mục rỗng để máy mới không phải tự tạo.
    for d in ("data", "audio/bulletins", "audio/cache", "audio/stings"):
        (dich / d).mkdir(parents=True, exist_ok=True)
        (dich / d / ".giữ-thư-mục").write_text("", encoding="utf-8")
    viet_readme(dich)

    print(f"đã đóng gói {len(files)} file, {tong/1048576:.1f} MB -> {dich}")
    if a.zip:
        z = dich.with_suffix(".zip")
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in sorted(dich.rglob("*")):
                if f.is_file():
                    zf.write(f, f.relative_to(dich.parent))
        print(f"đã nén: {z}  {z.stat().st_size/1048576:.1f} MB")
    return 0


README = """# Chạy ở máy mới

## Cần gì

Python 3.10 trở lên. Không cần gì khác để soạn bản tin — toàn bộ khâu quét tin,
gom cụm, chấm điểm, soạn chữ đều chạy bằng thư viện chuẩn.

Kiểm tra:

    python --version

## Chạy ngay

    python launch.py

Mở trình duyệt vào địa chỉ nó in ra, bấm "Quét tin & tạo bản tin".
Lần đầu quét khoảng 2000-3000 tin, mất chừng một phút.

Không có giao diện thì chạy bằng dòng lệnh:

    set PYTHONPATH=src        (Windows)
    export PYTHONPATH=src     (Linux/macOS)
    python -m newsradio.fetch
    python -m newsradio.write --print

## Muốn nghe (không bắt buộc)

Chọn MỘT trong hai:

    pip install vieneu        # đọc tại máy, lần đầu tự tải model, không cần mạng sau đó
    pip install edge-tts      # đọc qua mạng Microsoft, nhẹ, cần mạng mỗi lần

Rồi sửa `config/config.json`, mục `tts.engine`, thành `vieneu` hoặc `edge`.

## Muốn LLM viết mượt hơn (không bắt buộc)

Gói này mặc định soạn THUẦN CODE, không gọi LLM. Bật lên thì cần Codex CLI trên
PATH, rồi sửa `config/config.json`:

    "llm": { "enabled": true, "provider": "command" }

Không cài Codex mà vẫn bật thì bản tin vẫn ra bằng template, chỉ báo lỗi ở nhật ký.
Chương trình khác cũng được, miễn nhận prompt qua stdin và in kết quả ra stdout:
sửa `llm.command.argv` cho phù hợp.

## Nhạc

Nhạc nền đã kèm sẵn trong `audio/music/`, kèm phần ghi công bắt buộc ở
`audio/music/CREDITS.md`. Giấy phép CC BY yêu cầu giữ ghi công — đừng xoá.

Nhạc hiệu chuyển mục thì `audio/stings/` đang rỗng; thả vào ba file
`sting-open`, `sting-section`, `sting-close` (mp3/ogg/m4a/wav) là tự chạy.
Thiếu file thì chỗ đó lặng đi, bản tin vẫn phát bình thường.

## Đặt dữ liệu chỗ khác

Mặc định cơ sở dữ liệu và cache nằm ngay trong thư mục này. Muốn đổi:

    set NEWSRADIO_HOME=D:\du-lieu-radio

## Kiểm tra gói có nguyên vẹn không

    pip install pytest
    python -m pytest tests -q

Phải qua toàn bộ. Không qua thì đừng dùng, báo lại.
"""


if __name__ == "__main__":
    sys.exit(main())
