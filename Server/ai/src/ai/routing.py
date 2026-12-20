"""구간 이동 계산에 쓰는 외부 엔진 클라이언트: OSRM(도보)과 카카오맵 대중교통. (12-13 결정 1·2)

- 좌표는 모두 (위도, 경도) 순서로 주고받는다. OSRM·카카오는 (경도, 위도) 순서라 여기서만 뒤집는다.
- OSRM은 우리 서버의 컨테이너(부산 영역, 걷는 속도 4km/h)라 호출 제한이 없고 수 ms에 답한다.
- 카카오는 하루 무료 1,000건이다. 캐시·하루 상한은 이 모듈 밖(route_service)에서 다룬다.
"""
import math
from dataclasses import dataclass, field

import httpx

from ai.make_scenarios import km

LatLon = tuple[float, float]


class RoutingError(Exception):
    """경로 엔진을 부르지 못했다(네트워크, 서버 오류, 응답 형식)."""


class KakaoQuotaError(RoutingError):
    """카카오 무료 쿼터를 다 썼다 (HTTP 400, code -10)."""


@dataclass
class WalkRoute:
    meters: float
    seconds: float
    path: list[LatLon]


@dataclass
class TransitStep:
    type: str                  # BUS / SUBWAY / WALKING(환승 통로 걷기, 예: "동래동래역 환승"). 정류장까지 걷는 구간은 없다
    seconds: float
    meters: float
    guidance: str              # 예: "일반 71외 1대 (신동아시장 > 흰여울 문화마을)"
    vehicles: list[str]        # 예: ["71", "7"]
    stops: int                 # 지나는 정류장 수 (타는 곳 포함)
    path: list[LatLon] = field(default_factory=list)


@dataclass
class TransitRoute:
    seconds: float             # 정류장까지 걷기 포함, 배차 대기 제외(출발 시각을 지정하지 않는다)
    meters: float
    transfers: int
    fare: int | None
    steps: list[TransitStep]


def _round(p: LatLon) -> LatLon:
    return round(p[0], 6), round(p[1], 6)


class OsrmClient:
    def __init__(self, base_url: str, client: httpx.Client | None = None) -> None:
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=10)

    def walk(self, a: LatLon, b: LatLon) -> WalkRoute:
        url = f"{self._base}/route/v1/foot/{a[1]},{a[0]};{b[1]},{b[0]}"
        try:
            body = self._client.get(url, params={"overview": "full", "geometries": "geojson"}).raise_for_status().json()
            route = body["routes"][0]
            path = [_round((lat, lon)) for lon, lat in route["geometry"]["coordinates"]]
            return WalkRoute(route["distance"], route["duration"], path)
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise RoutingError(f"OSRM 도보 경로 실패: {e}") from e


class OsrmWalkTimes:
    """여러 지점 사이의 도보 시간을 한 번에 (OSRM table). 추천 후보 거르기용이라 경로 좌표는 받지 않는다."""
    CHUNK = 90      # osrm-routed의 지점 수 상한(기본 100)보다 작게 나눠 묻는다
    # 바로 옆 두 지점을 여러 지점과 함께 물으면 드물게 한 바퀴 도는 시간이 온다(평가 2,244쌍 중 1쌍: 0.5분 → 33분, 12-20).
    # 한 쌍만 물으면 맞으므로, 가까운데 오래 걸린다는 쌍만 다시 묻는다. 정말 막힌 곳이면 같은 값이 온다.
    NEAR_KM, SUSPICIOUS_MIN = 0.5, 15.0

    def __init__(self, base_url: str, client: httpx.Client | None = None) -> None:
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=5)

    def table(self, sources: list[dict], destinations: list[dict]) -> list[list[float]]:
        """sources × destinations 도보 시간(분). 길이 없으면 math.inf. 둘 중 한쪽은 1곳이다(앞·다음 장소)."""
        if len(destinations) > self.CHUNK:
            parts = [self.table(sources, destinations[i:i + self.CHUNK])
                     for i in range(0, len(destinations), self.CHUNK)]
            return [[m for part in parts for m in part[r]] for r in range(len(sources))]
        if len(sources) > self.CHUNK:
            return [row for i in range(0, len(sources), self.CHUNK)
                    for row in self.table(sources[i:i + self.CHUNK], destinations)]
        rows = self._ask(sources, destinations)
        if len(sources) * len(destinations) > 1:
            for i, a in enumerate(sources):
                for j, b in enumerate(destinations):
                    if rows[i][j] > self.SUSPICIOUS_MIN and km(a, b) <= self.NEAR_KM:
                        rows[i][j] = self._ask([a], [b])[0][0]
        return rows

    def _ask(self, sources: list[dict], destinations: list[dict]) -> list[list[float]]:
        points = [*sources, *destinations]
        n = len(sources)
        try:
            body = self._client.get(
                f"{self._base}/table/v1/foot/" + ";".join(f"{p['lon']},{p['lat']}" for p in points),
                params={"sources": ";".join(map(str, range(n))),
                        "destinations": ";".join(map(str, range(n, len(points)))), "annotations": "duration"},
            ).raise_for_status().json()
            return [[math.inf if s is None else s / 60 for s in row] for row in body["durations"]]
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as e:
            raise RoutingError(f"OSRM 도보 시간표 실패: {e}") from e


class KakaoTransitClient:
    URL = "https://dapi.kakao.com/v2/routing/publictraffic"

    def __init__(self, rest_api_key: str, client: httpx.Client | None = None) -> None:
        self._key = rest_api_key
        self._client = client or httpx.Client(timeout=10)

    def route(self, a: LatLon, b: LatLon) -> TransitRoute | None:
        """첫 번째(카카오 추천순) 경로. 대중교통 경로가 없으면 None."""
        params = {"start_x": a[1], "start_y": a[0], "end_x": b[1], "end_y": b[0]}
        try:
            res = self._client.get(self.URL, params=params, headers={"Authorization": f"KakaoAK {self._key}"})
            if res.status_code == 400 and _code(res) == -10:
                raise KakaoQuotaError("카카오 대중교통 무료 쿼터 소진")
            body = res.raise_for_status().json()
        except httpx.HTTPError as e:
            raise RoutingError(f"카카오 대중교통 호출 실패: {e}") from e
        except ValueError as e:
            raise RoutingError(f"카카오 대중교통 응답 형식: {e}") from e
        routes = body.get("routes") or []
        if body.get("status") != "OK" or not routes:
            return None
        try:
            return _parse_route(routes[0])
        except (KeyError, TypeError, ValueError) as e:
            raise RoutingError(f"카카오 대중교통 응답 형식: {e}") from e


def _code(res: httpx.Response) -> int | None:
    try:
        return int(res.json().get("code"))
    except (ValueError, TypeError, AttributeError):
        return None


def _parse_route(route: dict) -> TransitRoute:
    p = route["properties"]
    steps = []
    for s in route.get("steps", []):
        sp = s["properties"]
        steps.append(TransitStep(
            type=sp["type"], seconds=sp["time"], meters=sp["distance"], guidance=sp.get("guidance", ""),
            vehicles=[v["name"] for v in sp.get("vehicles", [])], stops=len(sp.get("stops", [])),
            path=[_round((y, x)) for x, y in s.get("path", {}).get("points", [])],
        ))
    fare = (p.get("fare") or {}).get("value")
    return TransitRoute(p["totalTime"], p["totalDistance"], p.get("transfers", 0), fare, steps)
