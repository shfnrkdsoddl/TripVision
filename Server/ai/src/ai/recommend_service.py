"""앱의 추천 요청을 LangGraph 추천 그래프에 연결한다. (POST /recommend)

- 앱은 장소 id와 방문 시각만 보낸다. 이름·좌표·설명글·실내 여부는 서버 스냅샷에서 찾는다.
  (1주차 결정: 경로의 장소와 추천·검증에 쓰는 데이터가 항상 같다)
- 요청을 평가 시나리오와 같은 모양으로 바꿔 그래프에 넣는다. 그래서 앱에서 도는 추천과
  평가에서 잰 추천이 같은 코드·프롬프트·조건(실내·혼합, 5km, 경로 중복 아님)을 쓴다.
"""
import time
from dataclasses import dataclass
from datetime import datetime

from ai import recommend_graph
from ai.llm import StructuredLlm
from ai.make_scenarios import detour_km, km
from ai.place_store import PlaceStore
from ai.similar import EmbeddingIndex

# 평가 시나리오와 같은 조건 (docs/eval-design.md "시나리오")
ALLOWED_INDOOR = ["indoor", "mixed"]
MAX_DISTANCE_KM = 5.0


class RequestError(ValueError):
    """요청이 잘못됐다 (없는 장소, 경로에 없는 비 오는 장소 등). API에서 422로 돌려준다."""


@dataclass
class StopInput:
    stop_id: int
    content_id: str
    visit_at: datetime


def timing_ms(timings: list[dict], graph_ms: float, start: float) -> dict:
    """노드별 걸린 시간(ms). select·verify는 시도마다 하나씩 (재시도가 얼마나 걸렸는지 보이게).
    graph: 그래프 전체, recommend: 요청 변환·응답 조립까지. 노드 합과 graph의 차이가 LangGraph 자체 비용이다."""
    by_node = lambda name: [t["ms"] for t in timings if t["node"] == name]
    prepare = by_node("prepare")
    return {"prepare": prepare[0] if prepare else 0.0, "select": by_node("select"), "verify": by_node("verify"),
            "graph": graph_ms, "recommend": round((time.perf_counter() - start) * 1000, 1)}


class Recommender:
    def __init__(self, llm: StructuredLlm, store: PlaceStore, names: dict[str, str],
                 embeddings: EmbeddingIndex | None = None) -> None:
        self._store = store
        self._graph = recommend_graph.build_graph(llm, store.by_id, store.labels, names, embeddings)

    def recommend(self, stops: list[StopInput], rain_stop_id: int) -> dict:
        start = time.perf_counter()
        scenario = self.to_scenario(stops, rain_stop_id)
        graph_start = time.perf_counter()
        state = self._graph.invoke({"scenario": scenario})
        graph_ms = round((time.perf_counter() - graph_start) * 1000, 1)
        rain_order = scenario["rain"]["stop_order"]
        rain = scenario["stops"][rain_order]
        alternatives = []
        for pick in state.get("accepted", []):
            p = self._store.by_id[pick["id"]]
            alternatives.append({
                "content_id": p["contentid"],
                "title": p["title"],
                "content_type_id": p["content_type_id"],
                "content_type": p["content_type"],
                "lat": p["lat"],
                "lon": p["lon"],
                "addr": p.get("addr"),
                "image": p.get("image"),
                "indoor": self._store.indoor(p["contentid"]),
                "km": round(km(p, rain), 2),
                "detour_km": round(detour_km(scenario["stops"], rain_order, p), 2),
                "reason": pick.get("reason", ""),
            })
        return {
            "alternatives": alternatives,
            "meta": {
                "candidates": state.get("pool", 0),
                "shown": len(state.get("candidates", [])),
                "attempts": state.get("attempts", 0),
                "llm_calls": len(state.get("calls", [])),
                "model": recommend_graph.MODEL,
                "graph_version": state.get("graph_version", recommend_graph.GRAPH_VERSION),
                "input_tokens": sum(c["usage"]["input_tokens"] for c in state.get("calls", [])),
                "output_tokens": sum(c["usage"]["output_tokens"] for c in state.get("calls", [])),
                "timing_ms": timing_ms(state.get("timings", []), graph_ms, start),
            },
        }

    def to_scenario(self, stops: list[StopInput], rain_stop_id: int) -> dict:
        """앱 요청 → 평가 시나리오와 같은 모양. 방문 시각순으로 정렬한다."""
        ids = [s.stop_id for s in stops]
        if len(set(ids)) != len(ids):
            raise RequestError("stop_id가 겹친다")
        ordered = sorted(stops, key=lambda s: s.visit_at)
        rain_order = next((i for i, s in enumerate(ordered) if s.stop_id == rain_stop_id), None)
        if rain_order is None:
            raise RequestError(f"rain_stop_id={rain_stop_id}가 경로에 없다")

        scenario_stops = []
        for i, s in enumerate(ordered):
            p = self._store.get(s.content_id)
            if p is None:
                raise RequestError(f"content_id={s.content_id}는 장소 데이터에 없다")
            scenario_stops.append({
                "order": i,
                "contentid": p["contentid"],
                "title": p["title"],
                "content_type": p["content_type"],
                "lat": p["lat"],
                "lon": p["lon"],
                "visit_at": s.visit_at.strftime("%Y-%m-%dT%H:%M"),
            })
        return {
            "id": "app",
            "stops": scenario_stops,
            "rain": {"stop_order": rain_order},
            "constraints": {
                "allowed_indoor": ALLOWED_INDOOR,
                "max_distance_km": MAX_DISTANCE_KM,
                "exclude_contentids": [st["contentid"] for st in scenario_stops],
            },
        }
