import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import adaptive
from evaluation.retrieval import retrieval
from experiments.dataset import fixtures, snapshot
from experiments.report import load, score
from experiments.study_io import KEYS, QUESTIONS, TRUTH
from experiments.top_k import KS, recommend
from guardrails import bad_refs, citation_ids, number_warnings, repair_action
from rag_prepare import post_chunks
from rag_search import top_chunks_for


class StudyTests(unittest.TestCase):
    def test_fixed_board(self):
        self.assertEqual(len(fixtures()), 60)
        self.assertEqual(snapshot(), snapshot())
        self.assertEqual({len(post_chunks(p)) for p in fixtures()}, {1})
        self.assertEqual(len(QUESTIONS), 15)
        self.assertEqual(set(QUESTIONS), set(TRUTH))
        for r in TRUTH.values():
            for _, *keys in r["facts"]:
                self.assertTrue(keys and set(keys) <= set(KEYS.values()))

    def test_k(self):
        items = [dict(score=x) for x in range(10)]
        self.assertEqual([d["score"] for d in top_chunks_for(items, 2)], [9, 8])
        for k in (False, 0, -1):
            with self.assertRaises(ValueError):
                top_chunks_for(items, k)
        rows = [
            dict(
                q=q,
                k=k,
                method="vector",
                coverage=1 if k >= 3 else 0.25,
                f1=(1 / k if q.startswith("Q") else k),
            )
            for k in KS
            for q in QUESTIONS
        ]
        self.assertEqual(recommend(rows), 3)

    def test_alternatives(self):
        r = retrieval(["A", "C"], [["one", "A", "B"], ["two", "A"]])
        self.assertEqual((r["precision"], r["recall"], r["coverage"]), (0.5, 0.5, 1))
        self.assertIsNone(retrieval(["x"], [])["coverage"])

    def test_observed_comparison(self):
        sample = load(False)
        self.assertEqual(len(sample["answers"]), 10)
        self.assertEqual(len(sample["replay"]), 4)
        for r in sample["answers"]:
            obs = score(r)
            self.assertLessEqual(obs["read_count"], obs["expected"])
            self.assertLessEqual(obs["cited_count"], obs["expected"])

    def test_comment_ownership_and_citation(self):
        i = next(k for k, v in KEYS.items() if v == "switch-compare")
        row = dict(
            q="Q01", docs=[dict(id=i, full=True)], answer="모의 실험에서 스레드 8틱, 프로세스 13틱 [1]"
        )
        self.assertEqual(score(row)["marks"], [1, 1, 1, 1])
        row["answer"] = "모의 실험에서 스레드 13틱, 프로세스 8틱 [2]"
        self.assertEqual(score(row)["marks"], [0, 0, 1, 0])

    def test_listing_is_not_full_text(self):
        i = next(k for k, v in KEYS.items() if v == "switch-compare")
        r = score(dict(q="Q05", docs=[dict(id=i)], answer="목록 [1]"))
        self.assertEqual((r["read_count"], r["cited_count"]), (0, 1))

    def test_guard(self):
        self.assertEqual(citation_ids("글 [1, 2] [3]"), {1, 2, 3})
        self.assertTrue(bad_refs("글 [5]", [{}]))
        self.assertEqual(number_warnings([dict(text="두 개, 13틱")], "99틱 [1]"), ["99틱"])
        p = dict(action="finish", missing=[])
        action = repair_action("운영체제 태그 글 모두 요약", p, [], [], False, [], [])
        self.assertEqual(action[:2], ("search_posts", {"tag": "운영체제"}))
        action = repair_action("전체 요약", p, [], ["D"], True, [], [])
        self.assertEqual(action[0], "get_post")

    def test_cumulative(self):
        post = dict(post_id="a", title="test", chunk_index=0, text="자료", score=0.9)
        with (
            patch("adaptive.embed_question", return_value=[1]),
            patch("adaptive.score_chunks", return_value=[post]),
            patch("adaptive.answer", return_value="답 [1]"),
            patch("adaptive.run_request") as mcp,
        ):
            llm = adaptive.run(None, "질문", "llm")
            rag = adaptive.run(None, "질문", "rag")
        self.assertEqual(llm["docs"], [])
        self.assertEqual(rag["tools"], ["rag_search"])
        self.assertEqual(rag["sources"][0]["post_id"], "a")
        mcp.assert_not_called()

    def test_free_first_call(self):
        tool = SimpleNamespace(
            name="search_posts", description="tag", inputSchema={"properties": {"tag": {}}}
        )
        proposal = dict(action="search_posts", arguments={"tag": "태그"}, requirements=["목록"])
        with (
            patch("adaptive.plan", return_value=proposal),
            patch(
                "adaptive.decide",
                return_value=dict(action="finish", arguments={}, missing=[], covered=[dict(evidence=[1])]),
            ),
            patch(
                "adaptive.call_tool",
                new=AsyncMock(
                    return_value=dict(result=dict(posts=[dict(id="p", title="테스트")], has_more=False))
                ),
            ),
        ):
            s = adaptive.Session("태그 목록", None, 3, "agent")
            asyncio.run(s.loop(None, [tool], True))
            self.assertEqual(s.matched, ["p"])
            self.assertEqual([x["name"] for x in s.trace], ["search_posts"])

    def test_retry_one_detail(self):
        tool = SimpleNamespace(
            name="get_post", description="post", inputSchema={"properties": {"post_id": {}}}
        )
        s = adaptive.Session(
            "모든 글 요약", None, 3, "guard", docs=[dict(id="A")], matched=["A"], searched=True
        )
        call = AsyncMock(
            side_effect=[dict(error="lost"), dict(result=dict(id="A", title="t", body="b", comments=[]))]
        )
        with (
            patch("adaptive.plan", return_value=dict(requirements=["글"])),
            patch(
                "adaptive.decide",
                return_value=dict(action="finish", arguments={}, missing=[], covered=[dict(evidence=[1])]),
            ),
            patch("adaptive.call_tool", new=call),
        ):
            asyncio.run(s.loop(None, [tool]))
        self.assertEqual(call.await_count, 2)
        self.assertTrue(s.docs[0]["full"])
        self.assertEqual(s.trace[-1]["origin"], "guard")

    def test_web_adaptive(self):
        with (
            patch.dict(os.environ, MONGODB_URI="mongodb://localhost:27017", GEMINI_API_KEY="fake"),
            patch("pymongo.MongoClient"),
        ):
            import main

            fake = dict(
                answer="답",
                trace=[],
                tools=[],
                docs=["secret"],
                sources=[],
                metrics={},
                guards=[],
                warnings=[],
                decisions=[],
            )
            with patch("main.run_adaptive", return_value=fake) as run:
                client = main.app.test_client()
                self.assertIn("adaptive", client.get("/assistant").text)
                data = client.post(
                    "/api/agent/run", json=dict(question="질문", stage="adaptive", study=True)
                ).json
                self.assertNotIn("docs", data)
                self.assertEqual(run.call_args.kwargs, {"route_first": True})
