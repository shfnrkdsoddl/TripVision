"""구간 이동 계산(POST /route/legs) 테스트. 가짜 OSRM·가짜 카카오·메모리 캐시로 네트워크 없이 돈다."""
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from ai.collect_places import KST
from ai.main import app, get_legs
from ai.origin_store import OriginStore
from ai.place_store import PlaceStore
from ai.route_service import DailyCounter, LegPlanner, LegRequest
from ai.routing import KakaoQuotaError, RoutingError, TransitRoute, TransitStep, WalkRoute
from ai.transit_cache import TransitCache


def place(cid: str, lat: float, lon: float) -> dict:
    return {"contentid": cid, "title": cid, "content_type_id": 12, "content_type": "관광지", "role": "candidate",
            "lcls3": "X", "addr": None, "image": None, "lat": lat, "lon": lon}


PLACES = PlaceStore([place("near", 35.1000, 129.0000), place("near2", 35.1050, 129.0000),   # 약 0.56km
                     place("far", 35.1300, 129.0000)])                                       # 약 3.3km
ORIGINS = OriginStore([])          # 교통 거점(hub:busan_station 등)만


class FakeOsrm:
    """직선거리 × 1.2를 4km/h로 걷는다."""

    def __init__(self, fail: bool = False) -> None:
        self.fail, self.calls = fail, 0

    def walk(self, a, b):
        self.calls += 1
        if self.fail:
            raise RoutingError("down")
        meters = (abs(a[0] - b[0]) + abs(a[1] - b[1])) * 111_000 * 1.2
        return WalkRoute(meters, meters / (4000 / 3600), [a, b])


def transit(minutes: float = 12) -> TransitRoute:
    step = TransitStep("BUS", minutes * 60 - 120, 3000, "일반 71 (A > B)", ["71"], 6, [(35.101, 129.0), (35.129, 129.0)])
    return TransitRoute(minutes * 60, 3200, 0, 1550, [step])


class FakeKakao:
    def __init__(self, result=None, error: Exception | None = None) -> None:
        self.result, self.error, self.calls = result, error, 0

    def route(self, a, b):
        self.calls += 1
        if self.error:
            raise self.error
        return self.result


def planner(kakao=None, cache=None, budget: int = 100, osrm=None) -> LegPlanner:
    return LegPlanner(PLACES, ORIGINS, osrm or FakeOsrm(), kakao, cache or TransitCache(":memory:"),
                      DailyCounter(budget), walk_max_minutes=15)


def one(p: LegPlanner, a: str, b: str, mode=None) -> dict:
    return p.plan([LegRequest(a, b, mode)])[0]


def test_짧은_구간은_도보로_카카오를_부르지_않는다():
    kakao = FakeKakao(transit())
    leg = one(planner(kakao), "near", "near2")
    assert leg["mode"] == "walk" and leg["transit_status"] == "not_needed" and kakao.calls == 0
    assert leg["minutes"] == leg["walk"]["minutes"] < 15


def test_긴_구간은_대중교통이고_정류장까지_걷는_조각을_잇는다():
    leg = one(planner(FakeKakao(transit(12))), "near", "far")
    assert leg["mode"] == "transit" and leg["transit_status"] == "used" and leg["minutes"] == 12
    assert leg["walk"]["minutes"] > 15                      # 도보 시간도 함께 준다
    assert leg["path"][0] == (35.1, 129.0) and leg["path"][-1] == (35.13, 129.0)   # 출발지·도착지까지 이어짐
    assert (35.101, 129.0) in leg["path"]                   # 노선 좌표
    assert leg["transit"]["fare"] == 1550 and leg["transit"]["steps"][0]["vehicles"] == ["71"]


def test_자동인데_대중교통이_더_느리면_도보():
    leg = one(planner(FakeKakao(transit(90))), "near", "far")
    assert leg["mode"] == "walk" and leg["transit_status"] == "slower" and leg["transit"] is not None


def test_사용자가_고른_수단을_따른다():
    p = planner(FakeKakao(transit(90)))
    assert one(p, "near", "far", "transit")["mode"] == "transit"     # 느려도 사용자가 골랐으면 대중교통
    assert one(p, "near", "far", "walk")["mode"] == "walk"
    assert one(planner(FakeKakao(transit(5))), "near", "near2", "transit")["mode"] == "transit"   # 짧아도


def test_대중교통_경로가_없으면_도보로_답하고_없다는_결과도_캐시한다():
    kakao, cache = FakeKakao(None), TransitCache(":memory:")
    p = planner(kakao, cache)
    assert one(p, "near", "far")["transit_status"] == "no_route"
    assert one(p, "near", "far")["mode"] == "walk" and kakao.calls == 1


def test_캐시가_있으면_카카오를_다시_부르지_않는다():
    kakao = FakeKakao(transit())
    p = planner(kakao)
    first, second = one(p, "near", "far"), one(p, "near", "far")
    assert kakao.calls == 1 and second["transit_fetched_at"] == first["transit_fetched_at"]


def test_30일이_지난_캐시는_새로_받는다():
    cache = TransitCache(":memory:", ttl_days=30)
    cache.put(TransitCache.key("near", "far"), transit(30), now=datetime.now(KST) - timedelta(days=31))
    kakao = FakeKakao(transit(12))
    leg = one(planner(kakao, cache), "near", "far")
    assert kakao.calls == 1 and leg["minutes"] == 12 and not leg["transit_stale"]


@pytest.mark.parametrize("budget, error", [(0, None), (100, KakaoQuotaError("q")), (100, RoutingError("x"))])
def test_새로_받지_못하면_만료된_캐시를_오래된_정보로_쓴다(budget, error):
    cache = TransitCache(":memory:")
    cache.put(TransitCache.key("near", "far"), transit(20), now=datetime.now(KST) - timedelta(days=40))
    leg = one(planner(FakeKakao(transit(12), error), cache, budget), "near", "far")
    assert leg["mode"] == "transit" and leg["minutes"] == 20 and leg["transit_stale"]


def test_캐시도_없고_받을_수도_없으면_도보():
    leg = one(planner(FakeKakao(transit(), KakaoQuotaError("q"))), "near", "far")
    assert leg["mode"] == "walk" and leg["transit_status"] == "unavailable"
    assert one(planner(None), "near", "far")["transit_status"] == "unavailable"     # 카카오 키 없음(로컬)


def test_하루_상한을_넘으면_카카오를_부르지_않는다():
    kakao = FakeKakao(transit())
    p = planner(kakao, budget=1)
    one(p, "near", "far"); one(p, "far", "near")
    assert kakao.calls == 1


def test_하루_카운터는_날짜가_바뀌면_다시_센다():
    now = [datetime(2026, 12, 14, 23, 59, tzinfo=KST).timestamp()]
    c = DailyCounter(1, clock=lambda: now[0])
    assert c.take() and not c.take()
    now[0] += 120
    assert c.take()


# ---- API ----

@pytest.fixture
def client():
    p = planner(FakeKakao(transit(12)))
    app.dependency_overrides[get_legs] = lambda: p
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_API는_거점과_장소를_섞어_구간을_계산한다(client):
    res = client.post("/route/legs", json={"legs": [{"from_id": "hub:busan_station", "to_id": "near"},
                                                     {"from_id": "near", "to_id": "near2", "mode": "walk"}]})
    assert res.status_code == 200, res.text
    legs = res.json()["legs"]
    assert [l["index"] for l in legs] == [0, 1] and legs[1]["requested_mode"] == "walk"
    assert all(len(l["path"]) >= 2 for l in legs)


def test_API는_없는_장소면_422(client):
    assert client.post("/route/legs", json={"legs": [{"from_id": "near", "to_id": "nope"}]}).status_code == 422


def test_API는_OSRM이_실패하면_502():
    p = planner(osrm=FakeOsrm(fail=True))
    app.dependency_overrides[get_legs] = lambda: p
    try:
        assert TestClient(app).post("/route/legs", json={"legs": [{"from_id": "near", "to_id": "far"}]}).status_code == 502
    finally:
        app.dependency_overrides.clear()


def test_캐시_비우기와_통계():
    cache = TransitCache(":memory:")
    cache.put("a>b", transit()); cache.put("c>d", None)
    assert cache.stats()["total"] == 2 and cache.stats()["no_route"] == 1
    assert cache.clear() == 2 and cache.stats()["total"] == 0
