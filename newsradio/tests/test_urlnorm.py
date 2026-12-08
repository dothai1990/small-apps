from newsradio import urlnorm


def test_strips_tracking_params():
    a = urlnorm.canonicalize("https://vnexpress.net/bai-viet-123.html?utm_source=fb&utm_medium=x")
    b = urlnorm.canonicalize("https://vnexpress.net/bai-viet-123.html")
    assert a == b


def test_keeps_meaningful_params():
    out = urlnorm.canonicalize("https://example.com/news?id=42&page=2")
    assert "id=42" in out and "page=2" in out


def test_drops_fragment_and_trailing_slash_and_www_and_scheme():
    variants = [
        "http://www.tuoitre.vn/tin/abc/#comments",
        "https://tuoitre.vn/tin/abc",
        "https://WWW.TuoiTre.VN/tin/abc/",
    ]
    canon = {urlnorm.canonicalize(v) for v in variants}
    assert canon == {"https://tuoitre.vn/tin/abc"}


def test_param_order_does_not_matter():
    a = urlnorm.canonicalize("https://example.com/a?x=1&y=2")
    b = urlnorm.canonicalize("https://example.com/a?y=2&x=1")
    assert a == b


def test_url_hash_is_stable_40_hex():
    h = urlnorm.url_hash("https://vnexpress.net/bai-viet-123.html?fbclid=zz")
    assert len(h) == 40 and all(c in "0123456789abcdef" for c in h)
    assert h == urlnorm.url_hash("http://www.vnexpress.net/bai-viet-123.html")


def test_domain_strips_www_and_port():
    assert urlnorm.domain("https://www.thanhnien.vn:443/a/b") == "thanhnien.vn"
