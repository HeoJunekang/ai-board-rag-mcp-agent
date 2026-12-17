"""One constrained JSON proposal at each iteration, before any corrections."""

from planner import ask_json, numbered

SEARCH = {
    "name": "rag_search",
    "description": "질문과 의미가 가까운 게시판 청크. 새로운 검색어로 추가 검색.",
    "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
}


def decide(question, requirements, docs, history, tools, notes=()):
    criteria = """지금 확보한 게시판 근거만 보고 각 요구사항의 충족 여부를 확인하라.
근거가 없는 요구사항을 missing에 넣어라. 자료에 없는 사실은 추측하지 마라.
후속 질문 작성은 생성 작업이다. 관련 개념이 있으면 추가 자료 없이 제안 가능하다.
전체 요약은 정확한 조건 목록과 각 원문이 필요하다. 제목만으로 상세 내용을 단정하지 마라.
각 충족 항목에 실제 자료 번호를 붙여라. 충분하면 finish, 부족하면 누락을 메울 수 있는 새 호출 하나를 제안하라.
자료 목록은 search_posts, 확인한 ID의 본문은 get_post, 다른 표현으로 찾아볼 때는 rag_search를 쓴다.
동일한 호출을 반복하지 마라. 더 찾을 방법이 없으면 sufficient=false, action=finish로 종료한다.
{"sufficient":false,"covered":[{"requirement":"항목","evidence":[1]}],"missing":["부족한 정보"],
 "action":"도구 이름 또는 finish","arguments":{},"reason":"자료와 관련된 이유 한 문장"}"""
    obj = ask_json(
        criteria,
        dict(
            question=question,
            requirements=requirements,
            sources=numbered(docs),
            observations=notes,
            history=history,
            tools=tools,
        ),
    )
    if type(obj.get("sufficient")) is not bool or not isinstance(obj.get("missing"), list):
        raise ValueError("충분성 판단 형식 오류")
    if not isinstance(obj.get("covered", []), list):
        raise ValueError("충족 근거 형식 오류")
    return obj
