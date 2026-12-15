import os
from math import sqrt

from pymongo import MongoClient

from llm import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embed_text


def embed_question(question: str) -> list[float]:
    question = question.strip()
    if not question:
        raise ValueError("질문을 입력해 주세요.")

    return embed_text(f"task: question answering | query: {question}")


def cosine_similarity(first: list[float], second: list[float]) -> float:
    if len(first) != len(second) or not first:
        raise ValueError("벡터의 길이가 같아야 합니다.")

    dot_product = sum(left * right for left, right in zip(first, second))
    first_length = sqrt(sum(value * value for value in first))
    second_length = sqrt(sum(value * value for value in second))
    if first_length == 0 or second_length == 0:
        raise ValueError("크기가 0인 벡터는 유사도를 계산할 수 없습니다.")

    return dot_product / (first_length * second_length)


def score_chunks(collection, question_vector: list[float]) -> list[dict]:
    criteria = {
        "embedding_model": EMBEDDING_MODEL,
        "embedding_dimensions": EMBEDDING_DIMENSIONS,
    }
    results = []
    for chunk in collection.find(criteria):
        results.append({
            "post_id": chunk["post_id"],
            "title": chunk["title"],
            "chunk_index": chunk["chunk_index"],
            "text": chunk["text"],
            "score": cosine_similarity(question_vector, chunk["embedding"]),
        })

    return results


def main():
    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise SystemExit("PyCharm 실행 설정에 MONGODB_URI를 추가해 주세요.")

    question = input("질문을 입력하세요: ")
    try:
        vector = embed_question(question)
    except ValueError as error:
        raise SystemExit(str(error)) from None

    with MongoClient(uri, serverSelectionTimeoutMS=5000) as client:
        results = score_chunks(client["board"]["rag_chunks"], vector)

    print(f"임베딩 모델: {EMBEDDING_MODEL}")
    print(f"벡터 길이: {len(vector)}")
    print(f"유사도를 계산한 청크: {len(results)}건")

    top_chunks = sorted(results, key=lambda chunk: chunk["score"], reverse=True)[:3]
    for rank, chunk in enumerate(top_chunks, start=1):
        print(f"\n{rank}. 게시글 제목: {chunk['title']}")
        print(f"청크 번호: {chunk['chunk_index']}")
        print(f"코사인 유사도: {chunk['score']:.4f}")
        print("청크 전체 텍스트:")
        print(chunk["text"])


if __name__ == "__main__":
    main()
