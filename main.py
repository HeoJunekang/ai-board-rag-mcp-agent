# This is a sample Python script.
import os

from bson import ObjectId
from datetime import datetime, timezone
from dns.resolver import reset_default_resolver
from flask import Flask, render_template, Response, abort, request, redirect, url_for
from pymongo import MongoClient

app = Flask(__name__)
client = MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=5000)
posts = client["board"]["posts"]

@app.get("/")
def home():
    post_list = list(posts.find()) #결과 조회 리스트로나옴

    if post_list is None:
        return Response("등록된 글이 없습니다.", mimetype="text/plain")

    return render_template("posts.html", posts=post_list)
@app.get('/posts/<post_id>')
def post_detail(post_id):
    if not ObjectId.is_valid(post_id):
        abort(404)

    post = posts.find_one({"_id": ObjectId(post_id)})
    if post is None:
        abort(404)

    return render_template("post_detail.html", post=post)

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




@app.get('/posts/new')
def new_post():
    return render_template("new_post.html")

#@app.post("/posts")



if __name__ == '__main__':
    app.run(debug=True)
