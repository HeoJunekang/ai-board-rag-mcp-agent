"""Extra controls for the adaptive experiment. No reference answer is available here."""

import re

from planner import ask_json, numbered


def citation_ids(text):
    groups = re.findall(r"\[(\d{1,6}(?:\s*,\s*\d{1,6})*)\]", text)
    return {int(n) for group in groups for n in group.split(",")}


def bad_refs(text, docs):
    return citation_ids(text) - set(range(1, len(docs) + 1))


def missing_titles(docs, matched):
    verified = {d["id"] for d in docs if d.get("full")}
    return [i for i in matched if i not in verified]


def repair_action(question, proposal, docs, matched, searched, requirements, history):
    """Override only a demonstrably missing search/detail or an inconsistent stop."""
    whole = bool(re.search(r"모든|모두|전부|전체|각각", question))
    tag = re.search(r"([\w+#.-]+)\s+태그", question)
    if whole and tag and not searched:
        args = {"tag": tag[1]}
        if proposal.get("action") != "search_posts" or proposal.get("arguments") != args:
            return "search_posts", args, "명시된 태그의 전체 목록 확인"
    missing = missing_titles(docs, matched)
    if (
        whole
        and missing
        and (
            proposal.get("action") != "get_post"
            or proposal.get("arguments", {}).get("post_id") not in missing
        )
    ):
        return "get_post", {"post_id": missing[0]}, "미확인 본문 보완"
    if proposal.get("action") != "finish":
        return None
    covered = proposal.get("covered", [])
    invalid = any(
        not isinstance(row, dict)
        or not isinstance(row.get("evidence"), list)
        or any(type(n) is not int or not 1 <= n <= len(docs) for n in row["evidence"])
        for row in covered
    )
    gaps = [x for x in proposal.get("missing", []) if isinstance(x, str) and x.strip()]
    if invalid or gaps or len(covered) < len(requirements):
        if not any(t.get("origin") == "guard" and t["name"] == "rag_search" for t in history):
            query = next(iter(gaps), None) or " ".join(requirements)
            return "rag_search", {"query": query}, "종료 전 남은 정보 보완"
    return None


def audit(question, docs, text, requirements):
    """Check evidence against the retrieved context, not the evaluation rubric."""
    issues = []
    if bad_refs(text, docs):
        issues.append("출처 번호가 자료에 존재하지 않음")
    result = ask_json(
        """주장과 제시된 자료만 대조하는 검토자다. 누락된 요청, 자료에 없는 단정, 출처가 다른 주장,
댓글 생략이나 숫자·단위 왜곡을 검사한다. 인용한 자료의 숫자와 주체가 서로 바뀌어도 오류다.
질문 제안이나 근거 부족 고지에 출처를 요구하지 말고 타당한 바꿔쓰기는 허용하라.
근거 없는 요구사항은 답을 만들지 말고 부족하다고 안내하게 하라. 문제없으면 issues는 빈 배열이다.
{"issues":["수정할 구체적인 오류와 해당 자료 번호"]}""",
        dict(
            question=question,
            requirements=requirements,
            sources=numbered(docs),
            answer=text,
            numeric_hints_to_check=number_warnings(docs, text),
        ),
    )
    errors = result.get("issues")
    if not isinstance(errors, list) or not all(isinstance(t, str) for t in errors):
        raise ValueError("검증 응답 형식 오류")
    return issues + errors[:8]


def number_warnings(docs, text):
    """Flag absent measurement tokens in cited evidence for contextual review only."""
    units = r"(?<![\d.])(\d+(?:\.\d+)?)\s*(틱|회|개|건|명|초|ms|MB|GB)"
    result = []
    for line in re.split(r"\n|(?<=[.!?])\s+(?!\[)", text):
        refs = citation_ids(line)
        if not refs:
            continue
        source = " ".join(str(d) for i, d in enumerate(docs, 1) if i in refs)
        tokens = set(re.findall(units, source))
        for num, unit in re.findall(units, line):
            if (num, unit) not in tokens:
                result.append(num + unit)
    return sorted(set(result))
