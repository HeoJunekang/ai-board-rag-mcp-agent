# ai-board-rag-mcp-agent

게시글을 근거로 답하는 AI 게시판 도우미 (RAG · MCP · Agent 실습)

크래프톤 정글 13기 팀 **pretty-apple**의 1주 과제 레포입니다. 작은 게시판 웹앱 위에 RAG, MCP, Agent를 붙여서
게시글 데이터가 AI 검색, 도구 호출, 에이전트 판단에 어떻게 쓰이는지 직접 구현해 봅니다. 개인 프로젝트이고, 팀원마다 자기 버전을 만듭니다.

- 일정 관리: [GitHub Projects 보드](https://github.com/orgs/pretty-apple/projects/1)

## 참여 방법

1. 이 레포를 **Fork** 합니다 (오른쪽 위 Fork 버튼).
2. 내 포크에서 자유롭게 작업합니다.
3. 제출할 때는 이 레포에 **내 이름 브랜치**로 Pull Request를 보냅니다.
   - 브랜치 이름: 영문 이름 (예: `minseong`)
   - `main`에는 직접 올리지 않습니다.

## 필수 구현

| 영역 | 내용 |
|---|---|
| 게시판 | 목록 · 상세(댓글, AI 요약 버튼) · 작성 · AI 도우미 화면, seed 글 30개 이상 |
| API | `GET/POST /api/posts`, `GET /api/posts/<id>`, `POST /api/posts/<id>/comments`, `POST /api/rag/ask`, `POST /api/agent/run` |
| RAG | 글 → 문서 · chunk · embedding · top-k 검색 · 출처 표시 · 근거 부족 시 그렇다고 답하기 |
| MCP | tool 3개 이상, 입력값 검증 · 오류 응답 · 호출 로그 |
| Agent | 요청 유형 분류(4가지 이상) · 최대 반복 · 같은 tool 무한 반복 방지 · 실패 이유 반영 · 사용한 tool 목록 · 실행 로그 |
| 통합 시나리오 | 글쓰기 화면 "AI로 점검" → 중복 판단, 관련 글, 개선 제목, 추천 태그, 사용한 tool |

## 일정

| 날짜 | 목표 |
|---|---|
| Day 1 | 게시판 웹앱 기본 구현 (목록, 상세, 작성, 댓글) |
| Day 2 | LLM API 연결, 게시글을 RAG 문서로 변환 |
| Day 3 | RAG 질의응답 (출처 있는 답변) |
| Day 4 | MCP tool 3개 이상 |
| Day 5 | Agent와 통합 시나리오 |

## 팀원 결과물

| 팀원 | 브랜치 | 한 줄 소개 |
|---|---|---|
| 김민성 | `minseong` | 내 학습 글을 근거로 답하는 AI 프로필 사이트 |
