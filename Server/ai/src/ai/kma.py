"""기상청 단기예보(VilageFcstInfoService_2.0/getVilageFcst) 클라이언트.

- 위경도 → 기상청 격자(nx, ny) 변환: 기상청이 공개한 람베르트 정각원추도법(LCC) 계산식.
- 장소 방문 시각의 예보로 '비 예보'인지 판단: 강수형태(PTY)가 비·비/눈·눈·소나기이거나
  강수확률(POP)이 기준값(기본 70%) 이상. (2021 원본과 같은 기준)
- 같은 응답의 기온(TMP)도 함께 읽는다. 폭염·한파 판단은 weather_service가 한다 (12-08).

실행해 보기 (Server/ai 에서):
    uv run python -m ai.kma             # 부산 시청 기준 앞으로의 비 예보 시각 출력
"""
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import httpx

URL = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"

# 강수형태(PTY) 코드 (단기예보): 0 없음, 1 비, 2 비/눈, 3 눈, 4 소나기
PTY_NAMES = {0: "없음", 1: "비", 2: "비/눈", 3: "눈", 4: "소나기"}
RAIN_PTY = {1, 2, 3, 4}
SNOW_PTY = {2, 3}   # 비/눈, 눈 → 경고에서는 '눈'으로 구분한다

# 단기예보 발표 시각. 발표 후 약 10분 뒤부터 조회된다.
BASE_HOURS = (2, 5, 8, 11, 14, 17, 20, 23)
AVAILABLE_AFTER_MIN = 10


def to_grid(lat: float, lon: float) -> tuple[int, int]:
    """위경도를 기상청 동네예보 격자 좌표로 바꾼다. (기상청 공개 변환식)"""
    re = 6371.00877 / 5.0  # 지구 반경(km) / 격자 간격(km)
    slat1, slat2 = math.radians(30.0), math.radians(60.0)  # 표준위도
    olon, olat = math.radians(126.0), math.radians(38.0)  # 기준점 경도·위도
    xo, yo = 43, 136  # 기준점의 격자 좌표

    sn = math.log(math.cos(slat1) / math.cos(slat2)) / math.log(
        math.tan(math.pi / 4 + slat2 / 2) / math.tan(math.pi / 4 + slat1 / 2)
    )
    sf = math.tan(math.pi / 4 + slat1 / 2) ** sn * math.cos(slat1) / sn
    ro = re * sf / math.tan(math.pi / 4 + olat / 2) ** sn

    ra = re * sf / math.tan(math.pi / 4 + math.radians(lat) / 2) ** sn
    theta = math.radians(lon) - olon
    if theta > math.pi:
        theta -= 2 * math.pi
    if theta < -math.pi:
        theta += 2 * math.pi
    theta *= sn

    nx = math.floor(ra * math.sin(theta) + xo + 0.5)
    ny = math.floor(ro - ra * math.cos(theta) + yo + 0.5)
    return nx, ny


def latest_base(now: datetime) -> tuple[str, str]:
    """지금 조회할 수 있는 가장 최근 발표의 (base_date, base_time)을 돌려준다."""
    t = now - timedelta(minutes=AVAILABLE_AFTER_MIN)
    for hour in reversed(BASE_HOURS):
        if t.hour >= hour:
            return t.strftime("%Y%m%d"), f"{hour:02d}00"
    # 02시 발표 전(00:00~02:10)이면 전날 23시 발표
    return (t - timedelta(days=1)).strftime("%Y%m%d"), "2300"


@dataclass
class RainCheck:
    when: datetime  # 확인한 예보 시각 (정시)
    is_rain: bool
    pty: int | None
    pop: int | None
    tmp: float | None = None   # 기온(°C). 1시간 기온 TMP

    def describe(self) -> str:
        pty = PTY_NAMES.get(self.pty, "?") if self.pty is not None else "-"
        return f"{self.when:%m-%d %H시} 강수형태 {pty}, 강수확률 {self.pop if self.pop is not None else '-'}%"


class KmaError(Exception):
    pass


class Forecast:
    """한 격자의 시각별 예보. {예보 시각: {항목: 값}}"""

    def __init__(self, by_time: dict[datetime, dict[str, str]], base: tuple[str, str]) -> None:
        self.by_time = by_time
        self.base = base

    def rain_at(self, when: datetime, pop_threshold: int = 70) -> RainCheck | None:
        """방문 시각이 속한 정시의 예보로 비 예보를 판단한다. 예보 범위 밖이면 None.

        오늘~모레는 1시간 간격이지만 글피부터는 3시간 간격(00, 03, ..., 21시)이다.
        정시 예보가 없으면 그 시각을 포함하는 구간의 예보(최대 2시간 전)를 쓴다.
        """
        hour = when.replace(minute=0, second=0, microsecond=0)
        for back in range(3):
            items = self.by_time.get(hour - timedelta(hours=back))
            if items is not None:
                hour -= timedelta(hours=back)
                break
        else:
            return None
        pty = int(items["PTY"]) if "PTY" in items else None
        pop = int(items["POP"]) if "POP" in items else None
        tmp = float(items["TMP"]) if "TMP" in items else None
        is_rain = (pty in RAIN_PTY) or (pop is not None and pop >= pop_threshold)
        return RainCheck(hour, is_rain, pty, pop, tmp)


class KmaClient:
    def __init__(self, service_key: str, client: httpx.Client | None = None) -> None:
        if not service_key:
            raise ValueError("KMA_API_KEY가 비어 있다. Server/ai/.env를 확인한다.")
        self._key = service_key
        self._client = client or httpx.Client(timeout=15)

    def forecast(self, nx: int, ny: int, now: datetime | None = None) -> Forecast:
        """격자 하나의 단기예보 전체(약 3일)를 받는다."""
        base_date, base_time = latest_base(now or datetime.now())
        params: dict[str, Any] = {
            "serviceKey": self._key,
            "dataType": "JSON",
            "numOfRows": 1500,  # 3일 × 시간당 약 12항목: 한 번에 다 받는다
            "pageNo": 1,
            "base_date": base_date,
            "base_time": base_time,
            "nx": nx,
            "ny": ny,
        }
        try:
            resp = self._client.get(URL, params=params)
            resp.raise_for_status()
            data = resp.json()
        except (httpx.HTTPError, ValueError) as e:
            # 오류 메시지의 URL에 키가 들어 있으므로 키를 가린다.
            raise KmaError(f"단기예보 요청 실패: {str(e).replace(self._key, '<KEY>')}") from None

        header = data.get("response", {}).get("header", {})
        if header.get("resultCode") != "00":
            raise KmaError(f"단기예보: {header.get('resultCode')} {header.get('resultMsg')}")

        by_time: dict[datetime, dict[str, str]] = {}
        for it in data["response"]["body"]["items"]["item"]:
            when = datetime.strptime(it["fcstDate"] + it["fcstTime"], "%Y%m%d%H%M")
            by_time.setdefault(when, {})[it["category"]] = it["fcstValue"]
        return Forecast(by_time, (base_date, base_time))


if __name__ == "__main__":
    from ai.config import settings

    lat, lon = 35.1796, 129.0756  # 부산광역시청
    nx, ny = to_grid(lat, lon)
    fc = KmaClient(settings.kma_api_key).forecast(nx, ny)
    times = sorted(fc.by_time)
    print(f"부산 시청 격자 ({nx}, {ny}), 발표 {fc.base[0]} {fc.base[1]}, 예보 {times[0]:%m-%d %H시} ~ {times[-1]:%m-%d %H시} ({len(times)}개 시각)")
    rainy = [c for t in times if (c := fc.rain_at(t, settings.rain_pop_threshold)) and c.is_rain]
    print(f"비 예보 시각 {len(rainy)}개 (기준: 강수형태 또는 강수확률 {settings.rain_pop_threshold}% 이상)")
    for c in rainy[:10]:
        print("  ", c.describe())
