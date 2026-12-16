"""프로젝트 루트에서 python -m experiments.benchmark --repeat 3"""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
from statistics import median
from time import sleep

from pymongo import MongoClient

from agent import LIMITS, run_agent
from llm import BOARD_MODEL

HERE = Path(__file__).parent


def load_cases():
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf8"))
    truth = json.loads((HERE / "ground_truth.json").read_text(encoding="utf8"))
    assert len(questions) == len(truth)
    return list(zip(questions, truth))


def evaluate(result, expected):
    found = set(result.get("found_ids", []))
    full = set(result.get("full_ids", []))
    cited = {s["post_id"] for s in result.get("sources", [])}
    return {label: len(ids & expected) for label, ids in
            [("retrieved", found), ("complete", full), ("cited", cited)]} | {"expected": len(expected)}


def snapshot(db):
    # 정답은 평가기에만 둔다. 자료 검증은 본문을 읽지 않고 ID와 태그, 작성자, 댓글 수로 한다.
    docs = list(db.posts.find({}, {"seed_key": 1, "title": 1, "tags": 1, "author": 1, "comments.author": 1}))
    ids = {p["seed_key"]: str(p["_id"]) for p in docs if p.get("seed_key")}
    for doc in docs:
        ids["title:" + doc["title"]] = str(doc["_id"])
    stamp = hashlib.sha256(str(sorted((str(p["_id"]), len(p.get("comments", []))) for p in docs)).encode())
    for c in db.rag_chunks.find({}, {"text": 1}).sort("_id"):
        stamp.update((str(c["_id"]) + c["text"]).encode())
    return docs, ids, stamp.hexdigest()[:12]


def report(rows):
    lines = ["| 질문 | 단계 | 성공/시도 | 발견 | 본문 | 인용 | 중앙값(초) | 도구 호출 | API 요청 |",
             "|---|---|---|---|---|---|---|---|---|"]
    for i in sorted({r["q"] for r in rows}):
        for stage in LIMITS:
            group = [r for r in rows if r["q"] == i and r["stage"] == stage]
            if not group:
                continue
            ok = [r for r in group if not r.get("error")]
            cells = [f"Q{i}", stage, f"{len(ok)}/{len(group)}"]
            denom = sum(r["expected"] for r in ok)
            for field in ("retrieved", "complete", "cited"):
                cells.append(f"{sum(r[field] for r in ok)}/{denom}" if denom else "—")
            for key in ("elapsed_ms", "tool_calls", "api_calls"):
                value = median(r["metrics"][key] for r in ok) if ok else None
                cells.append("—" if value is None else f"{value / 1000:.2f}" if key == "elapsed_ms" else f"{value:g}")
            lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def rescore(folder, cases, ids, version):
    """저장한 관측값은 보존하고 정답 ID 변경분만 재집계한다."""
    rows = []
    for line in (folder / "runs.jsonl").read_text(encoding="utf8").splitlines():
        row = json.loads(line)
        if row["snapshot"] != version:
            raise ValueError("실험 당시와 데이터가 다릅니다.")
        truth = cases[row["q"] - 1][1]
        row.update(evaluate(row, {ids[k] for k in truth["keys"]}))
        rows.append(row)
    (folder / "rescored.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf8")
    (folder / "rescored.md").write_text(report(rows) + "\n", encoding="utf8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--questions", type=int, nargs="+", default=[1, 2, 3, 4, 5])
    parser.add_argument("--stages", choices=LIMITS, nargs="+", default=list(LIMITS))
    parser.add_argument("--rescore", type=Path, help="이전 결과 디렉터리의 정답만 재집계")
    args = parser.parse_args()
    cases = load_cases()
    if args.repeat < 1 or not all(1 <= i <= len(cases) for i in args.questions):
        parser.error("반복 횟수와 질문 번호를 확인하세요.")
    if not args.rescore and not os.getenv("GEMINI_API_KEY"):
        parser.error("GEMINI_API_KEY가 필요합니다.")
    folder = HERE / "results" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    rows = []
    with MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=5000) as client:
        db = client.board
        docs, ids, version = snapshot(db)
        if args.rescore:
            return rescore(args.rescore, cases, ids, version)
        for i, matches in [(1, {str(p["_id"]) for p in docs if "운영체제" in p.get("tags", [])}),
                           (3, {str(p["_id"]) for p in docs if p.get("author") == "스터디원 1"})]:
            if i in args.questions and matches != {ids.get(k) for k in cases[i-1][1]["keys"]}:
                raise ValueError(f"Q{i} 정답과 DB가 다릅니다. ground_truth.json과 시드를 확인하세요.")
        folder.mkdir(parents=True)
        print(folder.name, version, flush=True)
        for trial in range(args.repeat):
            n = trial % len(args.stages)
            for i in args.questions:
                question, truth = cases[i-1]
                expected = {ids[key] for key in truth["keys"]}
                for stage in args.stages[n:] + args.stages[:n]:
                    result = run_agent(db.rag_chunks, question, stage)
                    row = {**result, "trial": trial+1, "q": i, "model": BOARD_MODEL, "snapshot": version,
                           **evaluate(result, expected), "manual_score": None}
                    rows.append(row)
                    with (folder / "runs.jsonl").open("a", encoding="utf8") as out:
                        out.write(json.dumps(row, ensure_ascii=False) + "\n")
                    print(trial+1, i, stage, row["retrieved"], row["complete"], row["cited"],
                          row["metrics"]["elapsed_ms"], row.get("error", ""), flush=True)
                    (folder / "report.md").write_text(report(rows)+"\n", encoding="utf8")
                    if 429 in row["metrics"]["http_errors"]:
                        sleep(30)
        if snapshot(db)[2] != version:
            raise ValueError("실행 도중 데이터가 달라졌습니다. 결과를 분리해 주세요.")


if __name__ == "__main__":
    main()
