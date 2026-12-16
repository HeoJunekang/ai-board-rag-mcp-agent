"""Shared pacing for CLI experiments and their stdio children only."""

import os
import time
from pathlib import Path


def reserve(delay=0):
    import fcntl

    path = Path(__file__).parent / "results" / "study" / ".next-request"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.seek(0)
        now = time.time()
        start = max(float(f.read() or 0), now)
        f.seek(0)
        f.truncate()
        f.write(str(max(start, now + delay) if delay else start + 60 / float(os.environ["STUDY_RPM"])))
    if not delay:
        time.sleep(max(0, start - time.time()))


def retry(error, attempt):
    import json

    if error.code not in (429, 503, 502, 504):
        raise error
    delay = (
        int(error.headers.get("Retry-After", "0")) if error.headers.get("Retry-After", "").isdigit() else 0
    )
    try:
        body = json.load(error)["error"]
        for detail in body.get("details", []):
            if "retryDelay" in detail:
                delay = max(delay, int(float(detail["retryDelay"].rstrip("s"))) + 1)
            if any("perday" in v.get("quotaId", "").lower() for v in detail.get("violations", [])):
                raise RuntimeError("일일 할당량 초과")
    except (KeyError, ValueError, TypeError):
        pass
    error.close()
    if delay > 120 or attempt >= 3:
        raise error
    reserve(delay or (15 * (attempt + 1) if error.code == 429 else 2**attempt))
