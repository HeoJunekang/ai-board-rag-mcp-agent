"""Q1 전체 요약 검증. 모델 판단과 MCP 응답을 통제하고 실제 Agent 루프를 실행한다."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agent import State, run_agent, valid_detail
from experiments.guardrail import run_case
from test_agent import QUESTION, SEARCH, execute, invoke, search_result


def detail(i):
    return {"name": "get_post", "arguments": {"post_id": str(i)}}


def answer(prompt, **kwargs):
    posts = json.loads(prompt.split("\n", 1)[1])["posts"]
    return json.dumps({"items": [
        {"number": doc["number"], "summary": "본문 요약", "comment": "예시"} for doc in posts
    ]})


class SummaryTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.replace("metrics.LOG", new=Path(folder.name) / "agent.jsonl")
        self.replace("agent.embed_question", return_value=[1])
        self.replace("agent.score_chunks", return_value=[
            dict(post_id=str(i), title=f"제목{i}", text="본문: 글 내용", chunk_index=0, score=1)
            for i in range(3)])
        self.replace("agent.run_request", side_effect=invoke)
        self.tool = self.replace("agent.call_tool", side_effect=execute)
        self.writer = self.replace("agent.ask_llm", side_effect=answer)
        self.plan = self.replace("agent.choose", return_value=None)
        self.expected = set("012345")

    def replace(self, name, **kwargs):
        change = patch(name, **kwargs)
        self.addCleanup(change.stop)
        return change.start()

    def test_early_stop_after_one_detail(self):
        for enabled in [False, True]:
            self.plan.side_effect = [SEARCH, detail(3), None, None]
            row = run_case(None, QUESTION, self.expected, enabled, "normal")
            self.assertEqual(row["success"], enabled)
            self.assertEqual(row["summarized"], 6 if enabled else 4)
            self.assertEqual(row["coverage"]["missing_ids"], [] if enabled else ["4", "5"])

    def test_one_dropped_response_per_run(self):
        for enabled in [False, True]:
            self.plan.side_effect = [SEARCH, detail(3), detail(4), detail(5)]
            row = run_case(None, QUESTION, self.expected, enabled, "failure")
            self.assertEqual(row["injected"], ["3"])
            self.assertEqual(row["success"], enabled)
            self.assertEqual(row["metrics"]["tool_calls"], 5 if enabled else 2)
            if enabled:
                self.assertEqual(row["trace"][3]["origin"], "guard")
                self.assertEqual(row["trace"][2]["status"], "error")

    def test_permanent_failure_continues_and_reports_missing(self):
        async def always_fail_one(session, name, args):
            if args.get("post_id") == "3":
                return {"error": "상세 조회 실패"}
            return await execute(session, name, args)
        self.tool.side_effect = always_fail_one
        result = run_agent(None, QUESTION)
        self.assertEqual(result["coverage"]["status"], "partial")
        self.assertEqual(result["coverage"]["summarized"], 5)
        self.assertIn("제목3 [4] · 본문과 댓글 미확인", result["answer"])
        self.assertIn("상세 조회 실패", result["warning"])
        self.assertNotIn("제목3", self.writer.call_args.args[0])
        self.assertEqual([call.args[2]["post_id"] for call in self.tool.await_args_list[1:]],
                         ["3", "3", "4", "5"])

    def test_detail_contract(self):
        valid = {"id": "a", "title": "제목", "body": "내용", "comments": []}
        self.assertTrue(valid_detail(valid, "a"))
        for bad in ({"id": "b"}, {"body": " "}, {"comments": None}, {"comments": [{}]}):
            self.assertFalse(valid_detail({**valid, **bad}, "a"))
        self.assertFalse(valid_detail({"id": "a", "body": "본문"}, "a"))

    def test_match_scope_not_inferred_from_top_k(self):
        self.tool.side_effect = None
        self.tool.return_value = {"error": "검색 실패"}
        result = run_agent(None, QUESTION)
        self.assertFalse(result["coverage"]["scope_verified"])
        self.assertEqual(result["coverage"]["status"], "partial")
        self.writer.assert_not_called()
        self.tool.return_value = search_result(0)
        empty = run_agent(None, QUESTION)
        self.assertEqual(empty["coverage"]["status"], "complete")
        self.assertEqual(empty["sources"], [])
        self.assertEqual(empty["answer"], "조건에 맞는 글이 없어요.")

    def test_more_pages_cannot_be_complete(self):
        self.tool.side_effect = None
        self.tool.return_value = search_result(3)
        self.tool.return_value["result"]["has_more"] = True
        result = run_agent(None, QUESTION)
        self.assertEqual(result["coverage"]["verified"], 3)
        self.assertFalse(result["coverage"]["scope_verified"])
        self.assertIn("전체 요약 미완료", result["answer"])

    def test_wrong_tag_is_corrected(self):
        self.plan.return_value = {"name": "search_posts", "arguments": {"tag": "다른태그"}}
        result = run_agent(None, QUESTION)
        self.assertEqual(self.tool.await_args_list[0].args[2], {"tag": "운영체제"})
        self.assertEqual(result["trace"][1]["origin"], "guard")

    def test_retry_only_omitted_summary_and_ignore_unknown_id(self):
        first = json.dumps({"items": [{"number": i, "summary": "내용"} for i in (1, 2, 3, 4, 5, 5, 9)]})
        self.writer.side_effect = [first, json.dumps({"items": [{"number": 6, "summary": "마지막"}]})]
        result = run_agent(None, QUESTION)
        payload = json.loads(self.writer.call_args.args[0].split("\n", 1)[1])
        self.assertEqual([p["id"] for p in payload["posts"]], ["5"])
        self.assertEqual(result["coverage"]["status"], "complete")
        self.assertEqual(len(result["sources"]), 6)

    def test_blank_comment_summary_is_not_complete(self):
        self.replace("agent.score_chunks", return_value=[
            dict(post_id="0", title="제목0", text="본문: 요지\n\n댓글: 예시", chunk_index=0, score=1)])
        self.writer.side_effect = None
        self.writer.return_value = json.dumps({"items": [{"number": 1, "summary": "요지", "comment": ""}]})
        self.tool.side_effect = None
        self.tool.return_value = search_result(1)
        result = run_agent(None, QUESTION)
        self.assertEqual(result["coverage"]["unsummarized_ids"], ["0"])
        self.assertIn("요약 미확인", result["answer"])
        self.assertNotIn("댓글 없음", result["answer"])
        self.assertEqual(self.writer.call_count, 2)

    def test_detail_required_even_if_summary_exists(self):
        state = State(QUESTION, "agent")
        state.absorb("search_posts", search_result(1)["result"])
        state.absorb("summarize_thread", {"post_id": "0", "summary": "요지", "title": "제목"})
        self.assertEqual(state.pending(), ["0"])

    def test_mode_is_limited_to_all_summaries(self):
        for question, stage in [("글 하나만 요약해줘", "agent"), ("전체 글 목록", "agent"),
                                (QUESTION, "single"), (QUESTION, "rag")]:
            self.assertFalse(State(question, stage).whole_summary)

    def test_failed_rewrite_keeps_existing_rows(self):
        self.writer.side_effect = [json.dumps({"items": [{"number": 1, "summary": "남길 요약"}]}),
                                   TimeoutError()]
        reply = run_agent(None, QUESTION)
        self.assertEqual(reply["coverage"]["summarized"], 1)
        self.assertIn("남길 요약", reply["answer"])
        self.assertIn("보완 실패", reply["warning"])

    def test_last_lookup_stays_within_budget(self):
        async def unreliable(session, name, args):
            if name == "search_posts":
                return search_result(12)
            raise TimeoutError()
        self.tool.side_effect = unreliable
        result = run_agent(None, QUESTION)
        self.assertEqual(result["metrics"]["tool_calls"], 8)
        self.assertEqual(result["coverage"]["status"], "partial")
        self.assertEqual(result["coverage"]["verified"], 3)
        self.assertIn("시간 초과", result["warning"])

    def test_title_only_index_is_not_evidence(self):
        self.replace("agent.score_chunks", return_value=[
            dict(post_id="0", title="제목0", text="제목: 제목0\n\n태그: 운영체제", chunk_index=0, score=1)])
        self.tool.side_effect = [search_result(1), {"result": {"id": "1", "title": "틀린 글",
                                                            "body": "다른 글", "comments": []}},
                                 {"result": {"id": "0", "body": "필드 누락", "title": "제목0"}}]
        reply = run_agent(None, QUESTION)
        self.assertEqual(reply["coverage"]["missing_ids"], ["0"])
        self.writer.assert_not_called()

    def test_http_returns_guarded_result_even_if_client_asks_to_disable_it(self):
        import os
        with patch.dict(os.environ, MONGODB_URI="mongodb://localhost:27017", GEMINI_API_KEY="test"), \
                patch("pymongo.MongoClient"):
            from main import app
            res = app.test_client().post("/api/agent/run", json={"question": QUESTION, "guardrail": False})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json["coverage"]["status"], "complete")
        self.assertEqual(len(res.json["sources"]), 6)
        self.assertTrue(all(s["url"].endswith(s["post_id"]) for s in res.json["sources"]))
