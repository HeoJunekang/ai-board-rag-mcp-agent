import os
from pymongo import MongoClient
from datetime import datetime, timezone


seed_posts = [
    {
        "seed_key": "stack-vs-queue",
        "title" : "스택과 큐의 차이는 뭔가요?",
        "body" : "스택은 나중에 넣은 값을 먼저 꺼내교, 큐는 먼저 넣은 값을 먼저 꺼냅니다.",
        "author" : "테스트 작성자",
        "tags": ["자료구조", "스택", "큐"],
        "created_at" : datetime.now(timezone.utc),
        "comments" : [
            {
                "author" : "스터디원",
                "body" : "스택은 LIFO, 큐는 FIFO로 외우면 쉬워요.",
                "createdAt" : datetime.now(timezone.utc)
            }
        ],
    },
    {
        "seed_key": "bfs-vs-dfs",
        "title": "BFS와 DFS는 어떻게 다른가요?",
        "body": "BFS는 가까운 정점부터 방문하고, DFS는 한 경로를 깊게 따라갑니다.",
        "author": "테스트 작성자",
        "tags": ["알고리즘", "그래프"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "binary-search-sorted",
        "title": "이진 탐색은 왜 정렬된 배열에서 사용하나요?",
        "body": "중간 값과 찾는 값을 비교해 어느 쪽 절반을 탐색할지 결정합니다. 배열이 정렬되어 있어야 버린 절반에 목표 값이 없다고 판단할 수 있습니다.",
        "author": "테스트 작성자",
        "tags": ["알고리즘", "이진 탐색"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "hash-collision",
        "title": "해시 충돌이란 무엇인가요?",
        "body": "서로 다른 키가 해시 테이블의 같은 버킷에 배정되는 상황입니다. 체이닝은 버킷에 여러 항목을 보관하고, 조회할 때 키를 비교해 원하는 항목을 찾습니다.",
        "author": "테스트 작성자",
        "tags": ["자료구조", "해시 테이블"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "priority-queue",
        "title": "우선순위 큐는 일반 큐와 어떻게 다른가요?",
        "body": "일반 큐는 들어온 순서대로 데이터를 꺼냅니다. 우선순위 큐는 각 항목에 정해진 우선순위로 꺼낼 순서를 결정합니다.",
        "author": "테스트 작성자",
        "tags": ["자료구조", "우선순위 큐", "힙"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원",
                "body": "다익스트라에서는 현재까지 알려진 거리가 가장 짧은 정점을 먼저 꺼낼 때 사용할 수 있어요.",
                "created_at": datetime.now(timezone.utc),
            }
        ],
    },
    {
        "seed_key": "recursion-base-case",
        "title": "재귀 함수에 종료 조건이 필요한 이유는 뭔가요?",
        "body": "종료 조건에 도달하면 재귀 호출 없이 결과를 반환합니다. 각 호출이 입력을 종료 조건에 가까워지도록 바꿔야 호출이 끝날 수 있습니다.",
        "author": "테스트 작성자",
        "tags": ["알고리즘", "재귀"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
]

with MongoClient(os.environ["MONGODB_URI"], serverSelectionTimeoutMS=5000) as client:
    posts = client["board"]["posts"]
    print(client.admin.command("ping"))

    for seed_post in seed_posts:
        result = posts.update_one(
            {"seed_key": seed_post["seed_key"]},
            {"$setOnInsert": seed_post},
            upsert=True,
        )
        print("새로 저장한 글 ID", result.upserted_id)



