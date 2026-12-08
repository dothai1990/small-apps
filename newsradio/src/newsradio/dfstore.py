"""Duy trì document-frequency theo ngày để dựng IDF cửa sổ trượt.

Xem "Sai lệch so với DESIGN.md" #1 trong kế hoạch: bảng token_df không có
trong spec §9. Spec yêu cầu IDF trên cửa sổ trượt 30 ngày; tính lại từ đầu
mỗi 10 phút là tốn vô ích.
"""
import math
from datetime import date, timedelta

_DAY_COUNT_TOKEN = "\x00__docs__"


def bump(con, day: str, token_sets: list[set[str]]) -> None:
    """Cộng df cho một ngày. token_sets: mỗi phần tử là tập token của MỘT bài."""
    counts: dict[str, int] = {_DAY_COUNT_TOKEN: len(token_sets)}
    for tokens in token_sets:
        for t in tokens:
            counts[t] = counts.get(t, 0) + 1
    con.executemany(
        "INSERT INTO token_df(day, token, df) VALUES(?,?,?) "
        "ON CONFLICT(day, token) DO UPDATE SET df = df + excluded.df",
        [(day, t, n) for t, n in counts.items()],
    )


def idf_map(con, until_day: str, window_days: int = 30) -> dict[str, float]:
    start = (date.fromisoformat(until_day) - timedelta(days=window_days - 1)).isoformat()
    rows = con.execute(
        "SELECT token, SUM(df) df FROM token_df WHERE day BETWEEN ? AND ? GROUP BY token",
        (start, until_day),
    ).fetchall()

    df = {r["token"]: r["df"] for r in rows}
    total = df.pop(_DAY_COUNT_TOKEN, 0)
    return {t: math.log((total + 1) / (n + 1)) + 1.0 for t, n in df.items()}
