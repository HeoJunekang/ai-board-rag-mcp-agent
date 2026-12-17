"""Frozen, one-chunk-per-post study. A fact may have multiple valid sources."""

import math
import re
from collections import Counter


def keyword_order(rows, query):
    def words(text):
        return set(
            re.sub(r"(에서|으로|에는|까지|에게|와|과|이|가|은|는|을|를|에|의|도)$", "", x)
            for x in re.findall(r"[가-힣A-Za-z0-9]+", text.lower())
        ) - {""}

    docs = [words(row["text"]) for row in rows]
    df = Counter(w for d in docs for w in d)
    q = words(query)

    def score(d):
        return sum(math.log((len(rows) + 1) / (df[w] + 1)) for w in sorted(q & d))

    return [r for _, r in sorted(zip(docs, rows), key=lambda p: (-score(p[0]), p[1]["post_id"]))]


def retrieval(ids, facts):
    if not facts:
        return dict(precision=None, recall=None, f1=None, coverage=None)
    rel = {p for _, *ps in facts for p in ps}
    good = len(rel & set(ids))
    return dict(
        precision=good / max(1, len(ids)),
        recall=good / len(rel),
        f1=2 * good / (len(ids) + len(rel)),
        coverage=sum(bool(set(f[1:]) & set(ids)) for f in facts) / len(facts),
    )
