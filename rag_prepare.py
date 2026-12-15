import os
import re

from pymongo import MongoClient, ReplaceOne

from llm import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embed_text

CHUNK_SIZE = 800
CHUNK_OVERLAP = 80
SENTENCE_END = re.compile(r"[.!?。！？](?=\s|$)")


def split_chunks(text: str) -> list[str]:
    chunks = []
    current = ""

    # Keep whole paragraphs together when they fit.
    for raw_paragraph in re.split(r"\n[ \t]*\n", text):
        paragraph = raw_paragraph.strip()
        if not paragraph:
            continue

        combined = f"{current}\n\n{paragraph}" if current else paragraph
        if len(combined) <= CHUNK_SIZE:
            current = combined
            continue
        if current:
            chunks.append(current)

        # Split oversized paragraphs at a sentence boundary when possible.
        start = 0
        while len(paragraph) - start > CHUNK_SIZE:
            window = paragraph[start:start + CHUNK_SIZE]
            boundary = None
            for match in SENTENCE_END.finditer(window, CHUNK_SIZE // 2):
                boundary = match.end()
            stop = start + (boundary or CHUNK_SIZE)
            chunks.append(paragraph[start:stop].strip())
            start = stop - CHUNK_OVERLAP
        current = paragraph[start:].strip()

    if current:
        chunks.append(current)
    return chunks


def post_chunks(post: dict) -> list[dict]:
    post_id = str(post["_id"])
    title = (post.get("title") or "").strip() or "제목 없음"
    sections = [f"제목: {title}"]

    body = (post.get("body") or "").strip()
    if body:
        sections.append(f"본문: {body}")
    tags = [tag.strip() for tag in post.get("tags") or [] if tag.strip()]
    if tags:
        sections.append(f"태그: {', '.join(tags)}")
    for comment in post.get("comments") or []:
        comment_body = (comment.get("body") or "").strip()
        if comment_body:
            sections.append(f"댓글: {comment_body}")

    return [
        {
            "_id": f"{post_id}:{index}",
            "post_id": post_id,
            "chunk_index": index,
            "title": title,
            "text": text,
            "embedding_model": EMBEDDING_MODEL,
            "embedding_dimensions": EMBEDDING_DIMENSIONS,
        }
        for index, text in enumerate(split_chunks("\n\n".join(sections)))
    ]


def index_posts(database) -> dict:
    source = list(database["posts"].find(
        {}, {"title": 1, "body": 1, "tags": 1, "comments.body": 1}
    ))
    collection = database["rag_chunks"]
    source_ids = {str(post["_id"]) for post in source}
    removed_post_ids = set(collection.distinct("post_id")) - source_ids
    stats = {"posts": len(source), "chunks": 0, "embedded": 0, "reused": 0, "removed": 0}

    for post in source:
        chunks = post_chunks(post)
        post_id = str(post["_id"])
        previous = {chunk["_id"]: chunk for chunk in collection.find({"post_id": post_id})}
        writes = []

        for chunk in chunks:
            saved = previous.pop(chunk["_id"], {})
            vector = saved.get("embedding")
            if (
                all(saved.get(field) == value for field, value in chunk.items())
                and isinstance(vector, list)
                and len(vector) == EMBEDDING_DIMENSIONS
            ):
                stats["reused"] += 1
                continue

            # Gemini's retrieval format gives each chunk its post title as context.
            embedding_input = f"title: {chunk['title']} | text: {chunk['text']}"
            chunk["embedding"] = embed_text(embedding_input)
            writes.append(ReplaceOne({"_id": chunk["_id"]}, chunk, upsert=True))

        # Finish embedding this post before replacing or removing its saved chunks.
        if writes:
            collection.bulk_write(writes)
            stats["embedded"] += len(writes)
        if previous:
            stats["removed"] += collection.delete_many({"_id": {"$in": list(previous)}}).deleted_count
        stats["chunks"] += len(chunks)

    if removed_post_ids:
        result = collection.delete_many({"post_id": {"$in": list(removed_post_ids)}})
        stats["removed"] += result.deleted_count

    return stats


def main():
    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("PyCharm 실행 설정에 MONGODB_URI를 추가해 주세요.")
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("PyCharm 실행 설정에 GEMINI_API_KEY를 추가해 주세요.")

    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        stats = index_posts(client["board"])
    print(f"게시글 {stats['posts']}건 · 청크 {stats['chunks']}건")
    print(f"임베딩 생성 {stats['embedded']}건 · 재사용 {stats['reused']}건 · 오래된 청크 정리 {stats['removed']}건")


if __name__ == "__main__":
    main()
