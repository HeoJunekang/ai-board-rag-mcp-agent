"""Agent loop for the board and for the five cumulative experimental stages."""

import asyncio
import re
from dataclasses import dataclass, field
from time import perf_counter

from agent import valid_detail
from guardrails import audit, citation_ids, missing_titles, repair_action
from mcp_client import call_tool, function_description, run_request
from metrics import elapsed, measure
from planner import answer, cost, dump, failure, plan
from rag_search import embed_question, score_chunks, top_chunks_for
from sufficiency import SEARCH, decide

STAGES = ("llm", "rag", "single", "agent", "guard")
BUDGET = 8


@dataclass
class Session:
    question: str
    collection: object
    k: int
    stage: str
    docs: list = field(default_factory=list)
    trace: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    decisions: list = field(default_factory=list)
    guards: list = field(default_factory=list)
    matched: list = field(default_factory=list)
    searched: bool = False
    limited: bool = False
    requirements: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def by_id(self):
        return {d["id"]: d for d in self.docs}

    def put(self, row):
        old = self.by_id().get(row["id"])
        if not old:
            self.docs.append(row)
        elif row.get("full") or not old.get("full"):
            old.update(row)

    def step(self, name, start, origin, status="ok"):
        self.trace.append(
            dict(
                name=name,
                origin=origin,
                status=status,
                ms=elapsed(start),
                found=len(self.docs),
                full=sum(bool(d.get("full")) for d in self.docs),
            )
        )

    def search(self, query, origin):
        start = perf_counter()
        scored = score_chunks(self.collection, embed_question(query))
        hits = top_chunks_for(scored, self.k)
        counts = {}
        for c in scored:
            counts[c["post_id"]] = counts.get(c["post_id"], 0) + 1
        for hit in hits:
            i = hit["post_id"]
            old = self.by_id().get(i, {})
            if old.get("full"):
                continue
            parts = old.get("chunks", {})
            parts[hit["chunk_index"]] = hit["text"]
            full = set(parts) == set(range(counts[i]))
            self.put(dict(id=i, title=hit["title"], chunks=parts, full=full))
        self.step("rag_search", start, origin)
        self.trace[-1].update(
            query=query,
            hits=[dict(id=h["post_id"], chunk=h["chunk_index"], score=round(h["score"], 6)) for h in hits],
        )

    def sources(self):
        return [
            {
                **{k: v for k, v in d.items() if k != "chunks"},
                **({"text": "\n".join(d["chunks"][n] for n in sorted(d["chunks"]))} if "chunks" in d else {}),
            }
            for d in self.docs
        ]

    def absorb(self, name, data):
        if name == "search_posts":
            self.matched = list(dict.fromkeys(x["id"] for x in data["posts"]))
            self.searched = True
            self.limited = bool(data["has_more"])
            for row in data["posts"]:
                self.put(row)
            self.notes.append(dict(list_ids=self.matched, truncated=self.limited))
        elif name == "get_post":
            current = self.by_id().get(data["id"])
            if current:
                current.pop("chunks", None)
            self.put(dict(data, full=True))
        elif name == "summarize_thread":
            self.put(dict(id=data["post_id"], title=data["title"], summary=data["summary"]))
        elif name == "detect_duplicate":
            for c in data["candidates"]:
                self.put(dict(id=c["post_id"], title=c["title"]))
            self.notes.append(data)
        else:
            self.notes.append(data)

    async def loop(self, session, tools, route_first=False):
        catalog = [function_description(t) for t in tools]
        if self.stage != "single":
            catalog.append(SEARCH)
        allowed = {t["name"]: t["parameters"] for t in catalog}
        proposal = await asyncio.to_thread(plan, self.question, catalog)
        self.requirements = proposal["requirements"]
        self.decisions.append(dict(kind="plan", **proposal))
        seen = {("rag_search", dump({"query": self.question}))} if self.trace else set()
        retry = None
        budget = 1 if self.stage == "single" else BUDGET
        for n in range(budget):
            origin = "model"
            retrying = bool(retry)
            if retry:
                name, args = retry
                retry = None
                origin = "guard"
            else:
                if n or not route_first:
                    proposal = await asyncio.to_thread(
                        decide,
                        self.question,
                        self.requirements,
                        self.sources(),
                        self.trace,
                        catalog,
                        self.notes,
                    )
                    self.decisions.append(dict(kind="check", **proposal))
                name, args = proposal.get("action"), proposal.get("arguments") or {}
                if not isinstance(args, dict) or not isinstance(name, str):
                    raise ValueError("도구 제안 형식 오류")
                if self.stage == "guard":
                    fix = repair_action(
                        self.question,
                        proposal,
                        self.docs,
                        self.matched,
                        self.searched,
                        self.requirements,
                        self.trace,
                    )
                    if fix:
                        name, args, reason = fix
                        self.guards.append(reason)
                        origin = "guard"
                if name == "finish":
                    break
                if name not in allowed or any(k not in allowed[name].get("properties", {}) for k in args):
                    self.warnings.append("지원하지 않는 도구 또는 인자")
                    break
                if any(not isinstance(v, str) for v in args.values()):
                    self.warnings.append("도구 인자가 문자열이 아닙니다.")
                    break
                args = {k: v.strip() for k, v in sorted(args.items()) if v.strip()}
                if not all(k in args for k in allowed[name].get("required", [])):
                    self.warnings.append("필수 도구 인자가 빠졌습니다.")
                    break
                if name in ("get_post", "summarize_thread"):
                    i = args.get("post_id")
                    if not i or (i not in self.by_id() and i not in self.question):
                        self.warnings.append("확인되지 않은 게시글 ID")
                        break
                key = (name, dump(args))
                if key in seen:
                    self.warnings.append("같은 도구와 인자가 반복되어 중단")
                    break
                seen.add(key)
            if name == "rag_search":
                await asyncio.to_thread(self.search, args["query"], origin)
                continue
            start = perf_counter()
            try:
                r = await call_tool(session, name, args)
            except TimeoutError:
                r = dict(error="조회 시간 초과")
            if (
                not r.get("error")
                and name == "get_post"
                and not valid_detail(r.get("result"), args["post_id"])
            ):
                r = dict(error="상세 조회 ID 또는 본문 형식 불일치")
            if r.get("error"):
                self.step(name, start, origin, "error")
                if self.stage == "guard" and name == "get_post" and n + 1 < budget and not retrying:
                    self.guards.append("상세 조회 재시도")
                    retry = name, args
                    continue
                self.warnings.append(name + " 실패 · " + r["error"])
                break
            self.absorb(name, r["result"])
            self.step(name, start, origin)
            self.trace[-1]["arguments"] = args
        else:
            if budget > 1:
                self.warnings.append("추가 호출 한도 도달")
        return {"ok": True}

    def generate(self):
        docs = self.sources()

        def write(issues=None):
            return answer(
                self.question, docs, baseline=self.stage == "llm", feedback=issues, observations=self.notes
            )

        text = write()
        if self.stage == "guard":
            issues = audit(self.question, docs, text, self.requirements)
            if issues:
                self.guards.extend(issues)
                text = write(issues)
                unresolved = audit(self.question, docs, text, self.requirements)
                if unresolved:
                    self.guards.extend(unresolved)
                    self.warnings.append("재검증 후 일부 근거 미확인")
                    text = "게시판에서 답변할 근거를 충분히 확인하지 못했습니다."
            if re.search(r"모두|각각|모든|전부|전체", self.question):
                if not self.searched or self.limited or missing_titles(self.docs, self.matched):
                    self.warnings.append("전체 조회 범위 또는 본문 미확인")
        return text


def run(collection, question, stage="guard", k=3, *, study=False, route_first=False):
    if stage not in STAGES or (route_first and stage not in ("guard", "agent")):
        raise ValueError("실험 단계 오류")
    state = Session(question, collection, k, stage)
    out = {"stage": stage, "k": k, "question": question, "route_first": route_first}
    start = perf_counter()
    with measure() as events:
        try:
            if stage != "llm" and not route_first:
                state.search(question, "retrieval")
            if stage in STAGES[2:]:

                async def handler(session, tools):
                    return await state.loop(session, tools, route_first)

                result = run_request(handler=handler, study=study)
                if result.get("error"):
                    raise RuntimeError(result["error"])
            out["answer"] = state.generate()
        except Exception as e:
            out["error"] = failure(e)
    docs = state.sources()
    cites = citation_ids(out.get("answer", ""))
    out.update(
        docs=docs,
        decisions=state.decisions,
        guards=state.guards,
        notes=state.notes,
        trace=state.trace,
        tools=[x["name"] for x in state.trace],
        warnings=state.warnings,
        sources=[
            dict(number=n, post_id=d["id"], title=d["title"]) for n, d in enumerate(docs, 1) if n in cites
        ],
        metrics=dict(cost(events, start), tool_calls=sum(t["name"] != "rag_search" for t in state.trace)),
    )
    return out
