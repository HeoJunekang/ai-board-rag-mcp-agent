"""실제 DB나 Gemini 호출 없이 F안 화면과 읽기 전용 초안 점검을 검증한다."""
import os
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from bson import ObjectId

from draft_review import review_draft


class BoardTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.dict(os.environ, MONGODB_URI="mongodb://localhost:27017"), patch("pymongo.MongoClient"):
            import main
            cls.main = main
        cls.main.app.testing = True
        cls.client = cls.main.app.test_client()

    def setUp(self):
        self.id = ObjectId()
        self.post = {"_id": self.id, "title": "레지스터 <질문>", "body": "본문입니다.",
                     "tags": ["운영체제", "스레드"], "author": "준강",
                     "created_at": datetime.now(timezone.utc),
                     "comments": [{"author": "학생", "body": "답변", "createdAt": datetime.now(timezone.utc)}]}
        self.collection = patch.object(self.main, "posts")
        self.posts = self.collection.start()
        self.addCleanup(self.collection.stop)
        self.posts.find.return_value.sort.return_value = [self.post]
        self.posts.find_one.return_value = self.post
        self.posts.insert_one.return_value.inserted_id = self.id

    def test_templates(self):
        for path, text in [("/", "레지스터 &lt;질문&gt;"), ("/posts/new", "AI로 점검하기"),
                           (f"/posts/{self.id}", "댓글 1개"), ("/assistant", "MCP")]:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertIn(text, response.text)
                self.assertIn("board.css", response.text)

    def test_empty(self):
        self.posts.find.return_value.sort.return_value = []
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_create_and_comment(self):
        data = {"title": "질문", "author": "준강", "body": "본문", "tags": ["태그"]}
        response = self.client.post("/api/posts", json=data)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json["id"], str(self.id))
        self.posts.update_one.return_value.matched_count = 1
        response = self.client.post(f"/api/posts/{self.id}/comments", data={"author": "준강", "body": "댓글"})
        self.assertEqual(response.status_code, 303)
        self.assertIn("commented=1", response.location)
        self.assertEqual(self.posts.update_one.call_args.args[1]["$push"]["comments"]["body"], "댓글")

    @patch.dict(os.environ, GEMINI_API_KEY="")
    def test_missing_key_and_invalid_input(self):
        self.assertEqual(self.client.post("/api/posts/review", json={}).status_code, 400)
        self.assertEqual(self.client.post("/api/posts/review", json={"title": "제목", "body": "내용"}).status_code, 503)

    @patch.dict(os.environ, GEMINI_API_KEY="fake")
    @patch("draft_review.ask_llm", return_value='{"title":"추천 제목","reason":"답변이 있어요","reply_to":1}')
    @patch("draft_review.run_request")
    def test_review(self, run, llm):
        run.side_effect = [
            {"result": {"assessment": "유사", "candidates": [{"post_id": str(self.id)}]}},
            {"result": {**self.post, "id": str(self.id)}},
            {"result": {"tags": ["문맥교환"]}},
        ]
        response = self.client.post("/api/posts/review", json={"title": "제목", "body": "내용"})
        self.assertEqual(response.status_code, 200)
        result = response.json
        self.assertTrue(result["recommend_reply"])
        self.assertEqual(result["tools"], ["detect_duplicate", "get_post", "suggest_tags"])
        self.assertEqual(result["sources"][0]["url"], "/posts/" + str(self.id))
        self.assertIn("답변", llm.call_args.args[0])
        self.posts.insert_one.assert_not_called()
        self.posts.update_one.assert_not_called()

    @patch("draft_review.ask_llm", return_value="invalid")
    @patch("draft_review.run_request")
    def test_no_sources_or_bad_suggestion(self, run, llm):
        run.side_effect = [{"result": {"assessment": "근거 없음", "candidates": []}}, {"error": "태그 생성 실패"}]
        result = review_draft("원래 제목", "내용")
        self.assertFalse(result["recommend_reply"])
        self.assertEqual(result["title"], "원래 제목")
        self.assertIn("태그 생성 실패", result["warning"])

    @patch.dict(os.environ, GEMINI_API_KEY="fake")
    @patch("draft_review.run_request", return_value={"error": "연결 실패"})
    def test_mcp_failure(self, run):
        response = self.client.post("/api/posts/review", json={"title": "제목", "body": "내용"})
        self.assertEqual(response.status_code, 502)
        self.assertIn("연결 실패", response.json["error"])
