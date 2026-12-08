import math

from newsradio import dfstore, vectors

SW = frozenset({"của", "và"})


def test_bump_and_idf_window(con):
    dfstore.bump(con, "2026-08-14", [{"vàng", "giá"}, {"vàng"}])
    dfstore.bump(con, "2026-07-01", [{"xưa"}])            # ngoài cửa sổ 30 ngày
    idf = dfstore.idf_map(con, until_day="2026-08-14", window_days=30)
    assert idf["giá"] > idf["vàng"]                       # hiếm hơn -> idf cao hơn
    assert "xưa" not in idf                               # cửa sổ đã loại ngày cũ
    idf_all = dfstore.idf_map(con, until_day="2026-08-14", window_days=365)
    assert "xưa" in idf_all


def test_identical_text_similarity_is_one():
    idf = {"vàng": 2.0, "giá": 2.0, "giá+vàng": 2.0}
    a = vectors.vectorize("giá vàng", idf, SW)
    b = vectors.vectorize("giá vàng", idf, SW)
    assert math.isclose(vectors.similarity(a, b), 1.0, abs_tol=1e-9)


def test_disjoint_text_similarity_is_zero():
    idf = {"vàng": 2.0, "bóng": 2.0, "đá": 2.0}
    a = vectors.vectorize("vàng", idf, SW)
    b = vectors.vectorize("bóng đá", idf, SW)
    assert vectors.similarity(a, b) == 0.0


def test_rare_token_dominates_similarity():
    idf = {"sjc": 5.0, "tin": 1.0, "sjc+tin": 3.0, "tin+sjc": 3.0}
    rare_pair = vectors.similarity(
        vectors.vectorize("sjc tin", idf, SW), vectors.vectorize("sjc", idf, SW))
    common_pair = vectors.similarity(
        vectors.vectorize("sjc tin", idf, SW), vectors.vectorize("tin", idf, SW))
    assert rare_pair > common_pair


def test_unknown_token_still_gets_weight():
    a = vectors.vectorize("hoàntoànmới", {}, SW)
    assert a and math.isclose(sum(x * x for x in a.values()), 1.0, abs_tol=1e-9)


def test_mean_is_normalized_and_top_tokens_sorted():
    idf = {"a": 3.0, "b": 1.0}
    m = vectors.mean([vectors.vectorize("aa", idf, SW), vectors.vectorize("bb", idf, SW)])
    assert math.isclose(sum(x * x for x in m.values()), 1.0, abs_tol=1e-9)
    top = vectors.top_tokens({"x": 0.1, "y": 0.9, "z": 0.5}, 2)
    assert top == ["y", "z"]
