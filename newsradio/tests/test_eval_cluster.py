from newsradio import eval_cluster


def test_sweep_computes_precision_recall_f1():
    pairs = [
        {"cosine": 0.80, "label": True},
        {"cosine": 0.50, "label": True},
        {"cosine": 0.40, "label": False},
        {"cosine": 0.20, "label": False},
    ]
    out = {round(r["threshold"], 2): r for r in eval_cluster.sweep(pairs, [0.45, 0.30])}

    # ngưỡng 0.45: dự đoán "cùng" cho 0.80 và 0.50 -> đúng cả hai
    assert out[0.45]["precision"] == 1.0
    assert out[0.45]["recall"] == 1.0
    assert out[0.45]["f1"] == 1.0

    # ngưỡng 0.30: thêm 0.40 bị dự đoán sai -> precision 2/3
    assert abs(out[0.30]["precision"] - 2 / 3) < 1e-9
    assert out[0.30]["recall"] == 1.0
    assert out[0.30]["n"] == 4


def test_sweep_ignores_unlabelled_pairs():
    pairs = [{"cosine": 0.9, "label": True}, {"cosine": 0.9, "label": None}]
    assert eval_cluster.sweep(pairs, [0.5])[0]["n"] == 1


def test_sweep_handles_no_positive_predictions():
    pairs = [{"cosine": 0.1, "label": True}]
    row = eval_cluster.sweep(pairs, [0.9])[0]
    assert row["precision"] == 0.0 and row["recall"] == 0.0 and row["f1"] == 0.0


def test_sample_pairs_returns_borderline_pairs_only(con):
    from newsradio import dfstore, sources

    sources.sync_to_db(con, [{
        "feed_key": "a-feed", "domain": "a.vn", "name": "A",
        "feed_url": "https://a.vn/rss", "section": "thoi-su", "lang": "vi",
        "default_tz": "+07:00", "rank": 1.0, "enabled": True,
    }])
    sid = con.execute("SELECT id FROM source").fetchone()["id"]
    titles = [
        "Ngân hàng Nhà nước tăng tỷ giá trung tâm",
        "Ngân hàng Nhà nước công bố lãi suất mới",
        "Đội tuyển bóng đá thắng trận giao hữu",
    ]
    for i, t in enumerate(titles):
        con.execute(
            "INSERT INTO article(url_hash, url, source_id, title, summary, section, lang,"
            " published_at, time_estimated, fetched_at) VALUES(?,?,?,?,'','thoi-su','vi',"
            " '2026-08-14T09:00:00Z',0,'2026-08-14T09:30:00Z')",
            (f"h{i}", f"https://a.vn/{i}", sid, t))
    dfstore.bump(con, "2026-08-14", [{"seed"}])

    pairs = eval_cluster.sample_pairs(con, n=10, lo=0.05, hi=0.99,
                                      now="2026-08-14T10:00:00Z")
    assert pairs
    assert all(0.05 < p["cosine"] < 0.99 for p in pairs)
    assert all(p["label"] is None for p in pairs)
    assert all(p["a_id"] != p["b_id"] for p in pairs)
