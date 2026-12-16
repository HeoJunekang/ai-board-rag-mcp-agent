"""Presentation comparison. Two questions, one run per stage."""

import argparse
import json

from adaptive import STAGES, run
from experiments.study_io import OUT, QUESTIONS, load_chunks
from experiments.tasks import batch
from experiments.top_k import recommend


CASES = ("Q01", "Q05")


class Frozen:
    def __init__(self, chunks):
        self.chunks = chunks

    def find(self, criteria):
        return [c for c in self.chunks if all(c.get(k) == v for k, v in criteria.items())]


def case(q, stage):
    return dict(run(BOARD, QUESTIONS[q], stage, K, study=True), q=q, trial=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=int, default=2)
    opts = ap.parse_args()
    BOARD = Frozen(load_chunks())
    K = recommend(json.loads((OUT / "top_k.json").read_text()))
    items = [(f"{q}-{stage}-1", (q, stage)) for q in CASES for stage in STAGES]
    batch("compare", items, case, opts.jobs)
