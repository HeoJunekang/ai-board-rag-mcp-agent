# Day 4 · 게시판 MCP를 한 요청씩 따라가기

브라우저에서 “작성자가 테스트 작성자이고 태그가 자료구조인 게시글 제목을 모두 찾아줘”를 입력해 보자. 이 예제에서 Gemini는 도구 이름과 인자 두 개를 정한다. Python 클라이언트가 그 요청을 별도 프로세스로 보내고, 서버가 Atlas를 조회한다.

## 1. PyCharm 실행 준비

이 프로젝트에서 사용한 인터프리터는 `.venv-mcp/bin/python`이다. Python 3.14 환경에 Flask, PyMongo, 공식 MCP SDK 1.30.0을 설치했다. PyCharm에서 Python Interpreter → Add Local Interpreter → 기존 환경을 선택해 이 경로를 등록하고, Run → Edit Configurations에서 실행할 파일의 인터프리터를 이 환경으로 지정한다. 프로젝트 루트가 작업 폴더다.

| 실행 파일 | 필요한 환경 변수 | 실행 결과 |
| --- | --- | --- |
| `check_mcp.py` | `MONGODB_URI` | 도구 발견, 실제 시드 검색, 상세 조회, 잘못된 ID 검증 |
| `main.py` | `MONGODB_URI`, `GEMINI_API_KEY` | Flask 게시판, AI 도우미, 상세 요약 |
| `mcp_client.py` | 자연어 실습에는 두 변수 모두 | 실행 인자가 없으면 콘솔에서 질문을 입력받는다. |

`main` 실행 설정에 들어 있는 환경 변수는 그 설정에서 실행할 때 적용된다. 다른 실행 설정은 따로 값을 넣어 준다. 클라이언트가 서버를 자동으로 시작하므로 서버를 먼저 실행할 필요가 없다.

새 컴퓨터에서는 Python 3.10 이상으로 가상환경을 만들고 다음 명령으로 설치한다. `requirements.txt`의 버전 조건 덕분에 이전 Python 3.9 환경에서는 기존 게시판과 RAG 의존성만 설치된다. `.gitignore`는 새 환경과 호출 로그를 Git에서 제외한다.

```bash
python3 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install -r requirements.txt
```

## 2. 브라우저에서 시작하는 두 경로

**자연어 요청** · [assistant.html](templates/assistant.html)의 선택 상자에서 ‘Gemini가 도구 선택 (MCP)’를 고른다. 폼 제출 시 기본 이동을 막고 선택한 주소에 질문을 JSON으로 보낸다. [main.py](main.py)의 `ask_mcp()`가 빈 문자열과 잘못된 타입을 거르고 `run_request(question=...)`를 실행한다. 기존 RAG 모드를 선택하면 `/api/rag/ask`로 보낸다.

```text
POST /api/mcp/ask
{"question":"작성자가 테스트 작성자이고 태그가 자료구조인 게시글 제목을 모두 찾아줘"}
```

**상세 화면의 AI 요약** · [post_detail.html](templates/post_detail.html)은 현재 글의 ID로 만든 `/api/posts/<post_id>/summary`에 POST를 보낸다. `summarize_post()`가 ID를 검사하고 `run_request(tool_name="summarize_thread", arguments={"post_id": post_id})`를 호출한다. 사용할 도구가 정해져 있으므로 선택 단계가 생략된다. 요약에 필요한 Gemini 호출은 서버 안에서 일어난다.

두 화면 모두 요청 중에는 중복 제출을 막고, 응답을 `textContent`로 표시한 뒤 `finally`에서 버튼을 다시 활성화한다.

## 3. 클라이언트가 서버를 여는 과정

[mcp_client.py](mcp_client.py)의 `run_request()`부터 읽는다.

1. `run_request(**request)`는 Flask나 콘솔에서 넘어온 키워드 인자를 모은다. `asyncio.run()`으로 비동기 함수 `run_mcp()`를 실행한다. 연결 오류가 묶여 오면 첫 원인의 종류와 HTTP 상태를 로그에 기록한다.
2. `StdioServerParameters`에 현재 Python 실행 파일인 `sys.executable`과 옆 파일 `mcp_server.py`의 경로를 넣는다. 서버에 필요한 DB 주소와 Gemini 키는 환경 변수로 전달한다.
3. `async with stdio_client(...)`가 자식 프로세스를 시작하고 양방향 통신 통로를 연다. 클라이언트가 쓰면 서버는 표준 입력에서 읽는다. 서버가 표준 출력으로 응답하면 클라이언트가 읽는다.
4. `ClientSession`이 통신을 관리한다. `await session.initialize()`로 연결을 초기화하고 `await session.list_tools()`로 서버가 등록한 이름·설명·입력 스키마를 받는다. SDK가 MCP 메시지의 요청 ID와 응답을 연결한다.
5. 도구 이름을 지정했다면 `call_tool()`, 질문을 지정했다면 `ask_gemini()`로 간다. 둘 다 없으면 목록만 반환한다. 함수가 끝나면 두 `async with` 블록이 세션과 서버 프로세스를 정리한다.

각 요청에서 새 서버를 시작한다. 호출 흐름을 추적하기 쉽지만 요청마다 시작 비용이 든다.

## 4. Gemini가 도구를 고르고 결과를 읽는 과정

`function_description()`이 서버에서 받은 `inputSchema`를 Gemini의 `parameters`로 옮긴다. 도구마다 이름과 설명도 함께 보낸다. `ask_gemini()`는 한국 날짜를 포함한 지시문과 사용자 질문, 이 함수 목록을 [llm.py](llm.py)의 `interaction()`으로 전송한다. `asyncio.to_thread()`는 동기 HTTP 요청을 별도 스레드에서 실행한다.

모델이 선택한 요청의 핵심 필드를 예시로 나타내면 아래와 같다.

```json
{
  "type": "function_call",
  "name": "search_posts",
  "arguments": {"author": "테스트 작성자", "tag": "자료구조"}
}
```

- 호출 요청이 없다면 추가 질문 등 모델이 작성한 텍스트를 반환한다. 이 경우 `tool`은 `null`이다.
- 한 번에 두 호출 이상이 오면 사용자에게 한 가지 작업을 요청해 달라고 안내한다. 이름과 인자의 자료형도 확인한다.
- 클라이언트의 `call_tool()`이 `session.call_tool(name, arguments)`를 실행한다. 실제 MCP `tools/call`이 발생하는 부분이다. 최대 150초간 결과를 기다린다.
- `isError`이면 서버가 보낸 실패 이유를 전달한다. 성공하면 `structuredContent`에서 결과 객체를 읽는다. 구조화된 결과가 누락된 경우에도 오류를 반환한다.
- `previous_interaction_id`는 앞선 Gemini 응답을, `call_id`는 그 응답 속 특정 함수 호출을 가리킨다. 두 값을 이용해 결과를 `function_result`로 돌려준다. 마지막 요청의 `tool_choice`는 `none`이므로 답변만 작성한다.

`interaction()`은 Gemini Interactions API의 공통 요청부다. HTTP 503이면 1초 뒤 해당 요청만 한 번 재시도한다. `response_text()`는 응답의 `model_output` 안에서 텍스트를 모은다. 기존 `ask_llm()`도 이 두 함수를 재사용한다. [rag_search.py](rag_search.py)와 MCP 도구들은 `BOARD_MODEL`로 지정한 Gemini 3.5 Flash-Lite를 공유한다.

## 5. 서버에서 실제로 실행되는 코드

[mcp_server.py](mcp_server.py)를 시작하면 `@server.tool()`이 함수 이름, 설명 문자열, 타입 힌트를 등록한다. `server.run(transport="stdio")`가 요청을 기다린다. 반환 타입 `dict[str, Any]`는 SDK가 구조화된 결과를 생성하도록 지정한다.

`BoardServer.call_tool()`은 도구 실행 전 등록 여부와 예상하지 않은 입력 필드를 검사한다. `super().call_tool()`이 SDK의 입력 검증과 함수 실행을 담당한다. 도구가 실패하면 검증·DB·Gemini 오류를 구분한다. `finally`는 성공 여부와 관계없이 도구 이름과 소요 시간을 기록한다.

`database()`는 처음 조회할 때 Atlas의 `board`를 열고 `lru_cache`로 해당 서버 프로세스 안에서 재사용한다. `read_post()`는 ID 형식 오류와 유효한 ID로 검색했으나 글이 없는 경우를 구분한다.

| 도구 | 입력과 처리 순서 |
| --- | --- |
| `get_post` | `post_id` → `read_post` → 글과 댓글을 JSON으로 변환 |
| `search_posts` | 키워드·태그·작성자·시작일·종료일 중 하나 이상 → 검색 조건 생성 → 최신순 조회. 21건까지 읽어 최대 20건과 추가 결과 여부 `has_more`를 반환 |
| `suggest_tags` | 제목과 본문 → Gemini에 태그 요청 → 쉼표로 나누고 공백과 #을 제거 → 40자 이하 태그를 중복 없이 최대 5개 반환 |
| `summarize_thread` | 원본 ID → 제목·본문·댓글 내용을 읽음 → Gemini가 본문 요지와 댓글 흐름을 요약 |
| `detect_duplicate` | 초안 본문과 선택적 제목 → `embed_question` → `score_chunks` → 점수순 정렬 → 글마다 가장 높은 청크를 하나씩 최대 3건 선택 → Gemini가 질문 의도를 비교. 후보 제목·ID·점수와 판단을 반환 |

**왜 중복 검사에만 인덱스 갱신이 필요한가?** 검색과 상세 조회는 `posts`를 직접 읽는다. 중복 검사는 Day 3처럼 `rag_chunks`를 읽으므로 새 글과 댓글은 `rag_prepare.py`를 다시 실행한 뒤 반영된다. 유사도는 후보 선정에 사용하며 중복 여부에 대한 최종 문장은 Gemini가 작성한다.

### 도구 실행에 성공했는데 최종 답변이 비어 있다면

`mcp.log`의 `tools/call ... status=ok`는 도구 실행까지 성공했다는 뜻이다. 이후 Gemini가 답변 텍스트를 주지 않거나 통신에 실패하면 클라이언트가 기존 도구 결과를 직접 정리해 `answer`에 담고, `warning`에 이유를 표시한다. 검색한 글은 링크로 열 수 있다. 도구를 다시 실행하지 않는다.

도구 선택부터 실패했다면 아직 실행 결과가 없으므로 오류를 반환한다. PyCharm 실행 콘솔에서 `Gemini 도구 선택 실패`와 `Gemini 최종 답변 생성 실패`를 구분할 수 있다. 응답 상태와 단계 유형을 기록하므로 `steps=['thought']`처럼 답변이 없던 경우를 확인할 수 있다.

## 6. Flask와 MCP가 함께 쓰는 조회 코드

[post_service.py](post_service.py)의 함수들은 입력으로 받은 MongoDB 컬렉션이나 문서만 다룬다. Flask 라우트와 MCP 프로세스가 각자 자기 DB 연결을 사용한다.

- `find_post()`는 문자열 ID를 검사한 뒤 MongoDB `ObjectId`로 바꿔 조회한다.
- `utc_timestamp()`는 시간대를 가진 UTC 문자열을 만든다. `post_summary()`는 목록에 필요한 필드를 선택하고 ID를 문자열로 바꾼다.
- `post_detail_data()`는 본문과 댓글을 추가한다. 예전 댓글의 `createdAt`과 현재의 `created_at`을 모두 읽는다.
- `search_filter()`는 여러 조건을 동시에 적용한다. 키워드는 정규식 특수 문자를 이스케이프한 뒤 제목·본문·댓글 본문 중 하나에 포함되는지 확인한다. 작성자는 글 작성자와 정확히 일치해야 하며 태그는 해당 배열 요소와 비교한다.
- `seoul_midnight()`는 날짜 문자열을 서울 시각 자정으로 바꾼다. 시작일 이상, 종료일 다음 날 자정 미만으로 검색해서 종료일의 늦은 밤까지 포함한다.

## 7. 콘솔에서 통신 확인하기

PyCharm의 `mcp_client.py` 실행 설정에서 아래 한 줄씩 Script parameters에 넣을 수 있다. 인자를 비워 두면 콘솔에서 자연어 요청을 받는다. 글 ID는 검색 결과의 `id`를 사용한다.

```text
--list
--call search_posts '{"keyword":"스택","tag":"자료구조"}'
--call get_post '{"post_id":"bad-id"}'
--call suggest_tags '{"title":"스택과 큐","body":"LIFO와 FIFO를 공부했어요."}'
--call detect_duplicate '{"body":"스택과 큐는 어떻게 달라?"}'
--ask "자료구조 태그가 붙은 글을 찾아줘"
```

`argparse`가 실행 방식을 한 가지로 제한한다. 직접 호출의 두 번째 인자는 JSON 객체여야 한다. 콘솔에는 JSON 결과가 출력되고 실패 시 종료 코드 1을 반환한다. 서버의 표준 출력은 MCP 전용으로 두고 로그는 표준 오류와 `mcp.log`에 쓴다. 파일을 열 수 없으면 콘솔에만 기록한다.

[check_mcp.py](check_mcp.py)는 다섯 도구의 등록 상태를 검사하고, 실제 스택 예제를 찾아 같은 ID로 상세 조회한 뒤 잘못된 ID 오류도 확인한다. 도구 선택용 Gemini 호출 없이 실행할 수 있다.

**직접 확인한 흐름** · 한 실행에서 클라이언트 PID 27988이 서버 PID 27991에 검색을 요청했다. 다음 상세 요청에는 서버 PID 27992가 생성됐다. 웹에서는 작성자와 태그 조건으로 글 3건을 찾았고, 상세 화면에서는 스택과 큐의 차이와 댓글의 LIFO/FIFO 조언이 함께 표시됐다. PID와 AI의 표현은 실행할 때마다 달라질 수 있다.
