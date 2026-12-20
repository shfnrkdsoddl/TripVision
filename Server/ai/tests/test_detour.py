"""도보 우회 시간(그래프 4판)과 추천 시트의 실제 이동 시간. 가짜 시간표·가짜 LLM으로 네트워크 없이."""
import math
import time
from datetime import datetime

import httpx
import numpy as np
import pytest

from ai.detour import FileWalkTimes, neighbors, walk_detours
from ai.recommend_graph import build_graph, lg_candidates
from ai.recommend_service import Recommender, RequestError, StopInput
from ai.routing import OsrmWalkTimes, RoutingError
from ai.similar import EmbeddingIndex
from test_recommend_graph import LABELS, PLACES, SCENARIO, FakeLlm, rec

# 앞 장소 f → (비 오는 장소 rain | 대체지 a | b). 직선으로는 a·b 모두 가깝다
def walk(a: float, b: float, rain: float = 15) -> FileWalkTimes:
    return FileWalkTimes({"f>rain": rain, "f>a": a, "f>b": b})


class BrokenWalk:
    def table(self, sources, destinations):
        raise RoutingError("OSRM 꺼짐")


def ids(w) -> list[str]:
    return [c["id"] for c in lg_candidates(SCENARIO, PLACES, LABELS, {}, w)]


def test_detour_counts_both_neighbors():
    mid = {**SCENARIO, "stops": [*SCENARIO["stops"], {"contentid": "n", "lat": 35.1, "lon": 129.0}]}
    w = FileWalkTimes({"f>rain": 10, "rain>n": 10, "f>a": 30, "a>n": 5})
    assert walk_detours(mid, [PLACES["a"]], w) == [15]          # (30 + 5) − (10 + 10)


def test_start_and_end_are_neighbors_of_first_and_last_stop():
    one = {"stops": [{"contentid": "rain"}], "rain": {"stop_order": 0}}
    assert neighbors(one) == (None, None)
    assert neighbors({**one, "start": {"contentid": "s"}, "end": {"contentid": "e"}}) == (
        {"contentid": "s"}, {"contentid": "e"})
    # 가운데 장소면 출발지·도착지가 있어도 앞뒤 장소를 쓴다
    assert neighbors({**SCENARIO, "start": {"contentid": "s"}})[0]["contentid"] == "f"


def test_far_by_road_is_dropped_when_enough_candidates():
    places = {**PLACES, "g": {**PLACES["b"], "contentid": "g"}}
    labels = {**LABELS, "g": {"indoor": "indoor"}}
    w = FileWalkTimes({"f>rain": 15, "f>a": 20, "f>g": 60, "f>b": 61})      # g는 정확히 +45분(통과), b는 +46분
    assert [c["id"] for c in lg_candidates(SCENARIO, places, labels, {}, w)] == ["a", "g"]


def test_fills_to_two_by_smallest_detour():
    assert ids(walk(a=20, b=200)) == ["a", "b"]                  # 상한 안이 1곳뿐이면 채운다
    places = {**PLACES, "g": {**PLACES["b"], "contentid": "g"}}
    labels = {**LABELS, "g": {"indoor": "indoor"}}
    w = FileWalkTimes({"f>rain": 15, "f>a": 300, "f>b": 100, "f>g": 90})
    assert [c["id"] for c in lg_candidates(SCENARIO, places, labels, {}, w)] == ["b", "g"]


def test_unreachable_place_is_last_resort():
    places = {**PLACES, "g": {**PLACES["b"], "contentid": "g"}}
    labels = {**LABELS, "g": {"indoor": "indoor"}}
    w = FileWalkTimes({"f>rain": 15, "f>a": math.inf, "f>b": 20, "f>g": 25})
    assert [c["id"] for c in lg_candidates(SCENARIO, places, labels, {}, w)] == ["b", "g"]


def graph_state(w):
    emb = EmbeddingIndex(["rain", "a", "b"], np.asarray([[1, 0], [0, 1], [1, 0]], dtype=np.float32))
    return build_graph(FakeLlm([[rec("a"), rec("b")]]), PLACES, LABELS, {}, emb, w).invoke({"scenario": SCENARIO})


def test_osrm_failure_falls_back_to_straight_line():
    assert graph_state(walk(20, 25))["graph_version"] == 4
    state = graph_state(BrokenWalk())
    assert state["graph_version"] == 3
    assert [p["id"] for p in state["accepted"]] == ["a", "b"]     # 추천은 계속된다


# ---- OSRM table ----

def osrm(handler) -> OsrmWalkTimes:
    return OsrmWalkTimes("http://osrm", httpx.Client(transport=httpx.MockTransport(handler)))


def test_osrm_table_order_units_and_missing_route():
    seen = {}

    def handler(req: httpx.Request):
        seen["path"], seen["q"] = req.url.path, dict(req.url.params)
        return httpx.Response(200, json={"code": "Ok", "durations": [[600, None]]})

    out = osrm(handler).table([{"lat": 35.1, "lon": 129.0}], [{"lat": 35.2, "lon": 129.1}, {"lat": 35.3, "lon": 129.2}])
    assert out == [[10.0, math.inf]]                              # 초 → 분, 길 없음 → inf
    assert seen["path"] == "/table/v1/foot/129.0,35.1;129.1,35.2;129.2,35.3"     # 경도, 위도 순서
    assert (seen["q"]["sources"], seen["q"]["destinations"]) == ("0", "1;2")


def test_osrm_table_is_split_and_joined_in_order():
    sizes = []

    def handler(req: httpx.Request):
        src = req.url.params["sources"].split(";")
        dst = req.url.params["destinations"].split(";")
        sizes.append(len(src) + len(dst))
        pts = req.url.path.rsplit("/", 1)[1].split(";")
        val = lambda i: float(pts[int(i)].split(",")[1])
        return httpx.Response(200, json={"durations": [[(val(s) + val(d)) * 60 for d in dst] for s in src]})

    one, many = [{"lat": 0, "lon": 0}], [{"lat": i, "lon": 0} for i in range(200)]
    assert osrm(handler).table(one, many) == [[float(i) for i in range(200)]]
    assert osrm(handler).table(many, one) == [[float(i)] for i in range(200)]
    assert max(sizes) <= 100


def test_osrm_rechecks_near_pair_with_odd_time():
    asked = []

    def handler(req: httpx.Request):
        n = len(req.url.params["destinations"].split(";"))
        asked.append(n)
        return httpx.Response(200, json={"durations": [[30] if n == 1 else [2000, 2000]]})

    src = [{"lat": 35.1, "lon": 129.0}]
    near, far = {"lat": 35.1005, "lon": 129.0}, {"lat": 35.12, "lon": 129.0}      # 약 55m, 2.2km
    out = osrm(handler).table(src, [near, far])[0]
    assert out == [0.5, 2000 / 60] and asked == [2, 1]            # 가까운 쌍만 다시 묻는다


def test_osrm_error_becomes_routing_error():
    with pytest.raises(RoutingError):
        osrm(lambda r: httpx.Response(500)).table([{"lat": 1, "lon": 1}], [{"lat": 1, "lon": 1}])


# ---- 추천 시트의 "이동 +n분" ----

class FakeStore:
    by_id = {cid: {**p, "content_type_id": 14} for cid, p in PLACES.items()}
    labels = LABELS

    def get(self, cid):
        return self.by_id.get(cid)

    def indoor(self, cid):
        return LABELS.get(cid, {}).get("indoor")


class FakeOrigins:
    def get(self, oid):
        return {"id": oid, "name": "부산역", "lat": 35.11, "lon": 129.04} if oid == "hub:busan_station" else None


class FakePlanner:
    def __init__(self, minutes):
        self.known, self.asked = minutes, []

    def minutes(self, pairs):
        self.asked = pairs
        return {p: self.known[p] for p in pairs if p in self.known}


def service(minutes) -> tuple[Recommender, FakePlanner]:
    planner = FakePlanner(minutes)
    return Recommender(FakeLlm([[rec("a"), rec("b")]]), FakeStore(), {}, planner=planner, origins=FakeOrigins()), planner


T = datetime(2026, 12, 21, 10)


def test_added_minutes_uses_start_and_end_for_single_stop():
    s = "hub:busan_station"
    r, planner = service({(s, "rain"): 30, ("rain", s): 31, (s, "a"): 20, ("a", s): 20, (s, "b"): 50, ("b", s): 45})
    out = r.recommend([StopInput(1, "rain", T)], 1, start_id=s, end_id=s)
    assert [a["added_minutes"] for a in out["alternatives"]] == [-21, 34]
    assert len(planner.asked) == 6                                # 2곳 추천이면 카카오 최대 6건


def test_added_minutes_is_null_when_unknown():
    r, _ = service({("f", "rain"): 10, ("f", "a"): 12})            # b의 시간을 못 구함
    out = r.recommend([StopInput(1, "f", T), StopInput(2, "rain", T.replace(hour=13))], 2)
    assert [a["added_minutes"] for a in out["alternatives"]] == [2, None]
    r, planner = service({})
    out = r.recommend([StopInput(1, "rain", T)], 1)                # 앞뒤 지점이 전혀 없음 (예전 앱)
    assert [a["added_minutes"] for a in out["alternatives"]] == [None, None] and planner.asked == []


def test_unknown_start_is_request_error():
    with pytest.raises(RequestError):
        service({})[0].recommend([StopInput(1, "rain", T)], 1, start_id="hub:none")


def test_planner_minutes_rounds_up_and_skips_failures_and_late():
    from ai.route_service import LegPlanner

    class P(LegPlanner):
        def plan(self, legs):
            if legs[0].to_id == "bad":
                raise RoutingError("x")
            if legs[0].to_id == "slow":
                time.sleep(0.5)
            return [{"minutes": 12.1}]

    p = P(None, None, None, None, None, None)
    assert p.minutes([("a", "b"), ("a", "bad"), ("a", "slow"), ("a", "b")], timeout_s=0.2) == {("a", "b"): 13}
