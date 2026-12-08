"""Phân tích RSS 2.0 và Atom bằng xml.etree (không dùng thư viện ngoài)."""
import html
import re
from dataclasses import dataclass
from xml.etree import ElementTree as ET

ATOM = "http://www.w3.org/2005/Atom"
RSS1 = "http://purl.org/rss/1.0/"
DC = "http://purl.org/dc/elements/1.1/"

_TAG = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")


@dataclass(frozen=True)
class FeedItem:
    title: str
    link: str
    summary: str
    published_raw: str | None


def _unescape_fully(s: str, max_passes: int = 3) -> str:
    """Vài feed escape hai lần ('&amp;apos;'), để nguyên thì đọc lên thành '&apos;'."""
    for _ in range(max_passes):
        out = html.unescape(s)
        if out == s:
            return out
        s = out
    return s


def strip_html(s: str | None) -> str:
    text = _TAG.sub(" ", _unescape_fully(s or ""))
    return _WS.sub(" ", text).strip()


def _text(el, path: str) -> str | None:
    found = el.find(path)
    if found is None or found.text is None:
        return None
    value = found.text.strip()
    return value or None


def _rss_item(el, ns: str = "") -> FeedItem:
    """Dùng chung cho RSS 2.0 (không namespace) và RSS 1.0/RDF (namespace purl)."""
    published = _text(el, f"{ns}pubDate") or _text(el, f"{{{DC}}}date")
    return FeedItem(
        title=strip_html(_text(el, f"{ns}title") or ""),
        link=(_text(el, f"{ns}link") or ""),
        summary=strip_html(_text(el, f"{ns}description") or ""),
        published_raw=published,
    )


def _atom_link(el) -> str:
    links = el.findall(f"{{{ATOM}}}link")
    for link in links:
        if link.get("rel", "alternate") == "alternate" and link.get("href"):
            return link.get("href")
    return links[0].get("href", "") if links else ""


def _atom_entry(el) -> FeedItem:
    published = _text(el, f"{{{ATOM}}}published") or _text(el, f"{{{ATOM}}}updated")
    body = _text(el, f"{{{ATOM}}}summary") or _text(el, f"{{{ATOM}}}content") or ""
    return FeedItem(
        title=strip_html(_text(el, f"{{{ATOM}}}title") or ""),
        link=_atom_link(el),
        summary=strip_html(body),
        published_raw=published,
    )


def parse(data: bytes) -> list[FeedItem]:
    root = ET.fromstring(data)

    items = root.findall(".//item")
    if items:
        return [_rss_item(i) for i in items]

    rdf_items = root.findall(f".//{{{RSS1}}}item")
    if rdf_items:
        return [_rss_item(i, ns=f"{{{RSS1}}}") for i in rdf_items]

    return [_atom_entry(e) for e in root.findall(f".//{{{ATOM}}}entry")]
