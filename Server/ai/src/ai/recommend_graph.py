"""LangGraph 1단계: 후보 준비 → 선택 → 검증 → (실패하면) 재시도. (docs/eval-design.md "LangGraph 1단계")

    prepare ──▶ select ──▶ verify ──통과──▶ END
                  ▲           │
                  └──실패(최대 2번 더)──┘

- prepare (코드): 우리 실내 판단으로 후보를 거른다. 실내·혼합 + 5km 이내 + 경로에 없음 + 약한 장소 아님
  + 우회 거리 +3km 이하(그래프 2판, 12-06).
  4판(12-20): 우회를 직선이 아니라 실제 길의 **도보 시간 +45분 이하**로 본다(ai.detour). 2곳이 안 되면 5km 안에서
  덜 도는 순으로 2곳까지 채운다. 도보 시간을 구할 수 없으면(OSRM 장애) 예전 직선 기준으로 거르고 3판으로 기록한다.
  B1·B2는 가까운 60곳(실내·야외 섞임)을 줘서 실내 후보의 약 44%를 보지 못했다. 1·2판은 걸러진 후보 **전부**를 준다.
  3판(12-06): 걸러진 후보를 설명글 임베딩(text-embedding-3-small)의 유사도순으로 정렬해 **상위 15곳**만 준다.
  거리순·분류 규칙은 심판이 좋게 본 장소를 무작위보다 앞에 두지 못했고(순서 맞춤률 0.44·0.46), 임베딩은 0.78이었다.
  목록은 유사도순 그대로 준다. 비 오는 장소에 임베딩이 없으면(식당 등) 가까운 15곳. (docs/devlog.md 12-06)
- select (LLM): B2와 같은 시스템 프롬프트·모델·목록 형식(설명글 포함)으로 2곳을 고른다.
  재시도 때는 앞 답의 문제를 프롬프트 **끝에** 붙인다. 앞부분이 같아 프롬프트 캐시가 그대로 적용된다.
- verify (코드): 후보 목록에 있는 id인가, 두 곳이 서로 다른가, 2곳을 채웠는가.
  후보 목록이 이미 실내·거리·경로 조건을 만족하므로 "목록에 있다"는 확인이 그 조건들을 함께 보장한다.
- 재시도 후에도 실패하면 통과한 추천만 돌려준다(2곳보다 적을 수 있음). 틀린 장소는 사용자에게 보이지 않는다.

LLM 호출은 ai.llm의 StructuredLlm으로 한다. LangChain 모델 래퍼를 쓰지 않아 제공자 교체 구조와 토큰 기록 방식이 그대로다.
LangGraph는 상태를 들고 노드 사이를 오가며, 조건에 따라 되돌아가는 흐름만 맡는다.
"""
import logging
import operator
import time
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from ai import baseline
from ai.detour import MAX_DETOUR_MIN, WalkTimes, walk_detours
from ai.llm import StructuredLlm
from ai.make_scenarios import detour_km, km
from ai.routing import RoutingError
from ai.similar import EmbeddingIndex, rank

logger = logging.getLogger(__name__)

MODEL = baseline.MODEL
N_RECS = baseline.N_RECS
MAX_ATTEMPTS = 3          # 첫 시도 + 재시도 2번
# 앞뒤 장소를 거칠 때 늘어나는 거리의 상한. 미리 계산할 수 있는 조건이라 검증·재시도가 아니라 후보 거르기에서 뺀다.
# +3km: 평가 세트(test 20개)에서 모든 시나리오에 후보가 2곳 이상 남는 가장 작은 정수값 (+2km면 1곳만 남는 시나리오가 있다)
MAX_DETOUR_KM = 3.0
# 그래프 버전: 1: 12-04 (우회 상한 없음), 2: 12-06 (우회 +3km 상한), 3: 12-06 (임베딩 유사도 상위 15곳),
#              4: 12-20 (우회 상한을 도보 시간 +45분으로)
# build_graph에 임베딩과 도보 시간을 주면 4판, 임베딩만 주면 3판, 둘 다 없으면 2판 (state["graph_version"]).
GRAPH_VERSION = 4
SHORTLIST_K = 15            # 임베딩 3단계 재현율로 정함 (K=10도 재현율은 같지만 좋은 장소 5곳 기준이라 여유를 둠)
SHORTLIST_METHOD = "emb-small"


class RecState(TypedDict, total=False):
    """노드끼리 주고받는 상태. 노드는 바꿀 키만 dict로 돌려주고, LangGraph가 합친다."""
    scenario: dict                                 # 입력: 경로와 비 오는 장소, 조건
    candidates: list[dict]                         # prepare가 채움. LLM에 주는 후보 (3판은 상위 15곳)
    pool: int                                      # 거른 뒤 전체 후보 수 (3판에서 자르기 전)
    graph_version: int                             # prepare가 채움 (2, 3, 4)
    picks: list[dict]                              # 가장 최근 select의 답 [{id, title, reason}]
    accepted: list[dict]                           # verify를 통과한 추천 (최종 결과)
    errors: list[str]                              # 가장 최근 verify의 문제 (없으면 통과)
    attempts: int                                  # select를 부른 횟수
    calls: Annotated[list[dict], operator.add]     # LLM 호출 기록. 리듀서(operator.add)로 노드마다 덧붙인다
    timings: Annotated[list[dict], operator.add]   # 노드 실행마다 {node, ms}. 재시도하면 select·verify가 여러 번 쌓인다


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def lg_candidates(scenario: dict, places: dict[str, dict], labels: dict[str, dict], names: dict[str, str],
                  walk: WalkTimes | None = None) -> list[dict]:
    """우리 실내 판단으로 거른 후보 전부. 정렬은 (거리, id)로 고정해 실행마다 순서가 같다.

    walk를 주면 우회를 도보 시간으로 거른다(4판, RoutingError가 날 수 있다). 없으면 직선거리(2·3판)."""
    c = scenario["constraints"]
    rain_order = scenario["rain"]["stop_order"]
    rain = scenario["stops"][rain_order]
    route = set(c["exclude_contentids"])
    near = []
    for cid, label in labels.items():
        p = places.get(cid)
        if not p or cid in route or label.get("weak") or label["indoor"] not in c["allowed_indoor"]:
            continue
        d = km(p, rain)
        if d <= c["max_distance_km"] and (walk is not None
                                          or detour_km(scenario["stops"], rain_order, p) <= MAX_DETOUR_KM):
            near.append((round(d, 3), cid, p))
    near.sort(key=lambda x: (x[0], x[1]))
    if walk is not None:
        near = within_walk_detour(scenario, near, walk)
    return [
        {"id": cid, "title": p["title"], "type": p["content_type"],
         "category": names.get(p.get("lcls3") or "", ""), "km": round(d, 1)}
        for d, cid, p in near
    ]


def within_walk_detour(scenario: dict, near: list[tuple], walk: WalkTimes) -> list[tuple]:
    """도보 우회 +45분 이하만. N_RECS곳이 안 되면 덜 도는 순으로 채운다(주변에 실내 장소가 적은 지역, 12-20 결정)."""
    detours = walk_detours(scenario, [p for _, _, p in near], walk)
    ok = {cid for (_, cid, _), m in zip(near, detours) if m <= MAX_DETOUR_MIN}
    if len(ok) < N_RECS:
        by_detour = sorted(zip(detours, near), key=lambda x: (x[0], x[1][0], x[1][1]))
        ok |= {cid for _, (_, cid, _) in by_detour[:N_RECS]}
    return [x for x in near if x[1] in ok]


def shortlist(scenario: dict, cands: list[dict], places: dict[str, dict], embeddings: EmbeddingIndex) -> list[dict]:
    """3판: 비 오는 장소와 설명글이 비슷한 순으로 SHORTLIST_K곳. 순서도 유사도순."""
    rain_id = scenario["stops"][scenario["rain"]["stop_order"]]["contentid"]
    by_id = {c["id"]: c for c in cands}
    return [by_id[r.id] for r in rank(rain_id, cands, places, SHORTLIST_METHOD, embeddings)[:SHORTLIST_K]]


def user_prompt(scenario: dict, cands: list[dict], places: dict[str, dict], feedback: list[str]) -> str:
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    text = (
        f"오늘 부산 일정:\n{baseline.route_text(scenario)}\n\n"
        f"비 예보된 장소 {rain['title']} 설명: {baseline.short_overview(places[rain['contentid']])}\n\n"
        f"아래는 {rain['title']}에서 {scenario['constraints']['max_distance_km']:g}km 안의 실내 장소 후보다"
        f"(실내 여부와 거리는 확인됨).\n{baseline.listing_with_overview(cands, places)}\n\n"
        f"이 목록에서 {rain['visit_at'][11:16]} {rain['title']} 대신 갈 장소 {N_RECS}곳을 골라 id와 함께 답해 줘."
    )
    if feedback:
        text += "\n\n앞의 답에 문제가 있었다. 고쳐서 다시 답해 줘:\n" + "\n".join(f"- {f}" for f in feedback)
    return text


def check(picks: list[dict], cand_ids: set[str]) -> tuple[list[dict], list[str]]:
    """검증: (통과한 추천, 문제 목록). 순수 함수라 LLM 없이 테스트한다."""
    accepted, errors, seen = [], [], set()
    for p in picks:
        pid = p.get("id", "")
        if pid not in cand_ids:
            errors.append(f"id={pid} ({p.get('title', '')})는 후보 목록에 없다. 목록의 id만 쓴다.")
        elif pid in seen:
            errors.append(f"id={pid} ({p.get('title', '')})를 두 번 골랐다. 서로 다른 장소를 고른다.")
        else:
            seen.add(pid)
            accepted.append(p)
    accepted = accepted[:N_RECS]
    if len(accepted) < N_RECS and not errors:
        errors.append(f"{N_RECS}곳을 골라야 하는데 {len(accepted)}곳만 답했다.")
    return accepted, errors


def build_graph(llm: StructuredLlm, places: dict[str, dict], labels: dict[str, dict], names: dict[str, str],
                embeddings: EmbeddingIndex | None = None, walk: WalkTimes | None = None):
    """데이터와 LLM은 바깥에서 넣는다(테스트에서는 가짜 LLM). 상태에는 시나리오별 값만 둔다.
    embeddings와 walk를 주면 4판(도보 우회 시간), embeddings만 주면 3판(유사도 상위 15곳), 없으면 2판(거른 후보 전부)."""

    def prepare(state: RecState) -> dict:
        start = time.perf_counter()
        version = 2 if embeddings is None else 3 if walk is None else 4
        try:
            cands = lg_candidates(state["scenario"], places, labels, names, walk if version == 4 else None)
        except RoutingError as e:      # 도보 시간을 못 구해도 추천은 한다 (직선 기준 3판)
            logger.warning("도보 우회 시간 실패, 직선거리로 거른다: %s", e)
            version = 3
            cands = lg_candidates(state["scenario"], places, labels, names)
        shown = shortlist(state["scenario"], cands, places, embeddings) if embeddings is not None else cands
        return {"candidates": shown, "pool": len(cands), "graph_version": version,
                "attempts": 0, "errors": [], "timings": [{"node": "prepare", "ms": _ms(start)}]}

    def select(state: RecState) -> dict:
        start = time.perf_counter()
        prompt = user_prompt(state["scenario"], state["candidates"], places, state.get("errors") or [])
        out, usage = llm.structured(MODEL, baseline.SYSTEM_PROMPT, prompt, "alternatives", baseline.SCHEMA_B1)
        return {"picks": out["recommendations"], "attempts": state["attempts"] + 1,
                "calls": [{"node": "select", "attempt": state["attempts"] + 1, "picks": out["recommendations"],
                           "usage": usage.to_dict()}],
                "timings": [{"node": "select", "ms": _ms(start)}]}

    def verify(state: RecState) -> dict:
        start = time.perf_counter()
        accepted, errors = check(state["picks"], {c["id"] for c in state["candidates"]})
        return {"accepted": accepted, "errors": errors, "timings": [{"node": "verify", "ms": _ms(start)}]}

    def after_verify(state: RecState) -> str:
        """조건부 엣지: 문제가 없거나 시도 횟수를 다 쓰면 끝, 아니면 select로 되돌아간다."""
        if not state["errors"] or state["attempts"] >= MAX_ATTEMPTS:
            return END
        return "select"

    g = StateGraph(RecState)
    g.add_node("prepare", prepare)
    g.add_node("select", select)
    g.add_node("verify", verify)
    g.add_edge(START, "prepare")
    # 후보가 하나도 없으면 LLM을 부르지 않고 끝낸다 (빈 목록에서 고르라고 하면 지어낼 수밖에 없다)
    g.add_conditional_edges("prepare", lambda s: "select" if s["candidates"] else END, ["select", END])
    g.add_edge("select", "verify")
    g.add_conditional_edges("verify", after_verify, ["select", END])
    return g.compile()
