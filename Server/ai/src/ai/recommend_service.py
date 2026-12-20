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
from ai.detour import WalkTimes, neighbors
from ai.llm import StructuredLlm
from ai.make_scenarios import detour_km, km
from ai.origin_store import OriginStore
from ai.place_store import PlaceStore
from ai.route_service import LegPlanner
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


def timing_ms(timings: list[dict], graph_ms: float, travel_ms: float, start: float) -> dict:
    """노드별 걸린 시간(ms). select·verify는 시도마다 하나씩 (재시도가 얼마나 걸렸는지 보이게).
    graph: 그래프 전체, travel: 최종 대체지의 실제 이동 시간, recommend: 요청 변환·응답 조립까지. 노드 합과 graph의 차이가 LangGraph 자체 비용이다."""
    by_node = lambda name: [t["ms"] for t in timings if t["node"] == name]
    prepare = by_node("prepare")
    return {"prepare": prepare[0] if prepare else 0.0, "select": by_node("select"), "verify": by_node("verify"),
            "graph": graph_ms, "travel": travel_ms, "recommend": round((time.perf_counter() - start) * 1000, 1)}


class Recommender:
    def __init__(self, llm: StructuredLlm, store: PlaceStore, names: dict[str, str],
                 embeddings: EmbeddingIndex | None = None, walk: WalkTimes | None = None,
                 planner: LegPlanner | None = None, origins: OriginStore | None = None) -> None:
        self._store = store
        self._planner, self._origins = planner, origins
        self._graph = recommend_graph.build_graph(llm, store.by_id, store.labels, names, embeddings, walk)

    def recommend(self, stops: list[StopInput], rain_stop_id: int, start_id: str | None = None,
                  end_id: str | None = None) -> dict:
        start = time.perf_counter()
        scenario = self.to_scenario(stops, rain_stop_id, start_id, end_id)
        graph_start = time.perf_counter()
        state = self._graph.invoke({"scenario": scenario})
        graph_ms = round((time.perf_counter() - graph_start) * 1000, 1)
        rain_order = scenario["rain"]["stop_order"]
        rain = scenario["stops"][rain_order]
        accepted = state.get("accepted", [])
        travel_start = time.perf_counter()
        added = self._added_minutes(scenario, [pick["id"] for pick in accepted])
        travel_ms = round((time.perf_counter() - travel_start) * 1000, 1)
        alternatives = []
        for pick in accepted:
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
                "added_minutes": added.get(p["contentid"]),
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
                "timing_ms": timing_ms(state.get("timings", []), graph_ms, travel_ms, start),
            },
        }

    def _added_minutes(self, scenario: dict, alt_ids: list[str]) -> dict[str, int]:
        """대체지로 바꾸면 늘어나는 실제 이동 시간(분, 줄면 음수): 도보 15분 이하는 도보, 넘으면 대중교통.

        거르기(도보 시간)와 달리 사용자에게 보여 주는 값이라 앱 타임라인과 같은 계산(LegPlanner)을 쓴다.
        한 구간이라도 구하지 못하면 그 대체지는 빠진다(앱은 직선거리만 보여 준다).
        """
        prev, nxt = neighbors(scenario)
        if self._planner is None or not alt_ids or (prev is None and nxt is None):
            return {}
        rain_id = scenario["stops"][scenario["rain"]["stop_order"]]["contentid"]

        def legs(x: str) -> list[tuple[str, str]]:
            return ([(prev["contentid"], x)] if prev else []) + ([(x, nxt["contentid"])] if nxt else [])

        minutes = self._planner.minutes([leg for x in [rain_id, *alt_ids] for leg in legs(x)])
        totals = {x: sum(minutes[leg] for leg in legs(x)) for x in [rain_id, *alt_ids]
                  if all(leg in minutes for leg in legs(x))}
        if rain_id not in totals:
            return {}
        return {x: totals[x] - totals[rain_id] for x in alt_ids if x in totals}

    def _endpoint(self, origin_id: str | None) -> dict | None:
        if origin_id is None:
            return None
        o = self._origins.get(origin_id) if self._origins else None
        if o is None:
            raise RequestError(f"출발지·도착지 {origin_id}를 찾을 수 없다")
        return {"contentid": o["id"], "title": o["name"], "lat": o["lat"], "lon": o["lon"]}

    def to_scenario(self, stops: list[StopInput], rain_stop_id: int, start_id: str | None = None,
                    end_id: str | None = None) -> dict:
        """앱 요청 → 평가 시나리오와 같은 모양. 방문 시각순으로 정렬한다.
        출발지·도착지는 우회 시간에만 쓰고 LLM 프롬프트에는 넣지 않는다(평가와 같은 프롬프트 유지)."""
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
            "start": self._endpoint(start_id),
            "end": self._endpoint(end_id),
            "rain": {"stop_order": rain_order},
            "constraints": {
                "allowed_indoor": ALLOWED_INDOOR,
                "max_distance_km": MAX_DISTANCE_KM,
                "exclude_contentids": [st["contentid"] for st in scenario_stops],
            },
        }
