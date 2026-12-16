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
    {
        "seed_key": "process-vs-thread",
        "title": "프로세스와 스레드의 차이는 뭔가요?",
        "body": "프로세스마다 독립된 주소 공간이 있습니다. 같은 프로세스의 스레드는 코드와 힙을 공유하지만 각자 자기 스택을 사용합니다.",
        "author": "테스트 작성자",
        "tags": ["운영체제", "프로세스", "스레드"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "context-switch",
        "title": "문맥 교환이란 무엇인가요?",
        "body": "운영체제가 실행 중인 프로세스나 스레드의 레지스터 같은 실행 상태를 저장하고, 다음 작업의 상태를 불러와 실행을 이어가는 과정입니다.",
        "author": "테스트 작성자",
        "tags": ["운영체제", "스케줄링"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "mutex-vs-semaphore",
        "title": "뮤텍스와 세마포어는 언제 쓰나요?",
        "body": "뮤텍스는 한 번에 한 스레드만 임계 구역에 들어가야 할 때 사용합니다. 카운팅 세마포어는 동시에 사용할 수 있는 자원의 개수를 제한할 때 사용합니다.",
        "author": "스터디원 1",
        "tags": ["운영체제", "동기화"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "공유 리스트를 보호하는 건 뮤텍스, 동시에 실행되는 다운로드를 세 개로 제한하는 건 카운팅 세마포어로 생각하면 쉬워요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "deadlock-lock-order",
        "title": "락을 잡는 순서가 교착 상태에 어떤 영향을 주나요?",
        "body": "두 스레드가 서로 다른 락을 먼저 잡고 상대가 가진 락을 기다리면 순환 대기가 생길 수 있습니다. 모든 코드에서 같은 순서로 락을 획득하면 그 순환을 막을 수 있습니다.",
        "author": "스터디원 2",
        "tags": ["운영체제", "교착 상태", "동기화"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "virtual-memory-address",
        "title": "가상 주소는 물리 주소로 어떻게 바뀌나요?",
        "body": "페이지 테이블은 가상 페이지 번호를 물리 프레임 번호에 대응시킵니다. 페이지 내부의 오프셋은 주소 변환 후에도 유지됩니다.",
        "author": "스터디원 3",
        "tags": ["운영체제", "가상 메모리"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "최근 주소 변환 결과는 TLB에 캐시할 수 있어요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "page-fault-demand-paging",
        "title": "페이지 폴트가 일어나면 프로그램이 항상 종료되나요?",
        "body": "페이지 폴트는 접근에 필요한 페이지가 준비되지 않았거나 접근이 허용되지 않을 때 일어납니다. 유효한 접근이라면 운영체제가 페이지를 준비하고 실행을 재개할 수 있습니다.",
        "author": "스터디원 4",
        "tags": ["운영체제", "페이지 폴트", "가상 메모리"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "tcp-stream-boundary",
        "title": "TCP에서 두 번 보냈는데 왜 한 번에 읽히나요?",
        "body": "TCP는 바이트 스트림을 전달합니다. 송신 코드가 나눈 쓰기 단위와 수신 코드가 읽는 단위가 일치할 필요는 없습니다. 길이 필드나 구분자로 애플리케이션 메시지의 경계를 정할 수 있습니다.",
        "author": "스터디원 1",
        "tags": ["네트워크", "TCP"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "수신 쪽에서는 데이터가 덜 왔을 때 이어 읽고, 여러 메시지가 같이 왔을 때 나눠 처리해야 해요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "tcp-udp-choice",
        "title": "TCP와 UDP는 어떤 기준으로 선택하나요?",
        "body": "TCP는 순서가 보장되는 신뢰성 있는 바이트 스트림을 제공합니다. UDP는 데이터그램을 보내고, 전달 보장이나 재전송이 필요한 경우 애플리케이션이 그 동작을 설계합니다.",
        "author": "스터디원 2",
        "tags": ["네트워크", "TCP", "UDP"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "dns-cache-ttl",
        "title": "DNS 캐시는 언제 만료되나요?",
        "body": "DNS 응답의 TTL은 레코드를 캐시에 보관할 수 있는 시간을 나타냅니다. DNS 레코드를 바꿔도 이미 캐시된 이전 값은 해당 캐시의 TTL이 끝날 때까지 응답에 쓰일 수 있습니다.",
        "author": "스터디원 3",
        "tags": ["네트워크", "DNS"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "변경 전에 TTL을 줄여도 이미 저장된 캐시에는 이전 TTL이 적용된다는 점을 기억하세요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "http-post-redirect-get",
        "title": "글 저장 뒤 왜 303으로 상세 화면에 이동하나요?",
        "body": "글 저장 요청은 POST입니다. 서버가 303과 상세 주소를 반환하면 브라우저가 그 주소에 GET을 보냅니다. 이후 상세 화면을 새로고침하면 글을 저장한 POST를 반복하지 않고 상세 GET을 다시 보냅니다.",
        "author": "스터디원 4",
        "tags": ["네트워크", "HTTP", "Flask"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "http-created-response",
        "title": "글 작성 API는 언제 201을 반환하나요?",
        "body": "클라이언트 요청으로 새 리소스를 만들었을 때 HTTP 201을 반환할 수 있습니다. Location 헤더에는 생성된 리소스의 주소를 담을 수 있습니다.",
        "author": "스터디원 1",
        "tags": ["네트워크", "HTTP", "API"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "load-balancer-health-check",
        "title": "로드 밸런서의 상태 확인은 왜 필요한가요?",
        "body": "로드 밸런서는 등록된 서버에 주기적으로 요청을 보내 응답 가능 여부를 확인할 수 있습니다. 상태 확인에 실패한 서버를 트래픽 분산 대상에서 제외하면 요청을 처리 가능한 서버로 보낼 수 있습니다.",
        "author": "스터디원 2",
        "tags": ["네트워크", "클라우드", "로드 밸런서"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "헬스 체크 경로가 실제로 서비스 준비 상태를 반영하는지도 확인해 보세요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "mongodb-objectid-route",
        "title": "게시글 URL에 있는 ID를 왜 ObjectId로 바꾸나요?",
        "body": "Flask가 URL에서 읽은 게시글 ID는 문자열입니다. MongoDB에서 _id를 ObjectId로 저장했다면 PyMongo 조회 조건에도 ObjectId를 사용해야 같은 값과 타입으로 비교됩니다.",
        "author": "스터디원 3",
        "tags": ["데이터베이스", "MongoDB", "Flask"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "mongodb-embedded-comments",
        "title": "댓글을 게시글 문서 안에 저장하면 뭐가 편한가요?",
        "body": "댓글을 게시글 문서의 배열로 저장하면 상세 화면에서 한 문서를 읽어 본문과 댓글을 함께 가져올 수 있습니다. 댓글 수가 계속 늘어나는 게시판이라면 별도 컬렉션도 고려할 수 있습니다.",
        "author": "스터디원 4",
        "tags": ["데이터베이스", "MongoDB", "데이터 모델링"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "댓글이 게시글과 함께 읽히는 작은 실습 앱에는 배열이 이해하기 쉬워요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "mongodb-push-one-comment",
        "title": "MongoDB 배열에 댓글 한 건을 추가하는 방법은 뭔가요?",
        "body": "게시글 ID로 update_one의 대상을 고르고, $push를 사용해 작성자와 본문이 들어 있는 객체를 comments 배열에 한 건 추가합니다. 문서에 comments 필드가 없으면 MongoDB가 배열을 생성합니다.",
        "author": "스터디원 1",
        "tags": ["데이터베이스", "MongoDB", "댓글"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "mongodb-upsert-seed",
        "title": "seed 스크립트를 다시 실행해도 중복되지 않게 하려면요?",
        "body": "일정한 seed_key로 글을 조회합니다. upsert=True와 $setOnInsert를 함께 사용하면 같은 키의 글을 찾지 못했을 때만 새 문서의 필드를 채울 수 있습니다.",
        "author": "스터디원 2",
        "tags": ["데이터베이스", "MongoDB", "seed"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "동시에 여러 프로세스가 seed를 실행할 수 있다면 같은 키의 중복을 막을 고유 인덱스도 고려해야 해요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "mongodb-matched-modified",
        "title": "matched_count와 modified_count는 어떻게 다른가요?",
        "body": "matched_count는 수정 조건에 맞는 문서 수입니다. modified_count는 실제로 바뀐 문서 수입니다. 문서를 찾았어도 같은 값으로 덮어썼다면 수정된 문서 수는 0일 수 있습니다.",
        "author": "스터디원 3",
        "tags": ["데이터베이스", "MongoDB", "PyMongo"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "database-index-read-write",
        "title": "인덱스를 만들면 쓰기에도 영향이 있나요?",
        "body": "인덱스는 조건에 맞는 데이터를 효율적으로 찾는 데 쓰입니다. 데이터를 쓰거나 지울 때 관련 인덱스도 관리해야 하므로 조회 패턴에 맞는 인덱스를 고르는 것이 중요합니다.",
        "author": "스터디원 4",
        "tags": ["데이터베이스", "인덱스"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "flask-url-for-endpoint",
        "title": "url_for는 게시글 상세 주소를 어떻게 만들어요?",
        "body": "Flask에 등록된 엔드포인트 이름을 기준으로 라우트 규칙을 찾고, URL 변수에 전달받은 값을 채웁니다. 목록의 링크에는 이렇게 만들어진 주소가 들어갑니다.",
        "author": "스터디원 1",
        "tags": ["웹 개발", "Flask", "라우팅"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "jinja-empty-comments",
        "title": "Jinja의 for else는 댓글이 없을 때 어떻게 동작하나요?",
        "body": "for 문이 항목을 한 번도 반복하지 않으면 else 블록을 실행합니다. 댓글 배열이 없는 문서도 빈 배열로 처리하면 같은 안내 문구를 보여줄 수 있습니다.",
        "author": "스터디원 2",
        "tags": ["웹 개발", "Jinja", "댓글"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "flask-form-name",
        "title": "HTML 폼의 name은 Flask에서 어떻게 사용되나요?",
        "body": "폼을 제출하면 브라우저가 입력칸의 name을 키로 사용해 값을 전송합니다. Flask에서는 request.form에서 같은 이름으로 제목이나 본문을 읽을 수 있습니다.",
        "author": "스터디원 3",
        "tags": ["웹 개발", "Flask", "HTML"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "작성자 입력칸에 보이는 라벨과 폼이 보내는 name은 별도로 지정할 수 있어요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "rag-context-sources",
        "title": "게시판 RAG 답변에 왜 출처를 붙이나요?",
        "body": "검색된 게시글을 참조해 답변을 만들고, 답변에 게시글 제목과 링크를 포함하면 사용자가 원문에서 근거를 확인할 수 있습니다. 질문에 맞는 자료가 부족하면 그 상태를 알려야 합니다.",
        "author": "스터디원 4",
        "tags": ["AI", "RAG", "출처"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
    {
        "seed_key": "rag-chunk-metadata",
        "title": "RAG에서 글을 나눈 뒤 원래 게시글을 어떻게 찾아요?",
        "body": "검색에 쓸 문서 조각에 게시글 ID와 제목을 함께 저장합니다. 답변에 사용한 조각의 메타데이터를 읽으면 원래 게시글의 상세 주소와 제목을 만들 수 있습니다.",
        "author": "스터디원 1",
        "tags": ["AI", "RAG", "임베딩"],
        "created_at": datetime.now(timezone.utc),
        "comments": [
            {
                "author": "스터디원 답변",
                "body": "댓글에 해결책이 있다면 댓글 조각에도 댓글이 달린 원글 ID를 남겨 두세요.",
                "created_at": datetime.now(timezone.utc),
            },
        ],
    },
    {
        "seed_key": "mcp-board-tools",
        "title": "게시판 기능을 MCP 도구로 제공한다는 건 무슨 뜻인가요?",
        "body": "게시글 검색이나 상세 조회처럼 앱이 제공하는 기능을, 이름과 입력 형식이 정해진 도구로 노출하는 것입니다. 요청에 맞춰 도구를 호출하면 게시판 데이터와 실행 결과를 받을 수 있습니다.",
        "author": "스터디원 2",
        "tags": ["AI", "MCP", "도구 호출"],
        "created_at": datetime.now(timezone.utc),
        "comments": [],
    },
]


if __name__ == "__main__":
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
