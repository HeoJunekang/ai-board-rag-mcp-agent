"""Q1 완료 검증 실험. 실서비스에는 실패 주입이나 설정 변경을 노출하지 않는다."""
import argparse
import json
import os
from datetime import datetime
from pathlib import Path
from statistics import median
from unittest.mock import patch

from pymongo import MongoClient

import agent
from experiments.benchmark import load_cases, snapshot
from llm import BOARD_MODEL


def run_case(collection, question, expected, enabled, scenario):
    original = agent.call_tool
    injected = []

    async def simulate(session, name, args):
        result = await original(session, name, args)
        if scenario == "failure" and name == "get_post" and "error" not in result and not injected:
            # 개발용 단독 프로세스 안에서 첫 정상 응답 하나만 유실시킨다.
            injected.append(args["post_id"])
            return {"error": "실험용 상세 조회 응답 유실"}
        return result

    with patch.object(agent, "call_tool", simulate):
        result = agent.run_agent(collection, question, guardrail=enabled)
    coverage = result["coverage"]
    missing = set(coverage["unsummarized_ids"])
    verified = expected & set(result["full_ids"])
    summaries = verified & set(result["matched_ids"]) - missing
    success = (not result.get("error") and coverage["status"] == "complete"
               and set(result["matched_ids"]) == expected == summaries)
    return {**result, "mode": "on" if enabled else "off", "scenario": scenario,
            "injected": injected, "verified": len(verified), "expected": len(expected),
            "summarized": len(summaries), "success": success}


def report(rows):
    for scenario in ("normal", "failure"):
        for mode in ("off", "on"):
            group = [r for r in rows if r["scenario"] == scenario and r["mode"] == mode]
            if not group:
                continue
            print(scenario, mode, "완료", sum(r["success"] for r in group), "/", len(group),
                  "실패 주입", sum(bool(r["injected"]) for r in group),
                  "확보/요약/대상", *(sum(r[k] for r in group) for k in ("verified","summarized","expected")),
                  "중앙값(ms/MCP/API)", *(median(r["metrics"][k] for r in group)
                                          for k in ("elapsed_ms","tool_calls","api_calls")))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--report", type=Path, help="기존 runs.jsonl 재집계 (API 호출 없음)")
    args = parser.parse_args()
    if args.report:
        return report([json.loads(line) for line in args.report.read_text(encoding="utf8").splitlines()])
    if args.repeat < 1 or not os.getenv("GEMINI_API_KEY") or not os.getenv("MONGODB_URI"):
        parser.error("양수 repeat와 MONGODB_URI, GEMINI_API_KEY가 필요합니다.")
    question, truth = load_cases()[0]
    folder = Path(__file__).parent / "results" / datetime.now().strftime("guard-%Y%m%d-%H%M%S-%f")
    with MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=5000) as client:
        db = client.board
        docs, ids, stamp = snapshot(db)
        expected = {ids[key] for key in truth["keys"]}
        if expected != {str(d["_id"]) for d in docs if "운영체제" in d.get("tags", [])}:
            raise ValueError("Q1 대상 ID가 정답표와 다릅니다.")
        folder.mkdir(parents=True)
        print(folder.name, stamp, flush=True)
        rows = []
        for trial in range(args.repeat):
            for scenario in ("normal", "failure"):
                for enabled in ((True, False) if trial % 2 else (False, True)):
                    row = run_case(db.rag_chunks, question, expected, enabled, scenario)
                    row.update(trial=trial+1, model=BOARD_MODEL, snapshot=stamp)
                    rows.append(row)
                    with (folder / "runs.jsonl").open("a", encoding="utf8") as f:
                        f.write(json.dumps(row, ensure_ascii=False) + "\n")
                    print(trial+1, scenario, row["mode"], row["success"], row["verified"], row["summarized"],
                          row["metrics"]["elapsed_ms"], row["metrics"]["http_errors"],
                          "injected", bool(row["injected"]), flush=True)
        if snapshot(db)[2] != stamp:
            raise ValueError("실험 도중 데이터가 변경됐습니다.")
        report(rows)


if __name__ == "__main__":
    main()
