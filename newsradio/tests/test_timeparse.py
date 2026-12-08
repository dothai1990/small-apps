from newsradio import timeparse

NOW = "2026-08-14T10:00:00Z"
FETCHED = "2026-08-14T10:00:05Z"


def test_rfc822_with_offset():
    iso, est = timeparse.parse_published(
        "Thu, 14 Aug 2026 09:30:00 +0700", FETCHED, now=NOW)
    assert (iso, est) == ("2026-08-14T02:30:00Z", False)


def test_iso8601_with_z():
    iso, est = timeparse.parse_published("2026-08-14T09:30:00Z", FETCHED, now=NOW)
    assert (iso, est) == ("2026-08-14T09:30:00Z", False)


def test_naive_uses_default_tz():
    iso, est = timeparse.parse_published(
        "2026-08-14 15:30:00", FETCHED, default_tz="+07:00", now=NOW)
    assert (iso, est) == ("2026-08-14T08:30:00Z", False)


def test_naive_that_lands_in_future_falls_back():
    # 17:30 hiểu theo +07:00 -> 10:30Z, tức 30 phút tương lai: vẫn trong hạn 2 giờ
    iso, est = timeparse.parse_published(
        "2026-08-14 17:30:00", FETCHED, default_tz="+07:00", now=NOW)
    assert est is False
    # 20:00 hiểu theo +07:00 -> 13:00Z, tức 3 giờ tương lai: quá hạn, rơi về fetched_at
    iso, est = timeparse.parse_published(
        "2026-08-14 20:00:00", FETCHED, default_tz="+07:00", now=NOW)
    assert (iso, est) == (FETCHED, True)


def test_old_article_keeps_its_real_date():
    """Bài cũ KHÔNG được đóng dấu 'vừa đăng' — cửa sổ của cluster.py mới lọc nó."""
    iso, est = timeparse.parse_published("2026-06-01T00:00:00Z", FETCHED, now=NOW)
    assert (iso, est) == ("2026-06-01T00:00:00Z", False)


def test_rfc822_with_two_digit_offset():
    """CafeF trả '+07' thay vì '+0700'."""
    iso, est = timeparse.parse_published(
        "Fri, 14 Aug 2026 14:24:00 +07", FETCHED, now=NOW)
    assert (iso, est) == ("2026-08-14T07:24:00Z", False)


def test_us_12_hour_format_with_narrow_nbsp():
    """Tuổi Trẻ trả '8/14/2026 2:01:00 PM' với U+202F trước PM."""
    raw = "8/14/2026 2:01:00 PM"
    iso, est = timeparse.parse_published(raw, FETCHED, default_tz="+07:00", now=NOW)
    assert (iso, est) == ("2026-08-14T07:01:00Z", False)


def test_garbage_and_empty_fall_back():
    assert timeparse.parse_published("hom qua", FETCHED, now=NOW) == (FETCHED, True)
    assert timeparse.parse_published(None, FETCHED, now=NOW) == (FETCHED, True)
    assert timeparse.parse_published("", FETCHED, now=NOW) == (FETCHED, True)
