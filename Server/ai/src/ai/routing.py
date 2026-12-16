"""구간 이동 계산에 쓰는 외부 엔진 클라이언트: OSRM(도보)과 카카오맵 대중교통. (12-13 결정 1·2)

- 좌표는 모두 (위도, 경도) 순서로 주고받는다. OSRM·카카오는 (경도, 위도) 순서라 여기서만 뒤집는다.
- OSRM은 우리 서버의 컨테이너(부산 영역, 걷는 속도 4km/h)라 호출 제한이 없고 수 ms에 답한다.
- 카카오는 하루 무료 1,000건이다. 캐시·하루 상한은 이 모듈 밖(route_service)에서 다룬다.
"""
from dataclasses import dataclass, field

import httpx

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
