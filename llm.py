import json
import math
import os
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from metrics import elapsed, record

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
EMBEDDING_MODEL = "gemini-embedding-2"
EMBEDDING_DIMENSIONS = 768
BOARD_MODEL = "gemini-3.5-flash-lite"


def gemini_request(path, payload, headers=None):
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("PyCharm 실행 설정에 GEMINI_API_KEY를 추가해 주세요.")

    request_headers = {
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    }
    if headers:
        request_headers.update(headers)

    request = Request(
        f"{GEMINI_BASE_URL}/{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers,
        method="POST",
    )
    start = time.perf_counter()
    data = None
    http_status = None
    try:
        with urlopen(request, timeout=60) as response:
            http_status = getattr(response, "status", 200)
            data = json.load(response)
            return data
    except HTTPError as exc:
        http_status = exc.code
        raise
    finally:
        usage = (data.get("usage") or {}) if isinstance(data, dict) else {}
        record([{"kind": "embedding" if path.endswith(":embedContent") else "generation",
                 "ms": elapsed(start), "failed": data is None, "http": http_status,
                 "input": usage.get("total_input_tokens") or 0,
                 "output": usage.get("total_output_tokens") or 0}])


def embed_text(text: str) -> list[float]:
    result = gemini_request(
        f"models/{EMBEDDING_MODEL}:embedContent",
        {
            "content": {"parts": [{"text": text}]},
            "output_dimensionality": EMBEDDING_DIMENSIONS,
        },
    )
    values = result.get("embedding", {}).get("values")
    if (
        not isinstance(values, list)
        or len(values) != EMBEDDING_DIMENSIONS
        or any(type(value) not in (int, float) or not math.isfinite(value) for value in values)
    ):
        raise RuntimeError("Gemini에서 유효한 임베딩 벡터를 받지 못했습니다.")
    return values


def interaction(**payload):
    headers = {"Api-Revision": "2026-05-20"}
    try:
        return gemini_request("interactions", payload, headers=headers)
    except HTTPError as error:
        if error.code not in (429, 503):
            raise
        # 도구를 다시 실행하지 않고 실패한 생성 요청 하나만 재시도한다.
        delay = error.headers.get("Retry-After", "") if error.headers else ""
        if delay.isdigit() and int(delay) > 30:
            raise
        wait = int(delay) if delay.isdigit() else (10 if error.code == 429 else 1)
        error.close()
    time.sleep(wait)
    return gemini_request("interactions", payload, headers=headers)


def ask_llm(question: str, *, model: str = "gemini-4-hydrogen") -> str:
    return response_text(interaction(model=model, input=question))


def response_text(result: dict) -> str:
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
