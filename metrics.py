"""요청별 측정. 질문, 본문, API 키는 로그에 남기지 않는다."""
import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

CURRENT = ContextVar("metrics", default=None)
LOG = Path(__file__).with_name("agent.jsonl")


@contextmanager
def measure():
    events = []
    token = CURRENT.set(events)
    try:
        yield events
    finally:
        CURRENT.reset(token)


def record(events):
    target = CURRENT.get()
    if target is not None:
        target.extend(events)


def elapsed(start):
    return round((perf_counter() - start) * 1000)


def finish(reply, events, start, intent, steps):
    usage = {
        "elapsed_ms": elapsed(start),
        "api_calls": len(events),
        "embedding_calls": sum(e["kind"] == "embedding" for e in events),
        "api_errors": sum(e["failed"] for e in events),
        "http_errors": [e.get("http") for e in events if e["failed"]],
        "input_tokens": sum(e["input"] for e in events),
        "output_tokens": sum(e["output"] for e in events),
        "tool_calls": len([s for s in steps if s["name"] != "rag_search"]),
    }
    audit = {"run_id": uuid4().hex, "intent": intent, "trace": steps, "metrics": usage}
    row = {**audit, "time": datetime.now(timezone.utc).isoformat(),
           "stage": reply.get("stage", "draft"), "api": events,
           "status": "error" if reply.get("error") else "partial" if reply.get("warning") else "ok"}
    try:
        with LOG.open("a", encoding="utf8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        logging.warning("Agent 실행 로그 파일을 열지 못했습니다.")
    return {**reply, **audit}
