import json
import os
from urllib.request import Request, urlopen

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"


def ask_llm(question: str) -> str:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("PyCharm 실행 설정에 GEMINI_API_KEY를 추가해 주세요.")

    request = Request(
        GEMINI_URL,
        data=json.dumps({
            "model": "gemini-4-hydrogen",
            "input": question,
        }).encode("utf-8"),
        headers={
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Api-Revision": "2026-05-20",
        },
        method="POST",
    )

    with urlopen(request, timeout=60) as response:
        result = json.load(response)

    answer_parts = []
    for step in result.get("steps", []):
        if step["type"] != "model_output":
            continue
        for part in step.get("content", []):
            if part["type"] == "text":
                answer_parts.append(part.get("text", ""))

    answer = "\n".join(answer_parts).strip()
    if not answer:
        raise RuntimeError("Gemini 응답에서 답변 텍스트를 찾지 못했습니다.")
    return answer


if __name__ == "__main__":
    print(ask_llm("스택과 큐의 차이를 한 문장으로 설명해줘."))
