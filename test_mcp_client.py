"""네트워크와 API 키 없이 Gemini 응답 처리만 검증한다."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from mcp_client import ask_gemini


class GeminiResultTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tools = [SimpleNamespace(name="search_posts", description="검색", inputSchema={})]
        self.session = AsyncMock()
        self.session.call_tool.return_value = SimpleNamespace(
            isError=False,
            structuredContent={
                "posts": [{"id": "abc", "title": "스택과 큐", "author": "학생"}],
                "has_more": False,
            },
        )
        self.selection = {"id": "s", "steps": [{
            "type": "function_call", "id": "c", "name": "search_posts", "arguments": {"tag": "자료구조"},
        }]}

    async def ask(self, *responses):
        with patch("mcp_client.interaction", side_effect=responses):
            return await ask_gemini(self.session, self.tools, "자료구조 글 찾아줘")

    async def test_missing_final_text_keeps_posts(self):
        reply = await self.ask(self.selection, {"steps": [{"type": "thought"}]})
        self.session.call_tool.assert_awaited_once()
        self.assertIn("스택과 큐", reply["answer"])
        self.assertEqual(reply["sources"][0]["post_id"], "abc")
        self.assertIn("최종 답변 생성", reply["warning"])

    async def test_timeout_after_empty_search(self):
        self.session.call_tool.return_value.structuredContent["posts"] = []
        reply = await self.ask(self.selection, TimeoutError())
        self.assertIn("게시글이 없어요", reply["answer"])
        self.assertIn("통신", reply["warning"])
        self.session.call_tool.assert_awaited_once()

    async def test_failed_selection_does_not_call_tool(self):
        reply = await self.ask({"steps": []})
        self.assertIn("도구 선택", reply["error"])
        self.session.call_tool.assert_not_awaited()

    async def test_normal_answer(self):
        final = {"steps": [{"type": "model_output", "content": [{"type": "text", "text": "검색 성공"}]}]}
        reply = await self.ask(self.selection, final)
        self.assertEqual(reply, {"tool": "search_posts", "answer": "검색 성공"})
