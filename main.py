# This is a sample Python script.
import os

from bson import ObjectId
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from dns.resolver import reset_default_resolver
from flask import Flask, render_template, Response, abort, jsonify, request, redirect, url_for
from pymongo import MongoClient

SEOUL_TZ = ZoneInfo("Asia/Seoul")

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
    post_list = list(posts.find()) #결과 조회 리스트로나옴

    if post_list is None:
        return Response("등록된 글이 없습니다.", mimetype="text/plain")

    for post in post_list:
        post["display_date"] = format_seoul_time(post.get("created_at"), "%Y-%m-%d")

    return render_template("posts.html", posts=post_list)


def utc_timestamp(value):
    if not isinstance(value, datetime):
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def post_summary(post):
    return {
        "id": str(post["_id"]),
        "title": post["title"],
        "author": post.get("author") or "익명",
        "tags": post.get("tags") or [],
        "created_at": utc_timestamp(post.get("created_at")),
    }


def find_post(post_id):
    if not ObjectId.is_valid(post_id):
        return None
    return posts.find_one({"_id": ObjectId(post_id)})


@app.get("/api/posts")
def get_posts():
    return jsonify([post_summary(post) for post in posts.find()])


@app.get("/api/posts/<post_id>")
def get_post_detail(post_id):
    post = find_post(post_id)
    if post is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404

    comments = [
        {
            "author": comment.get("author") or "익명",
            "body": comment.get("body", ""),
            "created_at": utc_timestamp(comment.get("created_at") or comment.get("createdAt")),
        }
        for comment in post.get("comments") or []
    ]
    return jsonify({**post_summary(post), "body": post.get("body", ""), "comments": comments})


#게시글 보기
@app.get('/posts/<post_id>')
def post_detail(post_id):
    post = find_post(post_id)
    if post is None:
        abort(404)

    for comment in post.get("comments") or []:
        created_at = comment.get("created_at") or comment.get("createdAt")
        comment["display_time"] = format_seoul_time(created_at, "%Y-%m-%d %H:%M")

    return render_template("post_detail.html", post=post)

# 글쓰기 후 db등록
@app.post("/posts")
def create_post():
    title = request.form.get("title", "").strip()
    author = request.form.get("author", "").strip()
    body = request.form.get("body", "").strip()

    if not title or not author or not body:
        abort(400, description="제목, 작성자, 본문을 모두 입력해 주세요.")

    raw_tags = request.form.get("tags", "")
    tags = [tag.strip() for tag in raw_tags.split(",") if tag.strip()]

    result = posts.insert_one({
        "title": title,
        "author": author,
        "body": body,
        "tags": tags,
        "created_at": datetime.now(timezone.utc),
    })

    return redirect(
        url_for("post_detail", post_id=result.inserted_id),
        code=303,
    )



#글쓰기 창 이동
@app.get('/posts/new')
def new_post():
    return render_template("new_post.html")

@app.post('/api/posts/<id>/comments')
def post_comment(id):

    if not ObjectId.is_valid(id):
        abort(404)

    author = request.form.get("author", "").strip()
    body = request.form.get("body", "").strip()

    if not author or not body:
        abort(400, description="작성자, 본문을 모두 입력해 주세요.")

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
        abort(404)

    return redirect(
        url_for("post_detail", post_id=id),
        code=303,
    )


if __name__ == '__main__':
    app.run(debug=True)
