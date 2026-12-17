"""Small, reproducible presentation report. All scoring is local."""

import csv
import json
import re

from adaptive import STAGES
from experiments.compare import CASES
from experiments.replay import CONDITIONS, TAGS
from experiments.study_io import CHUNKS, HERE, KEYS, OUT, QUESTIONS, STAMP, TRUTH, avg
from experiments.tasks import latest
from experiments.top_k import KS, recommend
from guardrails import citation_ids

DEST = HERE / "results"
NAMES = ["LLM 단독", "+ RAG", "+ MCP 최대 1회", "+ Agent 반복", "+ 가드레일"]
TARGETS = {k for _, *keys in TRUTH["Q05"]["facts"] for k in keys}


def pct(x):
    return f"{x * 100:.1f}%"


def score(row):
    text = row["answer"]
    docs = row["docs"]
    original = {KEYS[d["id"]] for d in docs if d.get("full")}
    cited = {KEYS[d["id"]] for i, d in enumerate(docs, 1) if i in citation_ids(text)}
    if row["q"] == "Q01":
        criteria = ["스레드 8틱", "프로세스 13틱", "모의 실험임을 명시", "수치가 담긴 글을 인용"]
        compact = re.sub(r"\s+", "", text)
        checks = [
            bool(re.search(r"스레드[^0-9.]{0,24}8틱", compact)),
            bool(re.search(r"프로세스[^0-9.]{0,24}13틱", compact)),
            "모의" in text,
            "switch-compare" in cited,
        ]
        badge = "충족" if all(checks) else "미충족"
        summary = f"댓글 수치와 출처 확인 {sum(checks)}/4"
        expected = {"switch-compare"}
    else:
        expected = TARGETS
        criteria = [CHUNKS[k]["title"] for k in sorted(TARGETS)]
        checks = [k in cited for k in sorted(TARGETS)]
        badge = f"{sum(checks)}/{len(TARGETS)}건"
        summary = f"대상 원문 {len(original & expected)}/4건 확보 · 대상 글 {badge} 인용"
    return dict(
        row,
        criteria=criteria,
        marks=list(map(int, checks)),
        badge=badge,
        summary=summary,
        read_count=len(original & expected),
        cited_count=len(cited & expected),
        expected=len(expected),
    )


def load(fresh):
    if not fresh and (DEST / "observations.json").exists():
        saved = json.loads((DEST / "observations.json").read_text())
    else:
        runs = {r["key"]: r for r in latest("compare") if not r.get("error")}
        tests = {r["key"]: r for r in latest("replay") if not r.get("error")}
        try:
            rows = [runs[f"{q}-{stage}-1"] for q in CASES for stage in STAGES]
            replay = [
                tests[f"{q}-{mode}-{flag}"] for q in TAGS for mode in CONDITIONS for flag in [False, True]
            ]
        except KeyError as exc:
            raise SystemExit(f"저장된 응답이 없습니다. {exc} · --run으로 누락된 건만 재실행하세요.") from exc
        top = [r for r in json.loads((OUT / "top_k.json").read_text()) if r["q"].startswith("Q")]
        saved = dict(snapshot=STAMP, answers=rows, replay=replay, retrieval=top)
    if saved["snapshot"] != STAMP or len(saved["answers"]) != 10:
        raise ValueError("발표 실험 자료가 일치하지 않습니다.")
    if len({(r["model"], r["api"], r["k"]) for r in saved["answers"]}) != 1:
        raise ValueError("모델과 API, K를 일치시켜야 합니다.")
    for q in CASES:
        part = [r for r in saved["answers"] if r["q"] == q]
        if {r["stage"] for r in part} != set(STAGES) or any(r["question"] != QUESTIONS[q] for r in part):
            raise ValueError("단계 또는 질문 불일치")
        starts = {tuple(x["id"] for x in r["trace"][0]["hits"]) for r in part if r["stage"] != "llm"}
        if len(starts) != 1:
            raise ValueError("최초 검색 결과가 달라졌습니다.")
    return saved


def main(fresh=False):
    DEST.mkdir(exist_ok=True)
    saved = load(fresh)
    rows = [score(r) for r in saved["answers"]]
    top = saved["retrieval"]
    k = recommend(top)
    if k != rows[0]["k"]:
        raise ValueError("검색 평가와 답변의 K 불일치")
    first = rows[0]
    lines = [
        "# 어떤 상황에서 게시판을 더 읽어야 할까?",
        "",
        "[질문별 답변과 호출 과정](compare.html) · [수치 CSV](scores.csv) · [실행 원자료](observations.json) · [재현 방법](../README.md)",
        "",
        f"시드 30개와 실험용 30개를 합친 60개 글 · 글당 청크 1개 · {first['model']} · 질문 2개 × 누적 5단계 × 1회",
        "",
        "## 1. 왜 상위 세 개로 시작했나?",
        "",
        "정답 근거가 있는 개발 질문 9개로 여섯 가지 K를 비교했다. 각 기준 사실을 뒷받침할 글이 하나라도 검색됐는지 계산했다. 이 비율이 평균 75% 이상인 후보 중 관련 글 검색의 평균 F1이 가장 높은 K를 골랐다.",
        "",
        "| K | 벡터 근거 확보율 | 키워드 근거 확보율 | 벡터 정밀도 | 벡터 재현율 | 평균 F1 |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for size in KS:
        a = [r for r in top if r["k"] == size and r["method"] == "vector"]
        b = [r for r in top if r["k"] == size and r["method"] == "keyword"]
        vals = [avg(a, "coverage"), avg(b, "coverage"), avg(a, "precision"), avg(a, "recall"), avg(a, "f1")]
        lines.append(
            f"| {'**' + str(size) + '**' if size == k else size} | " + " | ".join(map(pct, vals)) + " |"
        )
    lines += [
        "",
        f"선택한 K는 **{k}**다. 더 늘리면 누락은 줄지만 무관한 글도 늘어난다. 이 수치는 검색 지표다. 답변에서 댓글 수치와 출처, 대상 글 인용 여부를 따로 확인했다.",
        "",
    ]
    for q, title in zip(CASES, ["2. 실제 댓글을 근거로 답했나?", "3. 조건에 맞는 글을 모두 읽었나?"]):
        subset = [r for r in rows if r["q"] == q]
        lines += [
            "## " + title,
            "",
            "> " + QUESTIONS[q],
            "",
            "스레드 8틱, 프로세스 13틱, 모의 실험 표시, 해당 게시글 인용을 각각 확인했다. 숫자는 게시판의 가상 실험값이다."
            if q == "Q01"
            else "실험 게시판에서 전환실습 태그에 해당하는 글은 4개다. 원문 확보와 최종 인용을 게시글 ID로 대조했다. 인용이 요약의 정확성까지 보장하지는 않는다.",
            "",
            "| 누적 단계 | 확인 결과 | 실제 호출 | 모델 요청 합계 |",
            "|---|---|---|---:|",
        ]
        for name, r in zip(NAMES, subset):
            chain = " → ".join(r["tools"]) or "없음"
            lines.append(f"| {name} | {r['summary']} | {chain} | {r['metrics']['model_ms'] / 1000:.2f}초 |")
        if q == "Q05":
            g = subset[-1]
            lines += ["", "### 최종 단계의 판단과 행동", ""]
            for d in g["decisions"]:
                if d["kind"] == "plan":
                    continue
                reason = re.sub("[a-f0-9]{24}", "해당 글", str(d.get("reason", "")))
                lines.append(
                    f"- 모델은 근거가 **{'충분' if d['sufficient'] else '부족'}**하다고 보고 `{d['action']}`을 제안했다. {reason}"
                )
            lines += ["", "코드가 개입한 항목 · " + (" / ".join(g["guards"]) or "없음"), ""]
        lines += ["", "<details><summary>실제 답변 5개 펼치기</summary>", ""]
        for name, r in zip(NAMES, subset):
            lines += [
                "#### " + name,
                "",
                *[("> " + s).rstrip() for s in r["answer"].splitlines()],
                "",
                "자료 번호 · "
                + (" / ".join(f"[{i}] {d['title']}" for i, d in enumerate(r["docs"], 1)) or "없음"),
                "",
            ]
        lines += ["</details>", ""]
    lines += [
        "## 4. 상세 조회 응답이 사라지면 복구할 수 있나?",
        "",
        "다음 행동을 고정하고 실제 Atlas와 MCP를 사용한 별도 실험이다. 최초 조회에서 찾은 대상 글은 2개였다. 유실 조건에서는 첫 번째 상세 조회 성공 응답을 한 번만 폐기했다. 답변 생성은 하지 않았다.",
        "",
        "| 조건 | 보완 끔 | 보완 켬 | 보완 켰을 때 MCP 호출 수 |",
        "|---|---:|---:|---:|",
    ]
    for mode, label in CONDITIONS.items():
        off, on = [r for r in saved["replay"] if r["condition"] == mode]
        lines.append(
            f"| {label} | {off['after']}/{off['expected']} | {on['after']}/{on['expected']} | {len(on['trace']) - 1}회 |"
        )
    lines += [
        "",
        "## 해석 범위",
        "",
        "- 첫 검색은 앱이 실행했다. 두 질문 모두 RAG를 사용한 네 단계의 최초 글 ID와 순서가 동일했다. MCP는 도구 호출 규약이고, Agent는 결과를 본 뒤 다음 행동을 제안한다. 허용한 도구를 매번 쓰지는 않는다.",
        "- 모델 요청 합계는 임베딩과 생성 HTTP 요청 시간이다. 대기열과 MCP 시작 시간은 제외했다. 병렬 실행과 네트워크 상태의 영향을 받으며 각 단계가 한 번뿐이므로 속도 순위로 해석할 수 없다.",
        "- 범위를 줄이기 전에 이미 생성한 두 질문의 첫 회차를 사용했다. 미리 선정한 대표 질문에 전체 목록 확인이 필요한 사례를 추가했다. 결과는 사례 비교에 한정한다. 별도 LLM 채점과 사람의 교차 검증은 수행하지 않았다.",
        "",
    ]
    (DEST / "README.md").write_text("\n".join(lines))
    (DEST / "observations.json").write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n")
    payload = json.dumps(
        dict(questions={q: QUESTIONS[q] for q in CASES}, labels=NAMES, stages=STAGES, rows=rows),
        ensure_ascii=False,
    ).replace("<", r"\u003c")
    (DEST / "compare.html").write_text(
        (HERE / "viewer.html").read_text().replace("__OBSERVATIONS__", payload)
    )
    with (DEST / "scores.csv").open("w", encoding="utf-8-sig", newline="") as f:
        cols = [
            "q",
            "stage",
            "summary",
            "read_count",
            "cited_count",
            "expected",
            "model_ms",
            "elapsed_ms",
            "api_calls",
            "failed_calls",
            "tool_calls",
            "input_tokens",
            "output_tokens",
        ]
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({**r, **r["metrics"]})
    print("발표용 답변", len(rows), "건 · MCP 복구", len(saved["replay"]), "건 ·", DEST)


if __name__ == "__main__":
    main()
