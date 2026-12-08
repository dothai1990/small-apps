from pathlib import Path

from newsradio import feeds

FIX = Path(__file__).resolve().parent / "fixtures"


def test_parses_rss2():
    items = feeds.parse((FIX / "rss2.xml").read_bytes())
    assert len(items) == 2
    first = items[0]
    assert first.title == "Ngân hàng Nhà nước điều chỉnh tỷ giá"
    assert first.link == "https://vnexpress.net/ngan-hang-nha-nuoc-1.html"
    assert first.summary == "Tỷ giá trung tâm tăng 15 đồng."
    assert first.published_raw == "Thu, 14 Aug 2026 09:30:00 +0700"


def test_decodes_entities_in_summary():
    items = feeds.parse((FIX / "rss2.xml").read_bytes())
    assert items[1].summary == "Vàng miếng SJC vượt mốc."


def test_parses_atom():
    items = feeds.parse((FIX / "atom.xml").read_bytes())
    assert len(items) == 1
    assert items[0].title == "Central bank holds rates"
    assert items[0].link == "https://example.org/world/rates"
    assert items[0].published_raw == "2026-08-14T02:30:00Z"


def test_falls_back_to_dc_date_and_tolerates_missing_fields():
    items = feeds.parse((FIX / "messy.xml").read_bytes())
    assert len(items) == 2
    assert items[0].title == "Tin không có pubDate"
    assert items[0].published_raw == "2026-08-14T09:00:00+07:00"
    assert items[0].summary == ""
    assert items[1].published_raw is None


def test_parses_rss1_rdf():
    # Nikkei Asia dùng RSS 1.0: item nằm dưới rdf:RDF, namespace purl.org/rss/1.0
    items = feeds.parse((FIX / "rss1.xml").read_bytes())
    assert len(items) == 1
    assert items[0].title == "Indonesia trims growth forecast"
    assert items[0].link == "https://asia.nikkei.com/economy/story-1"
    assert items[0].summary == "The revision follows weaker exports."
    assert items[0].published_raw == "2026-08-14T02:30:00+00:00"


def test_strip_html_removes_tags_and_collapses_space():
    assert feeds.strip_html("<p>a  <b>b</b></p>\n c") == "a b c"
    assert feeds.strip_html(None) == ""
