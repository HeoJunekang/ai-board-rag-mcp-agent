"""Reproducible control test. Real MCP reads, scripted actions, no Gemini answer generation."""

from unittest.mock import patch

import adaptive
from experiments.study_io import CHUNKS, KEYS, QUESTIONS, TRUTH, get_rows
from experiments.tasks import batch

TAGS = {"Q05": "전환실습"}
CONDITIONS = {"normal": "정상", "loss": "첫 상세 응답 유실"}


def run_case(q, mode, enabled):
    target = {key for _, *keys in TRUTH[q]["facts"] for key in keys}
    expected = len(target)
    rank = next(row for row in get_rows("ranks") if row["q"] == q)
    s = adaptive.Session(QUESTIONS[q], None, 3, "guard" if enabled else "agent")
    for key in rank["vector"][:3]:
        c = CHUNKS[key]
        s.put(dict(id=c["post_id"], title=c["title"], full=True, text=c["text"]))

    def count():
        return len(target & {KEYS[x["id"]] for x in s.docs if x.get("full")})

    before = count()
    s.step("rag_search", adaptive.perf_counter(), "recorded")

    def decide(*_):
        if not s.searched:
            return dict(action="search_posts", arguments={"tag": TAGS[q]})
        todo = adaptive.missing_titles(s.docs, s.matched)
        if todo:
            return dict(action="get_post", arguments={"post_id": todo[0]})
        return dict(action="finish", arguments={}, covered=[dict(evidence=[1])])

    real_call = adaptive.call_tool
    lost = False

    async def call(session, name, args):
        nonlocal lost
        result = await real_call(session, name, args)
        if result.get("error"):
            raise RuntimeError("실제 조회 실패")
        if mode == "loss" and name == "get_post" and not lost:
            lost = True
            return {"error": "테스트용 응답 유실"}
        return result

    async def handler(session, tools):
        with (
            patch("adaptive.plan", return_value=dict(requirements=["각 원문 읽기"])),
            patch("adaptive.decide", side_effect=decide),
            patch("adaptive.call_tool", new=call),
        ):
            return await s.loop(session, tools)

    result = adaptive.run_request(handler=handler, study=True)
    if result.get("error"):
        raise RuntimeError("실험용 MCP 연결 실패")
    if {KEYS[i] for i in s.matched} != target:
        raise ValueError("검색 목록과 평가표 불일치")
    if (mode == "loss") != lost:
        raise AssertionError("응답 유실 미실행")
    for step in s.trace:
        if step["origin"] == "model":
            step["origin"] = "script"
    return dict(
        q=q,
        condition=mode,
        enabled=enabled,
        expected=expected,
        before=before,
        after=count(),
        complete=count() == expected,
        trace=s.trace,
        guards=s.guards,
        warnings=s.warnings,
    )


if __name__ == "__main__":
    batch(
        "replay",
        [
            (f"{q}-{mode}-{flag}", (q, mode, flag))
            for q in TAGS
            for mode in CONDITIONS
            for flag in [False, True]
        ],
        run_case,
        1,
    )
