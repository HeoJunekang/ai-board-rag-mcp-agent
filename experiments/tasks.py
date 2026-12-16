"""Bounded parallelism and resumable execution. Keep failed attempts in the audit."""

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from time import perf_counter

from experiments.study_io import STAMP, append, get_rows
from llm import BOARD_MODEL
from planner import failure


def latest(name):
    rows = {}
    for row in get_rows(name):
        if name not in ("ranks", "replay") and row.get("model", BOARD_MODEL) != BOARD_MODEL:
            raise ValueError("실험 모델이 다릅니다. STUDY_MODEL을 확인하세요.")
        if (
            name not in ("ranks", "replay")
            and os.getenv("STUDY_API")
            and row.get("api", "interactions") != os.environ["STUDY_API"]
        ):
            raise ValueError("저장된 실험과 API 호출 방식이 다릅니다.")
        if row["snapshot"] != STAMP:
            raise ValueError("데이터셋 버전 불일치")
        if row["key"] not in rows or not row.get("error"):
            rows[row["key"]] = row
    return list(rows.values())


def batch(name, items, fn, jobs=4):
    done = {r["key"] for r in latest(name) if not r.get("error")}
    todo = [(key, a) for key, a in items if key not in done]

    def task(key, args):
        t = perf_counter()
        try:
            row = fn(*args)
        except Exception as exc:
            row = dict(error=failure(exc), args=args)
        append(name, dict(row, key=key))
        return key, row.get("error", "ok"), round(perf_counter() - t, 1)

    print(name, len(todo), "pending")
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        errors = 0
        for n, f in enumerate(as_completed([pool.submit(task, k, a) for k, a in todo]), 1):
            key, status, sec = f.result()
            if status != "ok":
                errors += 1
            if status != "ok" or n % 10 == 0 or n == len(todo) or n <= 3:
                print(name, n, "/", len(todo), key, status, sec, "s", errors, "errors", flush=True)
