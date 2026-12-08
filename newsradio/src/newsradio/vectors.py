"""Vector văn bản thưa. ĐÂY LÀ ĐIỂM THAY THẾ BẰNG EMBEDDING (DESIGN.md §5.4).

Muốn dùng embedding: chỉ cần cài lại vectorize() và similarity() với cùng chữ ký.
Thuật toán gom cụm, chấm điểm và mọi thứ phía sau không phải đổi một dòng nào.
"""
import math

from .textnorm import tokens as tokenize

Vector = dict[str, float]

DEFAULT_IDF = 1.0


def _l2(v: Vector) -> Vector:
    norm = math.sqrt(sum(x * x for x in v.values()))
    if norm == 0.0:
        return {}
    return {k: x / norm for k, x in v.items()}


def vectorize(text: str, idf: dict[str, float], stopwords: frozenset[str]) -> Vector:
    raw: Vector = {}
    for t in tokenize(text, stopwords):
        raw[t] = raw.get(t, 0.0) + 1.0
    weighted = {t: tf * idf.get(t, DEFAULT_IDF) for t, tf in raw.items()}
    return _l2(weighted)


def similarity(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(w * b.get(t, 0.0) for t, w in a.items())


def mean(vs: list[Vector]) -> Vector:
    acc: Vector = {}
    for v in vs:
        for t, w in v.items():
            acc[t] = acc.get(t, 0.0) + w
    return _l2(acc)


def top_tokens(v: Vector, k: int) -> list[str]:
    return [t for t, _ in sorted(v.items(), key=lambda kv: (-kv[1], kv[0]))[:k]]
