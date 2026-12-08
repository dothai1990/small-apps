from newsradio import textnorm

SW = frozenset({"của", "và", "các", "cho", "là"})


def test_normalize_lowercases_strips_punct_keeps_diacritics():
    assert textnorm.normalize("Giá VÀNG lập đỉnh, lịch sử!") == "giá vàng lập đỉnh lịch sử"


def test_normalize_distinguishes_diacritics():
    assert textnorm.normalize("Hoà") != textnorm.normalize("Họa")


def test_normalize_handles_none_and_extra_space():
    assert textnorm.normalize(None) == ""
    assert textnorm.normalize("  a   b  ") == "a b"


def test_tokens_drop_stopwords_and_single_chars():
    out = textnorm.tokens("giá của vàng và ô", SW)
    assert "giá" in out and "vàng" in out
    assert "của" not in out and "và" not in out and "ô" not in out


def test_tokens_include_bigrams_spanning_stopwords():
    out = textnorm.tokens("ngân hàng nhà nước", SW)
    assert "ngân+hàng" in out and "hàng+nhà" in out and "nhà+nước" in out


def test_bigram_of_two_stopwords_is_dropped():
    out = textnorm.tokens("của và vàng", SW)
    assert "của+và" not in out
    assert "và+vàng" in out


def test_shipped_stopwords_load():
    sw = textnorm.load_stopwords()
    assert len(sw) >= 100
    assert "của" in sw and "những" in sw
