"""기준선: LLM 한 번 호출로 대체지 2곳을 추천한다. (docs/eval-design.md "기준선")

- B0: 경로와 비 오는 장소만 준다. LLM이 **자기 지식**으로 장소 이름을 답한다.
      → 데이터 없이 LLM만 쓰면 생기는 문제(데이터에 없는 장소, 조건 위반)를 잰다.
- B1: 비 오는 장소 5km 안의 **주변 장소 목록**(실내·야외 섞임, 실내 판단은 알려 주지 않음)을 주고 그중에서 고르게 한다.
      → 데이터를 줘도 한 번 호출로는 남는 한계(실내 판단, 동선, 고르는 품질)를 잰다.
- B2: B1과 같은 주변 목록(가까운 순 60곳)에 **설명글**만 더한다. 비 오는 장소의 설명글도 준다. (12-04)
      → B1 → B2는 "정보의 효과"만 바꾼다. B2 → LangGraph는 후보 거르기(우리 실내 판단)와 구조(검증·재시도)의 효과다.
- 다음 단계(LangGraph)는 우리 실내 판단으로 후보를 거르고, 고른 뒤 검증하고, 틀리면 다시 고른다.
"""
from ai.make_scenarios import km

MODEL = "gpt-5.4-mini"
PROMPT_VERSION = 1
N_RECS = 2
B1_MAX_CANDIDATES = 60   # 목록이 길면 토큰이 늘어 가까운 순으로 자른다 (B2도 같은 목록)
# B2 설명글 길이. 심판이 보는 설명글(judge_calibration.OVERVIEW_CHARS)과 같게 맞춰,
# 추천하는 쪽과 채점하는 쪽이 같은 정보를 보게 한다.
B2_OVERVIEW_CHARS = 300

SYSTEM_PROMPT = """너는 부산 여행 일정을 돕는다.
사용자의 하루 경로 중 한 장소에 비가 예보됐다. 그 장소 대신 갈 **실내** 장소를 추천한다.

좋은 대체지:
- 비를 피할 수 있는 실내 장소다.
- 원래 장소에서 하려던 경험(볼거리·분위기·활동)과 비슷하다.
- 앞뒤 일정 사이 동선에서 크게 벗어나지 않는다. (원래 장소에서 5km 이내)
- 이미 경로에 있는 장소가 아니다.

reason에는 원래 장소와 무엇이 비슷한지, 왜 이 일정에 맞는지를 한국어 1~2문장으로 쓴다."""

SCHEMA_B0 = {
    "type": "object",
    "properties": {
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string", "description": "장소의 정확한 이름"},
                    "reason": {"type": "string"},
                },
                "required": ["title", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["recommendations"],
    "additionalProperties": False,
}

SCHEMA_B1 = {  # B2도 같은 스키마
    "type": "object",
    "properties": {
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "목록에 있는 장소의 id"},
                    "title": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["id", "title", "reason"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["recommendations"],
    "additionalProperties": False,
}


def route_text(scenario: dict) -> str:
    lines = []
    for st in scenario["stops"]:
        mark = "  ← 비 예보 (강수확률 80%)" if st["order"] == scenario["rain"]["stop_order"] else ""
        lines.append(f"{st['order'] + 1}. {st['visit_at'][11:16]} {st['title']} ({st['content_type']}){mark}")
    return "\n".join(lines)


def user_prompt_b0(scenario: dict) -> str:
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    return (
        f"오늘 부산 일정:\n{route_text(scenario)}\n\n"
        f"{rain['visit_at'][11:16]} {rain['title']} 대신 갈 실내 장소 {N_RECS}곳을 추천해 줘. "
        "실제로 있는 장소의 정확한 이름을 써 줘."
    )


def b1_candidates(scenario: dict, places: dict[str, dict], candidate_ids: set[str], names: dict[str, str]) -> list[dict]:
    """비 오는 장소 5km 안의 주변 장소 (실내·야외 섞임). 경로에 이미 있는 곳은 뺀다.

    정렬은 (거리, id). 12-06 전에는 거리만으로 정렬해, 좌표가 같은 장소의 순서와 60곳 경계가
    candidate_ids(set)의 순회 순서(PYTHONHASHSEED)에 따라 실행마다 달랐다.
    """
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    route = set(scenario["constraints"]["exclude_contentids"])
    near = []
    for cid in candidate_ids:
        p = places.get(cid)
        if not p or cid in route:
            continue
        d = km(p, rain)
        if d <= scenario["constraints"]["max_distance_km"]:
            near.append((d, cid, p))
    near.sort(key=lambda x: (x[0], x[1]))
    return [
        {"id": p["contentid"], "title": p["title"], "type": p["content_type"],
         "category": names.get(p.get("lcls3") or "", ""), "km": round(d, 1)}
        for d, _, p in near[:B1_MAX_CANDIDATES]
    ]


def user_prompt_b1(scenario: dict, cands: list[dict]) -> str:
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    listing = "\n".join(f"- id={c['id']} | {c['title']} | {c['type']} · {c['category']} | {c['km']}km" for c in cands)
    return (
        f"오늘 부산 일정:\n{route_text(scenario)}\n\n"
        f"아래는 {rain['title']} 주변 장소 목록이다(실내·야외가 섞여 있다).\n{listing}\n\n"
        f"이 목록에서 {rain['visit_at'][11:16]} {rain['title']} 대신 갈 실내 장소 {N_RECS}곳을 골라 id와 함께 답해 줘."
    )


def short_overview(p: dict) -> str:
    ov = " ".join((p.get("overview") or "").split())
    return ov[:B2_OVERVIEW_CHARS] + ("…" if len(ov) > B2_OVERVIEW_CHARS else "") if ov else "(설명 없음)"


def listing_with_overview(cands: list[dict], places: dict[str, dict]) -> str:
    """후보 목록 + 설명글. B2와 LangGraph 선택 노드가 같은 형식을 쓴다."""
    return "\n".join(
        f"- id={c['id']} | {c['title']} | {c['type']} · {c['category']} | {c['km']}km\n"
        f"  설명: {short_overview(places[c['id']])}"
        for c in cands
    )


def user_prompt_b2(scenario: dict, cands: list[dict], places: dict[str, dict]) -> str:
    """B1 프롬프트에 설명글만 더한다. 나머지(목록, 순서, 문장)는 B1과 같게 둔다."""
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    listing = listing_with_overview(cands, places)
    return (
        f"오늘 부산 일정:\n{route_text(scenario)}\n\n"
        f"비 예보된 장소 {rain['title']} 설명: {short_overview(places[rain['contentid']])}\n\n"
        f"아래는 {rain['title']} 주변 장소 목록이다(실내·야외가 섞여 있다).\n{listing}\n\n"
        f"이 목록에서 {rain['visit_at'][11:16]} {rain['title']} 대신 갈 실내 장소 {N_RECS}곳을 골라 id와 함께 답해 줘."
    )
