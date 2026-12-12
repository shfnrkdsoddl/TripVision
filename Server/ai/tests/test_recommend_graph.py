"""LangGraph 추천 흐름 테스트. 가짜 LLM이 정해진 답을 차례로 돌려준다 (네트워크·data/ 없이)."""
from ai.llm import Usage
from ai.recommend_graph import MAX_ATTEMPTS, MAX_DETOUR_KM, build_graph, check, lg_candidates


def place(cid: str, title: str, lat: float, lon: float = 129.0) -> dict:
    return {"contentid": cid, "title": title, "content_type": "문화시설", "lcls3": "VE0101",
            "lat": lat, "lon": lon, "overview": f"{title} 설명"}


# 비 오는 장소(rain)는 위도 35.10. 위도 0.01도 ≈ 1.1km
PLACES = {p["contentid"]: p for p in [
    place("rain", "폭포", 35.10),
    place("a", "가까운 박물관", 35.11),
    place("b", "미술관", 35.12),
    place("c", "먼 전시관", 35.20),        # 약 11km → 거리 조건 밖
    place("d", "야외 공원", 35.11),       # outdoor → 제외
    place("e", "약한 장소", 35.11),       # weak → 제외
    place("f", "경로에 있는 곳", 35.11),  # 경로 → 제외
]}
LABELS = {
    "a": {"indoor": "indoor"}, "b": {"indoor": "mixed"}, "c": {"indoor": "indoor"},
    "d": {"indoor": "outdoor"}, "e": {"indoor": "indoor", "weak": True}, "f": {"indoor": "indoor"},
}
SCENARIO = {
    "id": "T1",
    "stops": [
        {"order": 0, "title": "경로에 있는 곳", "content_type": "문화시설", "visit_at": "2026-12-06T10:00", "contentid": "f",
         "lat": 35.11, "lon": 129.0},
        {"order": 1, "title": "폭포", "content_type": "관광지", "visit_at": "2026-12-06T13:00", "contentid": "rain",
         "lat": 35.10, "lon": 129.0},
    ],
    "rain": {"stop_order": 1},
    "constraints": {"allowed_indoor": ["indoor", "mixed"], "max_distance_km": 5.0, "exclude_contentids": ["f", "rain"]},
}


class FakeLlm:
    def __init__(self, answers: list[list[dict]]) -> None:
        self.answers = answers
        self.prompts: list[str] = []

    def structured(self, model, system, user, schema_name, schema):
        self.prompts.append(user)
        recs = self.answers[len(self.prompts) - 1]
        return {"recommendations": recs}, Usage(model, 100, 0, 10, 0, 0.1)


def rec(cid: str) -> dict:
    return {"id": cid, "title": PLACES.get(cid, {}).get("title", "?"), "reason": "비슷하다"}


def run(answers):
    llm = FakeLlm(answers)
    state = build_graph(llm, PLACES, LABELS, {}).invoke({"scenario": SCENARIO})
    return state, llm


def test_candidates_are_filtered_and_sorted():
    ids = [c["id"] for c in lg_candidates(SCENARIO, PLACES, LABELS, {})]
    assert ids == ["a", "b"]   # 먼 곳·야외·약한 곳·경로에 있는 곳 제외, 가까운 순


def test_candidates_drop_large_detour():
    # 동선: 경로에 있는 곳(35.11) → 폭포(35.10). 폭포 대신 남쪽 35.08로 가면 왕복이 늘어난다.
    # 원래 앞 장소까지 1.1km, 바꾸면 3.3km → 우회 +2.2km (상한 안)
    # 35.07이면 4.4km → 우회 +3.3km (상한 밖), 원래 장소에서는 3.3km라 거리 조건(5km)은 통과한다
    places = {**PLACES, "near_detour": place("near_detour", "남쪽 전시관", 35.08),
              "far_detour": place("far_detour", "더 남쪽 전시관", 35.07)}
    labels = {**LABELS, "near_detour": {"indoor": "indoor"}, "far_detour": {"indoor": "indoor"}}
    ids = [c["id"] for c in lg_candidates(SCENARIO, places, labels, {})]
    assert "near_detour" in ids and "far_detour" not in ids
    assert MAX_DETOUR_KM == 3.0


def test_check_finds_unknown_duplicate_and_missing():
    assert check([rec("a"), rec("b")], {"a", "b"}) == ([rec("a"), rec("b")], [])
    accepted, errors = check([rec("a"), rec("a")], {"a", "b"})
    assert accepted == [rec("a")] and "두 번" in errors[0]
    accepted, errors = check([rec("zzz"), rec("b")], {"a", "b"})
    assert accepted == [rec("b")] and "목록에 없다" in errors[0]
    assert "1곳만" in check([rec("a")], {"a", "b"})[1][0]


def test_passes_on_first_try():
    state, llm = run([[rec("a"), rec("b")]])
    assert state["attempts"] == 1 and state["errors"] == []
    assert [r["id"] for r in state["accepted"]] == ["a", "b"]
    assert len(state["calls"]) == 1


def test_retries_with_feedback_then_passes():
    state, llm = run([[rec("zzz"), rec("b")], [rec("a"), rec("b")]])
    assert state["attempts"] == 2 and state["errors"] == []
    assert "목록에 없다" in llm.prompts[1] and "목록에 없다" not in llm.prompts[0]
    assert llm.prompts[1].startswith(llm.prompts[0])   # 재시도는 끝에만 덧붙여 캐시가 유지된다
    assert len(state["calls"]) == 2                     # 리듀서로 호출 기록이 쌓인다


def test_노드마다_걸린_시간을_남긴다():
    state, _ = run([[rec("zzz"), rec("b")], [rec("a"), rec("b")]])
    assert [t["node"] for t in state["timings"]] == ["prepare", "select", "verify", "select", "verify"]
    assert all(t["ms"] >= 0 for t in state["timings"])


def test_gives_up_after_max_attempts_and_returns_only_valid():
    state, llm = run([[rec("zzz"), rec("b")]] * MAX_ATTEMPTS)
    assert state["attempts"] == MAX_ATTEMPTS and len(llm.prompts) == MAX_ATTEMPTS
    assert [r["id"] for r in state["accepted"]] == ["b"]


def test_no_candidates_skips_llm():
    llm = FakeLlm([])
    state = build_graph(llm, PLACES, {}, {}).invoke({"scenario": SCENARIO})
    assert state["candidates"] == [] and llm.prompts == []


# ---- 3판: 임베딩 유사도 상위 K곳 ----

def test_3판은_유사도순_상위_K곳만_LLM에_준다(monkeypatch):
    import numpy as np
    from ai import recommend_graph
    from ai.similar import EmbeddingIndex

    monkeypatch.setattr(recommend_graph, "SHORTLIST_K", 1)
    # 비 오는 장소와 b가 같은 방향, a는 다른 방향 → 가까운 a보다 b가 먼저
    emb = EmbeddingIndex(["rain", "a", "b"], np.asarray([[1, 0], [0, 1], [1, 0]], dtype=np.float32))
    # 후보가 1곳이라 2곳을 채울 수 없어 재시도를 다 쓴다. 잘린 a를 고르면 목록에 없다고 걸러진다
    llm = FakeLlm([[rec("b"), rec("a")]] * MAX_ATTEMPTS)
    state = build_graph(llm, PLACES, LABELS, {}, emb).invoke({"scenario": SCENARIO})
    assert [c["id"] for c in state["candidates"]] == ["b"]
    assert state["pool"] == 2 and state["graph_version"] == 3
    assert "가까운 박물관" not in llm.prompts[0]       # 잘린 후보는 프롬프트에 없다
    assert state["accepted"] == [rec("b")] and "id=a" in state["errors"][0]


def test_임베딩이_없으면_2판():
    state, _ = run([[rec("a"), rec("b")]])
    assert state["graph_version"] == 2 and state["pool"] == 2 and len(state["candidates"]) == 2
