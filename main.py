# This is a sample Python script.
import os

from bson import ObjectId
from datetime import datetime, timezone
from flask import Flask, render_template, abort, jsonify, request, redirect, url_for
from pymongo import MongoClient
from pymongo.errors import PyMongoError
from werkzeug.exceptions import BadRequest

from adaptive import run as run_adaptive
from agent import LIMITS, run_agent, run_draft
from mcp_client import run_request
from post_service import POST_NOT_FOUND, SEOUL_TZ, find_post, post_detail_data, post_summary
from rag_search import run_rag

app = Flask(__name__)
client = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=5000)
posts = client["board"]["posts"]

def format_seoul_time(value, date_format):
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(SEOUL_TZ).strftime(date_format)


#홈화면
@app.get("/")
def home():
    post_list = list(posts.find({}, {"title": 1, "author": 1, "tags": 1, "comments.author": 1,
                                    "created_at": 1}).sort([("created_at", -1), ("_id", -1)]))

    for post in post_list:
        post["display_date"] = format_seoul_time(post.get("created_at"), "%Y-%m-%d")

    return render_template("posts.html", posts=post_list)


@app.get("/assistant")
def assistant_page():
    return render_template("assistant.html")


@app.post("/api/rag/ask")
def ask_rag():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="JSON 객체를 보내 주세요."), 400

    question = data.get("question")
    if not isinstance(question, str) or not question.strip():
        return jsonify(error="질문을 입력해 주세요."), 400

    if not os.getenv("GEMINI_API_KEY"):
        return jsonify(error="Flask 실행 설정에 GEMINI_API_KEY를 추가해 주세요."), 503

    try:
        result = run_rag(client["board"]["rag_chunks"], question.strip())
    except PyMongoError as error:
        app.logger.warning("RAG 검색 실패 (%s)", type(error).__name__)
        return jsonify(error="게시글 검색에 실패했어요. 잠시 후 다시 시도해 주세요."), 503
    except (OSError, RuntimeError) as error:
        app.logger.warning("Gemini 요청 실패 (%s)", type(error).__name__)
        return jsonify(error="Gemini에서 답변을 받지 못했어요. 잠시 후 다시 시도해 주세요."), 502

    sources = [
        {**source, "url": url_for("post_detail", post_id=source["post_id"])}
        for source in result["sources"]
    ]
    return jsonify(answer=result["answer"], sources=sources)


@app.post("/api/mcp/ask")
def ask_mcp():
    data = request.get_json(silent=True)
    question = data.get("question") if isinstance(data, dict) else None
    if not isinstance(question, str) or not question.strip():
        return jsonify(error="질문을 입력해 주세요."), 400
    result = run_request(question=question.strip())
    for source in result.get("sources", []):
        source["url"] = url_for("post_detail", post_id=source["post_id"])
    return jsonify(result), 502 if "error" in result else 200


@app.post("/api/agent/run")
def ask_agent():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="JSON 객체를 보내 주세요."), 400
    if data.get("action") == "review":
        return review_post()
    question = data.get("question", data.get("request"))
    stage = data.get("stage", "agent")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 20000:
        return jsonify(error="질문을 1~20,000자로 입력해 주세요."), 400
    if not isinstance(stage, str) or (stage not in LIMITS and stage != "adaptive"):
        return jsonify(error="단계를 확인하세요."), 400
    if not os.getenv("GEMINI_API_KEY"):
        return jsonify(error="GEMINI_API_KEY 설정을 확인하세요."), 503
    if stage == "adaptive":
        data = run_adaptive(client["board"]["rag_chunks"], question.strip(), route_first=True)
        if data.get("error"):
            return jsonify(error="AI 도구 또는 응답을 확인하지 못했어요. 잠시 후 다시 시도해 주세요."), 502
        # Never send private tool arguments, entire evidence or raw prompts to the browser.
        result = {key: data[key] for key in ("answer","sources","metrics","tools")}
        result["trace"] = [{k:step[k] for k in ("name","status","origin","found","full")} for step in data["trace"]]
        result["decisions"] = [{"action":d.get("action"),"reason":str(d.get("reason",""))[:250],
                                "sufficient":d.get("sufficient")} for d in data["decisions"]]
        result["guard_count"] = len(data["guards"])
        result["warning"] = " / ".join(data["warnings"])
    else:
        result = run_agent(client["board"]["rag_chunks"], question.strip(), stage)
    for source in result["sources"]:
        source["url"] = url_for("post_detail", post_id=source["post_id"])
    return jsonify(result), 502 if "error" in result else 200


@app.post("/api/posts/review")
def review_post():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not all(
        isinstance(data.get(k), str) and data[k].strip() for k in ("title", "body")
    ):
        return jsonify(error="제목과 내용을 모두 입력해 주세요."), 400
    if not os.getenv("GEMINI_API_KEY"):
        return jsonify(error="AI 점검에는 GEMINI_API_KEY가 필요해요. 바로 등록도 가능해요."), 503
    if len(data["title"]) > 150 or len(data["body"]) > 20000:
        return jsonify(error="제목은 150자, 내용은 20,000자 이내로 입력해 주세요."), 400
    result = run_draft(data["title"].strip(), data["body"].strip())
    if "error" in result:
        return jsonify(result), 502
    for source in result["sources"]:
        source["url"] = url_for("post_detail", post_id=source["id"])
    return jsonify(result)


@app.post("/api/posts/<post_id>/summary")
def summarize_post(post_id):
    if not ObjectId.is_valid(post_id):
        return jsonify(error="게시글 ID 형식을 확인하세요."), 400
    if not os.getenv("GEMINI_API_KEY"):
        return jsonify(error="GEMINI_API_KEY 설정을 확인하세요."), 503
    result = run_request(tool_name="summarize_thread", arguments={"post_id": post_id})
    if "error" in result:
        return jsonify(result), 404 if result["error"] == POST_NOT_FOUND else 502
    return jsonify(result["result"])


@app.get("/api/posts")
def get_posts():
    return jsonify([post_summary(post) for post in posts.find()])


@app.get("/api/posts/<post_id>")
def get_post_detail(post_id):
    post = find_post(posts, post_id)
    if post is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404

    return jsonify(post_detail_data(post))


#게시글 보기
@app.get('/posts/<post_id>')
def post_detail(post_id):
    post = find_post(posts, post_id)
    if post is None:
        abort(404)

    post["display_date"] = format_seoul_time(post.get("created_at"), "%Y-%m-%d")
    for comment in post.get("comments") or []:
        created_at = comment.get("created_at") or comment.get("createdAt")
        comment["display_time"] = format_seoul_time(created_at, "%Y-%m-%d %H:%M")

    return render_template("post_detail.html", post=post)

def save_post(data, tags):
    title = data.get("title")
    author = data.get("author")
    body = data.get("body")

    if not all(isinstance(value, str) and value.strip() for value in (title, author, body)):
        abort(400, description="제목, 작성자, 본문을 모두 입력해 주세요.")
    if not isinstance(tags, list) or any(not isinstance(tag, str) for tag in tags):
        abort(400, description="태그는 문자열 리스트로 입력해 주세요.")

    result = posts.insert_one({
        "title": title.strip(),
        "author": author.strip(),
        "body": body.strip(),
        "tags": [tag.strip() for tag in tags if tag.strip()],
        "created_at": datetime.now(timezone.utc),
    })
    return result.inserted_id


@app.post("/api/posts")
def create_post_api():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="JSON 객체를 보내 주세요."), 400

    try:
        post_id = save_post(data, data.get("tags", []))
    except BadRequest as error:
        return jsonify(error=error.description), 400

    return jsonify(id=str(post_id)), 201


# 글쓰기 후 db등록
@app.post("/posts")
def create_post():
    tags = request.form.get("tags", "").split(",")
    post_id = save_post(request.form, tags)
    return redirect(
        url_for("post_detail", post_id=post_id),
        code=303,
    )


#글쓰기 창 이동
@app.get('/posts/new')
def new_post():
    return render_template("new_post.html")

@app.post('/api/posts/<id>/comments')
def post_comment(id):

    def invalid(message, status):
        if request.is_json:
            return jsonify(error=message), status
        abort(status, description=message)

    if not ObjectId.is_valid(id):
        return invalid(POST_NOT_FOUND, 404)
    data = request.get_json(silent=True) if request.is_json else request.form
    if not isinstance(data, dict) or not all(isinstance(data.get(k), str) and data[k].strip() for k in ("author", "body")):
        return invalid("작성자, 본문을 모두 입력해 주세요.", 400)
    author, body = data["author"].strip(), data["body"].strip()

    comment = {
        "author": author,
        "body": body,
        "created_at": datetime.now(timezone.utc),
    }
    result = posts.update_one(
        {"_id": ObjectId(id)},
        {"$push": {"comments": comment}},
    )
    #게시물
    if result.matched_count == 0:
        return invalid(POST_NOT_FOUND, 404)
    if request.is_json:
        return jsonify(post_id=id, author=author, body=body, created_at=comment["created_at"].isoformat()), 201

    return redirect(
        url_for("post_detail", post_id=id, commented=1, _anchor="posted"),
        code=303,
    )


if __name__ == '__main__':
    app.run(debug=True)
