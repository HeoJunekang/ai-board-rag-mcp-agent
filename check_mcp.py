"""실행 전 seed.py의 예제 글과 MONGODB_URI가 필요하다. DB 읽기만 수행한다."""
import logging

from mcp_client import run_request


def check_mcp():
    catalog = run_request()
    assert "tools" in catalog, catalog.get("error")
    names = {tool["name"] for tool in catalog["tools"]}
    assert {"get_post", "search_posts", "summarize_thread", "suggest_tags", "detect_duplicate"} <= names
    print("도구 목록 확인", sorted(names))

    search = run_request(tool_name="search_posts", arguments={"keyword": "스택", "tag": "자료구조"})
    assert "result" in search, search.get("error")
    posts = search["result"]["posts"]
    assert posts, "스택 예제 글이 없습니다. seed.py를 먼저 실행하세요."
    print("검색 성공", [post["title"] for post in posts])

    post_id = posts[0]["id"]
    detail = run_request(tool_name="get_post", arguments={"post_id": post_id})
    assert "result" in detail, detail.get("error")
    assert detail["result"]["id"] == post_id
    assert isinstance(detail["result"]["comments"], list)
    print("상세 조회 성공", post_id, detail["result"]["title"])

    invalid = run_request(tool_name="get_post", arguments={"post_id": "bad-id"})
    assert "24자리" in invalid.get("error", ""), "잘못된 ID 검증 실패"
    print("입력 오류 확인", invalid["error"])


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s pid=%(process)d %(message)s")
    check_mcp()
