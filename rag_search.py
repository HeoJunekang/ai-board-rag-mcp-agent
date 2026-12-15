from llm import EMBEDDING_MODEL, embed_text


def embed_question(question: str) -> list[float]:
    question = question.strip()
    if not question:
        raise ValueError("질문을 입력해 주세요.")

    return embed_text(f"task: question answering | query: {question}")


def main():
    question = input("질문을 입력하세요: ")
    try:
        vector = embed_question(question)
    except ValueError as error:
        raise SystemExit(str(error)) from None

    print(f"임베딩 모델: {EMBEDDING_MODEL}")
    print(f"벡터 길이: {len(vector)}")


if __name__ == "__main__":
    main()
