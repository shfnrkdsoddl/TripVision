"""구간 이동 계산 (POST /route/legs). 결정: docs/devlog.md 2026-12-13 결정 1·2·5-③·8, 2026-12-14 세부 1·2

- 서버는 구간마다 수단·시간·거리·경로 좌표만 준다. 도착 시각 계산은 앱이 한다(결정 8).
- 도보는 항상 계산한다(OSRM, 4km/h). 앱이 수단을 바꿀 때 비교해 보여 주고, 대중교통이 안 될 때의 대안이 된다.
- 수단: 앱이 정하지 않으면 도보 15분 이하면 도보, 넘으면 대중교통. 단 대중교통이 도보보다 느리면 도보.
  앱(사용자)이 정했으면 그대로 따른다(결정 5-③).
- 대중교통은 카카오(캐시 30일 → 하루 상한 안에서 새로 받기 → 실패하면 만료된 캐시). 그래도 없으면 도보로 답하고
  transit_status로 이유를 알린다. 정류장까지 걷는 구간은 카카오 응답에 좌표가 없어 OSRM으로 채운다(세부 1).
"""
import logging
import math
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from ai.collect_places import KST
from ai.origin_store import OriginStore
from ai.place_store import PlaceStore
from ai.routing import KakaoQuotaError, KakaoTransitClient, LatLon, OsrmClient, RoutingError, TransitRoute
from ai.transit_cache import TransitCache

logger = logging.getLogger(__name__)

Mode = Literal["walk", "transit"]
TransitStatus = Literal["used", "not_needed", "slower", "no_route", "unavailable"]


class RequestError(Exception):
    """앱 요청이 잘못됐다(없는 장소 등)."""


@dataclass
class LegRequest:
    from_id: str
    to_id: str
    mode: Mode | None = None          # None: 자동


class DailyCounter:
    """서버 전체 하루(한국 날짜) 호출 수. 카카오 무료 쿼터를 넘지 않게 막는다. 메모리라 재시작하면 0부터."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.time) -> None:
        self.limit = limit
        self.clock = clock
        self._day, self._count = "", 0
        self._lock = threading.Lock()      # 추천은 구간 여러 개를 동시에 계산한다

    def take(self) -> bool:
        with self._lock:
            day = datetime.fromtimestamp(self.clock(), KST).date().isoformat()
            if day != self._day:
                self._day, self._count = day, 0
            if self._count >= self.limit:
                return False
            self._count += 1
            return True


class LegPlanner:
    def __init__(self, places: PlaceStore, origins: OriginStore, osrm: OsrmClient, kakao: KakaoTransitClient | None,
                 cache: TransitCache, kakao_budget: DailyCounter, walk_max_minutes: float = 15) -> None:
        self._places, self._origins = places, origins
        self._osrm, self._kakao, self._cache, self._budget = osrm, kakao, cache, kakao_budget
        self._walk_max_s = walk_max_minutes * 60
        self._pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="legs")

    def point(self, point_id: str) -> LatLon:
        p = self._places.get(point_id) or self._origins.get(point_id)
        if p is None:
            raise RequestError(f"없는 장소: {point_id}")
        return p["lat"], p["lon"]

    def plan(self, legs: list[LegRequest]) -> list[dict]:
        """구간마다 결과 dict. OSRM이 실패하면 RoutingError(엔드포인트가 502로 바꾼다)."""
        points = {i: self.point(i) for leg in legs for i in (leg.from_id, leg.to_id)}   # 먼저 전부 확인(422)
        return [self._leg(n, leg, points[leg.from_id], points[leg.to_id]) for n, leg in enumerate(legs)]

    def minutes(self, pairs: list[tuple[str, str]], timeout_s: float = 4.0) -> dict[tuple[str, str], int]:
        """(출발 id, 도착 id)마다 자동 수단으로 걸리는 시간(분, 앱 타임라인과 같은 올림). 추천 시트의 "이동 +n분"용.

        동시에 묻고 timeout_s까지만 기다린다. 실패하거나 늦은 구간은 결과에서 빠진다(추천 자체는 막지 않는다).
        """
        futures = {self._pool.submit(self.plan, [LegRequest(a, b)]): (a, b) for a, b in dict.fromkeys(pairs)}
        done, late = wait(futures, timeout=timeout_s)
        for f in late:
            f.cancel()
        result = {}
        for f in done:
            try:
                result[futures[f]] = math.ceil(f.result()[0]["minutes"] - 1e-9)
            except (RoutingError, RequestError) as e:
                logger.warning("추천 이동 시간 실패 %s: %s", futures[f], e)
        if late:
            logger.warning("추천 이동 시간: %d구간이 %.0f초 안에 오지 않았다", len(late), timeout_s)
        return result

    def _leg(self, index: int, leg: LegRequest, a: LatLon, b: LatLon) -> dict:
        walk = self._osrm.walk(a, b)
        want_transit = leg.mode == "transit" or (leg.mode is None and walk.seconds > self._walk_max_s)
        transit, status, fetched_at, stale = None, "not_needed", None, False
        if want_transit:
            transit, status, fetched_at, stale = self._transit(leg, a, b)
            if transit and leg.mode is None and transit.seconds >= walk.seconds:
                status = "slower"                      # 자동 선택인데 대중교통이 더 느리면 걷는다
        use_transit = transit is not None and status == "used"
        result = {
            "index": index,
            "from_id": leg.from_id,
            "to_id": leg.to_id,
            "mode": "transit" if use_transit else "walk",
            "requested_mode": leg.mode,
            "minutes": round((transit.seconds if use_transit else walk.seconds) / 60, 1),
            "meters": round(transit.meters if use_transit else walk.meters),
            "path": self._transit_path(transit, a, b) if use_transit else walk.path,
            "walk": {"minutes": round(walk.seconds / 60, 1), "meters": round(walk.meters)},
            "transit": _transit_summary(transit) if transit else None,
            "transit_status": status,
            "transit_fetched_at": fetched_at.isoformat(timespec="seconds") if fetched_at else None,
            "transit_stale": stale,
        }
        return result

    def _transit(self, leg: LegRequest, a: LatLon, b: LatLon):
        """(경로, 상태, 받은 시각, 만료 여부). 캐시 → 카카오(하루 상한 안) → 만료 캐시 → 없음."""
        key = TransitCache.key(leg.from_id, leg.to_id)
        cached = self._cache.get(key)
        if cached and cached.fresh:
            return cached.route, ("used" if cached.route else "no_route"), cached.fetched_at, False
        if self._kakao is not None and self._budget.take():
            try:
                route = self._kakao.route(a, b)
                fetched_at = self._cache.put(key, route)
                return route, ("used" if route else "no_route"), fetched_at, False
            except KakaoQuotaError:
                logger.warning("카카오 대중교통 쿼터 소진")
            except RoutingError as e:
                logger.warning("카카오 대중교통 실패: %s", e)
        if cached:                                       # 새로 받지 못했으면 만료된 값이라도 쓴다
            return cached.route, ("used" if cached.route else "no_route"), cached.fetched_at, True
        return None, "unavailable", None, False

    def _transit_path(self, t: TransitRoute, a: LatLon, b: LatLon) -> list[LatLon]:
        """출발지 → (도보) → 첫 정류장 → 노선 → 마지막 정류장 → (도보) → 도착지. 도보 조각은 실패해도 직선으로 잇는다."""
        line = [p for s in t.steps for p in s.path]
        if not line:
            return [a, b]
        return self._walk_piece(a, line[0]) + line + self._walk_piece(line[-1], b)

    def _walk_piece(self, a: LatLon, b: LatLon) -> list[LatLon]:
        try:
            return self._osrm.walk(a, b).path
        except RoutingError:
            return [a, b]


def _transit_summary(t: TransitRoute) -> dict:
    return {
        "minutes": round(t.seconds / 60, 1),
        "meters": round(t.meters),
        "transfers": t.transfers,
        "fare": t.fare,
        "steps": [{"type": s.type, "minutes": round(s.seconds / 60, 1), "meters": round(s.meters),
                   "guidance": s.guidance, "vehicles": s.vehicles, "stops": s.stops} for s in t.steps],
    }
