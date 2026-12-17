"""Build a fixed synthetic board, isolated from the application collections."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path

from bson import ObjectId
from pymongo import MongoClient

from llm import EMBEDDING_DIMENSIONS, EMBEDDING_MODEL, embed_text
from rag_prepare import post_chunks
from seed import seed_posts

HERE = Path(__file__).resolve().parent / "study"
OUT = HERE.parent / "results" / "study"
DB_NAMES = {"posts": "experiment_posts", "rag_chunks": "experiment_chunks"}

# key, title, body, tags, optional comment
EXTRA = [
    # Direct evidence
    (
        "switch-cost",
        "작업을 바꾸는 동안 CPU는 무엇을 할까?",
        "문맥 교환 동안 레지스터와 실행 위치를 저장하고 다음 작업의 상태를 복원하는 시간은 사용자 작업을 진행하지 못하는 오버헤드다.",
        "전환실습 CPU",
        "스터디에서는 이 시간을 계산 시간과 별도로 기록했다.",
    ),
    (
        "switch-space",
        "프로세스를 바꾸면 주소 변환은 어떻게 되나요?",
        "서로 다른 주소 공간의 프로세스로 전환할 때는 페이지 테이블 등 주소 변환에 필요한 문맥도 전환해야 한다. 같은 프로세스 내 스레드끼리는 주소 공간을 유지할 수 있다.",
        "전환실습 가상메모리",
        "",
    ),
    (
        "switch-tlb",
        "TLB는 문맥 교환 때마다 전부 비워질까?",
        "주소 공간이 바뀌면 기존 TLB 항목을 그대로 쓸 수 없어 변환 누락 비용이 들 수 있다. ASID 같은 주소 공간 구분자가 있으면 매번 모든 항목을 비울 필요는 없다.",
        "전환실습 TLB",
        "",
    ),
    (
        "switch-compare",
        "같은 프로그램에서 작업자를 바꾸는 편이 가벼운 이유",
        "같은 프로세스 안의 스레드 전환은 주소 공간 변경을 피할 수 있어 프로세스 간 문맥 교환보다 보통 가볍다. 실제 비용은 작업과 하드웨어에 따라 달라진다.",
        "전환실습 스레드",
        "우리 팀의 문맥 교환 모의 실험은 스레드 8틱, 프로세스 13틱이었다. 실측 시간이나 보편적인 배수가 아니다.",
    ),
    (
        "cache-warm",
        "전환 직후 처음 몇 번의 접근이 느려요",
        "다음 작업의 데이터가 CPU 캐시에 없으면 캐시 미스가 늘 수 있다. 문맥 교환의 간접 비용이며 항상 캐시를 비운다는 뜻은 아니다.",
        "성능 캐시",
        "",
    ),
    (
        "switch-register",
        "실행을 중단했다가 어떻게 같은 곳에서 이어 갈까?",
        "운영체제는 작업별로 프로그램 카운터, 스택 포인터 등 레지스터 값을 보존한다. 다시 선택되면 저장한 값으로 실행 상태를 복원한다.",
        "프로세서 레지스터",
        "",
    ),
    (
        "switch-exp",
        "작업 전환 비교에서 무엇을 고정해야 할까요?",
        "문맥 교환 비용을 비교할 때는 반복 횟수와 작업량을 맞추고 준비 구간을 분리한다. 측정 구간에 다른 작업이 섞였는지도 살핀다.",
        "벤치마크 측정",
        "파랑 조는 준비 구간 40회를 버리고 600회를 기록했다.",
    ),
    (
        "switch-load",
        "스레드를 늘리면 항상 빨라지나요?",
        "실행 가능한 스레드 수가 많으면 스케줄링과 문맥 교환 부담이 커질 수 있다. 대기 시간과 처리량을 함께 비교한다.",
        "성능 처리량",
        "",
    ),
    (
        "switch-stack",
        "스레드 전환에도 저장할 값이 있나요?",
        "주소 공간을 공유해도 스레드마다 스택과 레지스터 상태가 다르다. 다른 스레드로 바꿀 때에도 이 상태를 보존하고 복원해야 한다.",
        "스레드 레지스터",
        "",
    ),
    (
        "switch-boundary",
        "커널 모드에 들어가면 작업도 바뀌나요?",
        "모드 전환은 실행 권한의 변화다. 시스템 콜을 호출해 커널에서 처리한 뒤 같은 작업으로 돌아올 수 있으므로 매번 다른 작업으로 문맥 교환되지는 않는다.",
        "시스템콜 모드",
        "",
    ),
    # Adjacent concepts
    (
        "ready-queue",
        "실행을 기다리는 작업은 어디에 있을까?",
        "준비 큐에는 실행할 준비가 된 작업이 있다. 입출력을 기다리는 작업은 별도로 관리한다.",
        "스케줄링 큐",
        "",
    ),
    (
        "quantum",
        "시간 할당량이 너무 짧다면?",
        "라운드 로빈의 시간 할당량이 짧으면 작업을 더 자주 바꿀 수 있다. 응답성과 전환 부담을 함께 본다.",
        "스케줄링 시간",
        "",
    ),
    (
        "pool",
        "웹 서버의 작업자 풀",
        "요청마다 스레드를 새로 만드는 비용을 줄이려면 기존 작업자를 재사용할 수 있다.",
        "스레드 서버",
        "",
    ),
    (
        "process-exit",
        "프로세스 종료 상태를 수집하는 이유",
        "부모가 자식의 종료 상태를 수집하면 운영체제가 남겨 둔 관련 정보를 정리할 수 있다.",
        "프로세스 종료",
        "",
    ),
    (
        "memory-share",
        "별도 프로그램끼리 메모리를 공유하려면?",
        "두 프로세스가 공유 메모리를 각자 매핑해 사용할 수 있다. 이때도 동기화가 필요할 수 있다.",
        "프로세스 IPC",
        "",
    ),
    (
        "guard-page",
        "스택이 너무 커질 때",
        "스택 경계에 보호 페이지를 두면 경계를 넘는 접근을 발견하는 데 도움이 된다.",
        "메모리 스택",
        "",
    ),
    (
        "affinity",
        "작업을 같은 코어에 배치하는 이유",
        "CPU 친화도 설정은 특정 코어에 작업을 배치하는 데 쓰인다. 실제 효과는 부하에 따라 다르다.",
        "성능 코어",
        "",
    ),
    (
        "lru",
        "캐시가 가득 차면 무엇을 내보내나요?",
        "LRU 정책은 가장 오랫동안 참조되지 않은 항목을 먼저 교체한다.",
        "캐시 교체",
        "",
    ),
    (
        "condvar",
        "조건 변수를 왜 반복문과 쓰나요?",
        "깨어난 시점에 조건이 여전히 참인지 락을 잡은 채 다시 확인한다.",
        "동기화 대기",
        "",
    ),
    (
        "slow-call",
        "파일 읽기가 지연될 때",
        "파일 입출력을 기다리며 생긴 지연과 CPU 사용 시간을 구분해서 기록한다.",
        "입출력 측정",
        "",
    ),
    # Similar words in unrelated settings
    (
        "exchange",
        "교환 학생의 준비 비용",
        "교환 학기 비용을 등록금과 항공권으로 나누어 정리했다.",
        "생활 교환",
        "",
    ),
    (
        "dialog",
        "대화 문맥 전환 비용 줄이기",
        "채팅방에서 대화 문맥이 자주 바뀌면 요약 메모를 공유한다.",
        "소통 문맥",
        "",
    ),
    (
        "chat-thread",
        "댓글 스레드 정리",
        "긴 댓글 스레드를 주제별로 분리해 대화의 흐름을 찾는다.",
        "소통 스레드",
        "",
    ),
    (
        "review-process",
        "코드 리뷰 프로세스 개선",
        "리뷰 대기 시간을 줄이기 위해 작은 단위로 변경을 제안한다.",
        "협업 프로세스",
        "",
    ),
    ("currency", "통화를 바꾸면 발생하는 비용", "환율 외에 환전 수수료를 확인하자.", "생활 비용", ""),
    (
        "http-cache",
        "캐시 변경 후 브라우저 새로고침",
        "정적 자원의 파일명에 해시를 넣어 변경된 버전을 요청한다.",
        "웹 캐시",
        "",
    ),
    (
        "address",
        "배송 주소 변경하기",
        "물건을 주문한 뒤에는 발송 전에 주소 변경이 가능한지 확인한다.",
        "생활 주소",
        "",
    ),
    (
        "text-stack",
        "기술 스택 전환 회고",
        "익숙한 기술 스택으로 개발하면 학습 비용을 줄일 수 있었다.",
        "회고 스택",
        "",
    ),
    (
        "tab",
        "브라우저 탭 전환 시 입력 복원",
        "브라우저에서 임시 저장한 입력을 다시 불러와 폼에 복원했다.",
        "웹 탭",
        "",
    ),
    (
        "queue-role",
        "스터디 발표 순서 바꾸기",
        "발표자는 작은 종이에 이름을 써서 다음 사람과 순서를 교환했다.",
        "스터디 발표",
        "",
    ),
]


def fixtures():
    posts = deepcopy(seed_posts)
    for key, title, body, tags, comment in EXTRA:
        posts.append(
            dict(
                seed_key=key,
                title=title,
                body=body,
                tags=tags.split(),
                author="실험반",
                comments=[dict(body=comment, author="실험조")] if comment else [],
            )
        )
    for i, post in enumerate(posts):
        post["_id"] = ObjectId(sha256(("study-v1:" + post["seed_key"]).encode()).digest()[:12])
        post["created_at"] = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(minutes=i)
        for c in post["comments"]:
            c.pop("createdAt", None)
            c["created_at"] = post["created_at"] + timedelta(seconds=30)
    if len(posts) != 60 or len({p["_id"] for p in posts}) != 60:
        raise ValueError("실험 데이터 버전 확인 필요")
    return posts


def collections(client):
    return {key: client.board[name] for key, name in DB_NAMES.items()}


def snapshot():
    return sha256(
        json.dumps([fixtures(), EMBEDDING_MODEL, EMBEDDING_DIMENSIONS], default=str, sort_keys=True).encode()
    ).hexdigest()[:16]


def build(db, jobs=3):
    stamp = snapshot()
    for coll in db.values():
        if coll.find_one({"study": {"$ne": stamp}}, {"_id": 1}):
            raise ValueError("다른 버전의 실험 컬렉션이 있습니다. 새 이름을 사용하세요.")
    posts = fixtures()
    for p in posts:
        db["posts"].update_one({"_id": p["_id"]}, {"$setOnInsert": dict(p, study=stamp)}, upsert=True)

    def index(c):
        if db["rag_chunks"].find_one({"_id": c["_id"], "text": c["text"]}, {"_id": 1}):
            return 0
        v = embed_text(f"title: {c['title']} | text: {c['text']}")
        db["rag_chunks"].insert_one(dict(c, embedding=v, study=stamp))
        return 1

    with ThreadPoolExecutor(jobs) as ex:
        created = sum(ex.map(index, [c for p in posts for c in post_chunks(p)]))
    print("snapshot", stamp, "posts", len(posts), "created embeddings", created, flush=True)


if __name__ == "__main__":
    with MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=8000) as client:
        build(collections(client))
