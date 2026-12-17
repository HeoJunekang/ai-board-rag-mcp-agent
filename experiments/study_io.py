import json
import os
from statistics import mean
from threading import Lock

from pymongo import MongoClient

from experiments.dataset import HERE, OUT, collections, fixtures, snapshot
from llm import BOARD_MODEL
from rag_prepare import post_chunks

QUESTIONS = json.loads((HERE / "questions.json").read_text())
TRUTH = json.loads((HERE / "ground_truth.json").read_text())
POSTS = fixtures()
KEYS = {str(p["_id"]): p["seed_key"] for p in POSTS}
CHUNKS = {p["seed_key"]: post_chunks(p)[0] for p in POSTS}
STAMP = snapshot()
LOCK = Lock()


def get_rows(name):
    path = OUT / (name + ".jsonl")
    return [json.loads(s) for s in path.read_text().splitlines() if s] if path.exists() else []


def append(name, row):
    OUT.mkdir(parents=True, exist_ok=True)
    with LOCK, (OUT / (name + ".jsonl")).open("a") as f:
        f.write(
            json.dumps(
                dict(row, snapshot=STAMP, model=BOARD_MODEL, api=os.getenv("STUDY_API", "interactions")),
                ensure_ascii=False,
            )
            + "\n"
        )


def avg(rows, field):
    a = [r[field] for r in rows if r.get(field) is not None]
    return mean(a) if a else None


def load_chunks():
    with MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=8000) as conn:
        db = collections(conn)
        chunks = list(db["rag_chunks"].find({}).sort("_id"))
        if len(chunks) != 60 or db["posts"].count_documents({"study": STAMP}) != 60:
            raise ValueError("먼저 python -m experiments.dataset 실행")
        for c in chunks:
            if c["study"] != STAMP or c["text"] != CHUNKS[KEYS[c["post_id"]]]["text"]:
                raise ValueError("실험 색인이 변경됐습니다.")
        return chunks
