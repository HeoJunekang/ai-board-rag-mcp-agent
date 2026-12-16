"""외부 서비스 없이 실행하는 단계별 Agent 및 API 회귀 테스트."""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.error import HTTPError

from agent import LIMITS, State, classify, loop, run_agent
from experiments.benchmark import evaluate
from metrics import measure
from mcp_client import call_tool
from llm import interaction

QUESTION = "운영체제 태그가 붙은 게시글을 모두 찾아 본문과 댓글을 요약해 줘."
CATALOG = [SimpleNamespace(name=name) for name in ("search_posts", "get_post", "suggest_tags")]
SEARCH = {"name": "search_posts", "arguments": {"tag": "운영체제"}}


def search_result(size=6):
    return {"result": {"posts": [{"id": str(i), "title": f"제목{i}"} for i in range(size)], "has_more": False}}


def invoke(handler):
    return asyncio.run(handler(None, CATALOG))


async def execute(session, name, args):
    if name == "search_posts":
        return search_result()
    return {"result": {"id": args["post_id"], "title": "글", "body": "본문", "comments": []}}


class AgentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.log = Path(temp.name) / "log.jsonl"
        self.start("metrics.LOG", new=self.log)
        self.start("agent.embed_question", return_value=[1])
        self.start("agent.score_chunks", return_value=[
            dict(post_id=str(i), title=f"제목{i}", text="본문", chunk_index=0, score=1)
            for i in range(3)])
        self.start("agent.run_request", side_effect=invoke)
        self.start("agent.ask_llm", return_value="근거 [1] [6] [99]")
        self.tool = self.start("agent.call_tool", side_effect=execute)
        self.plan = self.start("agent.choose", return_value=None)

    def start(self, target, **kwargs):
        change = patch(target, **kwargs)
        self.addCleanup(change.stop)
        return change.start()

    def test_same_input_adds_evidence(self):
        for stage, expected in [("rag", (3, 3, 0)), ("single", (6, 3, 1)), ("agent", (6, 6, 4))]:
            with self.subTest(stage=stage):
                result = run_agent(None, QUESTION, stage)
                self.assertEqual((len(result["found_ids"]), len(result["full_ids"]),
                                  result["metrics"]["tool_calls"]), expected)
                self.assertNotIn(99, [s["number"] for s in result["sources"]])
        calls = [c.args[2]["post_id"] for c in self.tool.await_args_list if c.args[1] == "get_post"]
        self.assertEqual(calls, ["3", "4", "5"])
        self.assertEqual(result["trace"][-1]["origin"], "guard")
        self.assertEqual([s["full"] for s in result["trace"]], [3, 3, 4, 5, 6])
        lines = self.log.read_text().splitlines()
        self.assertEqual(json.loads(lines[-1])["run_id"], result["run_id"])
        self.assertNotIn(QUESTION, lines[-1])

    def test_unread_comments_never_marked_absent(self):
        model = self.start("agent.ask_llm", return_value="확인한 글 [1]")
        result = run_agent(None, QUESTION, "single")
        self.assertNotIn("제목5", model.call_args.args[0])
        self.assertIn("제목5 [6] · 본문과 댓글 미확인", result["answer"])
        self.assertNotIn("댓글 없음", result["answer"])

    def test_model_decides(self):
        self.plan.side_effect = [SEARCH] + [{"name": "get_post", "arguments": {"post_id": i}} for i in "345"]
        reply = run_agent(None, QUESTION)
        self.assertEqual(reply["tools"], ["rag_search", "search_posts"] + ["get_post"] * 3)
        self.assertTrue(all(s["origin"] == "model" for s in reply["trace"][1:]))

    def test_fragment_is_not_a_complete_post(self):
        self.start("agent.score_chunks", return_value=[
            dict(post_id="1", title="제목", text="문단", chunk_index=i, score=1) for i in range(4)])
        result = run_agent(None, "긴 질문", "rag")
        self.assertEqual(result["full_ids"], [])
        self.assertEqual(result["found_ids"], ["1"])

    def test_repeat_stops(self):
        self.plan.return_value = SEARCH
        result = run_agent(None, "스레드 설명")
        self.assertIn("반복", result["answer"])
        self.tool.assert_awaited_once()

    def test_limit(self):
        self.plan.return_value = SEARCH
        self.tool.side_effect = None
        self.tool.return_value = search_result(20)
        state = State(QUESTION, "agent")
        self.tool.side_effect = lambda session, name, args: search_result(20) if name == "search_posts" else {
            "result": {"id": args["post_id"], "title": "a", "body": "본문", "comments": []}}
        asyncio.run(loop(state, None, CATALOG))
        self.assertEqual(len(state.steps), LIMITS["agent"])
        self.assertIn("최대", state.warnings[0])

    def test_tool_failure_reports_reason(self):
        self.tool.side_effect = None
        self.tool.return_value = {"error": "검색 조건 오류"}
        result = run_agent(None, QUESTION)
        self.assertIn("검색 조건 오류", result["answer"])
        self.assertEqual(result["trace"][-1]["status"], "error")

    def test_reject_unknown_tool(self):
        self.plan.return_value = {"name": "bad", "arguments": {}}
        self.assertIn("등록되지", run_agent(None, "무슨 글이 있니")["warning"])
        self.tool.assert_not_awaited()

    def test_partial_answer_on_external_failure(self):
        error = HTTPError("secret", 429, "", {}, None)
        self.addCleanup(error.close)
        self.start("agent.ask_llm", side_effect=error)
        reply = run_agent(None, QUESTION, "single")
        self.assertIn("429", reply["error"])
        self.assertNotIn("secret", reply["error"])
        self.assertEqual(len(reply["sources"]), 6)

    def test_intents(self):
        self.assertEqual([classify(q) for q in ["큐가 뭐야", "이거 중복이야?", "제목 추천", "댓글 요약"]],
                         ["qa", "duplicate", "writing", "summary"])

    def test_grade_counts_unique_expected_ids(self):
        report = evaluate({"found_ids": ["a", "a", "b"], "full_ids": ["b"], "sources": []}, {"a", "c"})
        self.assertEqual(report, {"retrieved": 1, "complete": 0, "expected": 2, "cited": 0})

    def test_usage_across_mcp_boundary(self):
        session = AsyncMock()
        session.call_tool.return_value = SimpleNamespace(isError=False, structuredContent={"tags": ["a"]},
                                                        meta={"board_usage": [{"kind": "generation"}]})
        with measure() as api:
            asyncio.run(call_tool(session, "suggest_tags", {}))
            self.assertEqual(api, [{"kind": "generation"}])

    @patch("llm.time.sleep")
    @patch("llm.gemini_request")
    def test_retry_does_not_rerun_tool(self, request, wait):
        request.side_effect = [HTTPError("x", 429, "", {"Retry-After": "3"}, None), {"ok": True}]
        self.assertEqual(interaction(input="q"), {"ok": True})
        wait.assert_called_once_with(3)
        self.assertEqual(request.call_count, 2)


class RouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, MONGODB_URI="mongodb://localhost:27017"), patch("pymongo.MongoClient"):
            import main
        cls.app = main.app.test_client()

    def test_validation(self):
        for data in ({}, {"request": " "}, {"question": "a", "stage": []}, {"action": "review"}):
            self.assertEqual(self.app.post("/api/agent/run", json=data).status_code, 400)

    @patch.dict(os.environ, GEMINI_API_KEY="fake")
    @patch("main.run_agent")
    def test_links(self, run):
        run.return_value = {"sources": [{"post_id": "123", "title": "테스트"}], "tools": ["rag_search"]}
        r = self.app.post("/api/agent/run", json={"question": "큐", "stage": "single"})
        self.assertEqual(r.json["sources"][0]["url"], "/posts/123")
        self.assertEqual(run.call_args.args[2], "single")

    @patch("main.posts")
    def test_json_comment(self, posts):
        path = "/api/posts/" + "1"*24 + "/comments"
        posts.update_one.return_value.matched_count = 1
        self.assertEqual(self.app.post(path, json={"author": "a", "body": "b"}).status_code, 201)
        self.assertEqual(self.app.post(path, json=[]).status_code, 400)
        self.assertEqual(self.app.post(path, json=[1]).status_code, 400)
