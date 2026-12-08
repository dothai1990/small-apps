"""Đo chất lượng gom cụm theo goldset. Xem DESIGN.md §5.3 — bắt buộc, không tuỳ chọn.

Ngưỡng 0.45 chỉ là phỏng đoán. Không có bước đo này thì toàn bộ chất lượng bản tin
xây trên một hằng số đoán mò.
"""
import json
import sys
from datetime import timedelta

from . import console, dfstore, vectors
from .clock import ISO_FMT, parse_iso, utcnow_iso
from .cluster import _text
from .db import connect, migrate
from .paths import config_dir
from .settings import load as load_settings
from .textnorm import load_stopwords

DEFAULT_SWEEP = [0.30, 0.35, 0.40, 0.45, 0.50, 0.55, 0.60]


def sample_pairs(con, n: int = 50, lo: float = 0.25, hi: float = 0.65,
                 now: str | None = None) -> list[dict]:
    cfg = load_settings()["cluster"]
    now_iso = now or utcnow_iso()
    floor = (parse_iso(now_iso) - timedelta(hours=cfg["process_window_hours"])).strftime(ISO_FMT)
    rows = con.execute(
        "SELECT id, title, summary FROM article WHERE published_at >= ?"
        " ORDER BY published_at DESC LIMIT 400", (floor,)).fetchall()

    stopwords = load_stopwords()
    idf = dfstore.idf_map(con, now_iso[:10], cfg["idf_window_days"])
    vecs = {r["id"]: (r["title"], vectors.vectorize(_text(r), idf, stopwords)) for r in rows}

    out: list[dict] = []
    ids = list(vecs)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            sim = vectors.similarity(vecs[a][1], vecs[b][1])
            if lo < sim < hi:
                out.append({"a_id": a, "b_id": b, "a_title": vecs[a][0],
                            "b_title": vecs[b][0], "cosine": round(sim, 4), "label": None})
    out.sort(key=lambda p: -p["cosine"])
    step = max(1, len(out) // n)          # rải đều dải cosine, không dồn một đầu
    return out[::step][:n]


def sweep(pairs: list[dict], lows: list[float]) -> list[dict]:
    labelled = [p for p in pairs if p["label"] is not None]
    results = []
    for thr in lows:
        tp = sum(1 for p in labelled if p["cosine"] >= thr and p["label"])
        fp = sum(1 for p in labelled if p["cosine"] >= thr and not p["label"])
        fn = sum(1 for p in labelled if p["cosine"] < thr and p["label"])
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        results.append({"threshold": thr, "precision": precision,
                        "recall": recall, "f1": f1, "n": len(labelled)})
    return results


def main() -> int:
    console.setup()
    path = config_dir() / "goldset.json"
    con = connect()
    migrate(con)

    if "--sample" in sys.argv:
        n = int(sys.argv[sys.argv.index("--sample") + 1])
        pairs = sample_pairs(con, n=n)
        path.write_text(json.dumps(pairs, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Đã ghi {len(pairs)} cặp vào {path}")
        print('Mở file, đổi mỗi "label": null thành true (cùng sự kiện) hoặc false.')
        return 0

    if not path.exists():
        print(f"Chưa có {path}. Chạy: python -m newsradio.eval_cluster --sample 50")
        return 1

    pairs = json.loads(path.read_text(encoding="utf-8"))
    rows = sweep(pairs, DEFAULT_SWEEP)
    if not rows or rows[0]["n"] == 0:
        print("Goldset chưa có cặp nào được gán nhãn.")
        return 1

    print(f"{'NGƯỠNG':>7} {'PRECISION':>10} {'RECALL':>8} {'F1':>7}   (n={rows[0]['n']})")
    for r in rows:
        print(f"{r['threshold']:>7.2f} {r['precision']:>10.3f} "
              f"{r['recall']:>8.3f} {r['f1']:>7.3f}")
    best = max(rows, key=lambda r: r["f1"])
    print(f"\nF1 cao nhất tại ngưỡng {best['threshold']:.2f} "
          f"— cập nhật config.json > cluster.threshold nếu khác giá trị đang dùng.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
