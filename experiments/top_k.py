from concurrent.futures import ThreadPoolExecutor
from time import perf_counter

from evaluation.retrieval import keyword_order, retrieval
from experiments.study_io import (
    KEYS,
    OUT,
    QUESTIONS,
    TRUTH,
    append,
    avg,
    get_rows,
    load_chunks,
)
from metrics import elapsed
from rag_search import cosine_similarity, embed_question, top_chunks_for

KS = (1, 3, 5, 7, 10, 20)


def recommend(rows):
    # Choose on dev only. Prefer macro F1 among k with >=75% evidence coverage.
    choices = []
    for k in KS:
        part = [r for r in rows if r["q"].startswith("Q") and r["k"] == k and r["method"] == "vector"]
        if len(part) != 10:
            raise ValueError("평가용 질문 10개 필요")
        cov = avg(part, "coverage")
        choices.append((cov >= 0.75, avg(part, "f1"), -k))
    return -max(choices)[2]


def main():
    chunks = load_chunks()

    def rank(q):
        query = QUESTIONS[q]
        t = perf_counter()
        v = embed_question(query)
        by_vector = top_chunks_for(
            [dict(c, score=cosine_similarity(c["embedding"], v)) for c in chunks], len(chunks)
        )
        vms = elapsed(t)
        t = perf_counter()
        by_word = keyword_order(chunks, query)
        append(
            "ranks",
            dict(
                q=q,
                vector=[KEYS[c["post_id"]] for c in by_vector],
                scores=[c["score"] for c in by_vector],
                keyword=[KEYS[c["post_id"]] for c in by_word],
                vector_ms=vms,
                keyword_ms=elapsed(t),
            ),
        )

    done = {r["q"] for r in get_rows("ranks")}
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(rank, [q for q in QUESTIONS if q not in done]))
    rows = []
    for r in sorted(get_rows("ranks"), key=lambda x: x["q"]):
        for method in ("keyword", "vector"):
            for k in KS:
                ids = r[method][:k]
                rows.append(dict(q=r["q"], method=method, k=k, **retrieval(ids, TRUTH[r["q"]]["facts"])))
    for k in KS:
        for m in ("keyword", "vector"):
            a = [r for r in rows if r["q"].startswith("Q") and r["k"] == k and r["method"] == m]
            print(m, k, *[round(avg(a, x), 3) for x in ["precision", "recall", "f1", "coverage"]])
    print("selected k", recommend(rows))
    import json

    (OUT / "top_k.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
