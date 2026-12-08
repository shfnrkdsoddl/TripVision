"""경로 장소별 날씨 경고 확인: 비·눈·폭염·한파. (POST /weather/rain)

- 언제 확인할지는 앱(WorkManager)이, 비가 오는지는 서버가 정한다 (12-05 결정).
  기상청 키가 APK에 들어가지 않고, 격자 변환·예보 처리(kma.py)를 한 곳에서 쓴다.
- 서버는 경로를 저장하지 않는다. 요청마다 받은 장소만 확인한다.
- 같은 격자(약 5km)에 있는 장소는 기상청을 한 번만 부른다.
- 경고 조건 (2021 원본과 같은 기준, 12-08 확장): 비(비·소나기 또는 강수확률 기준 이상), 눈(눈·비/눈),
  폭염(기온 32°C 이상), 한파(-5°C 이하). 주소와 `rain` 필드는 앞선 앱이 깨지지 않게 그대로 둔다.
"""
from dataclasses import dataclass
from datetime import datetime

from ai.collect_places import KST
from ai.kma import PTY_NAMES, SNOW_PTY, KmaClient, RainCheck, to_grid
from ai.place_store import PlaceStore
from ai.recommend_service import RequestError, StopInput


@dataclass
class WeatherChecker:
    kma: KmaClient
    store: PlaceStore
    pop_threshold: int = 70
    heat_threshold: float = 32
    cold_threshold: float = -5

    def alerts(self, check: RainCheck | None) -> list[str]:
        """방문 시각 예보의 경고 목록. 비와 눈은 겹치지 않게 나눈다(강수형태가 눈이면 눈만)."""
        if check is None:
            return []
        out = []
        if check.pty in SNOW_PTY:
            out.append("snow")
        elif check.is_rain:
            out.append("rain")
        if check.tmp is not None and check.tmp >= self.heat_threshold:
            out.append("heat")
        if check.tmp is not None and check.tmp <= self.cold_threshold:
            out.append("cold")
        return out

    def check(self, stops: list[StopInput], now: datetime | None = None) -> dict:
        # 서버가 어느 시간대에서 돌든 한국 시각 기준으로 최근 발표를 고른다
        now = now or datetime.now(KST).replace(tzinfo=None)
        grids: dict[str, tuple[int, int]] = {}
        for s in stops:
            p = self.store.get(s.content_id)
            if p is None:
                raise RequestError(f"content_id={s.content_id}는 장소 데이터에 없다")
            grids[s.content_id] = to_grid(p["lat"], p["lon"])

        forecasts = {g: self.kma.forecast(*g, now=now) for g in sorted(set(grids.values()))}
        results, base = [], None
        for s in stops:
            fc = forecasts[grids[s.content_id]]
            base = fc.base
            check = fc.rain_at(s.visit_at, self.pop_threshold)
            results.append({
                "stop_id": s.stop_id,
                # 실내 장소는 비가 와도 문제가 아니다. 앱이 경고(배너)를 야외·혼합 장소에만 띄우도록 함께 준다
                "indoor": self.store.indoor(s.content_id),
                "forecast_available": check is not None,   # 단기예보는 약 3일 뒤까지만 있다
                "rain": bool(check and check.is_rain),
                "pty": PTY_NAMES.get(check.pty) if check and check.pty is not None else None,
                "pop": check.pop if check else None,
                "tmp": check.tmp if check else None,
                "alerts": self.alerts(check),
            })
        base_time = datetime.strptime("".join(base), "%Y%m%d%H%M") if base else None
        return {"base_time": base_time, "pop_threshold": self.pop_threshold,
                "heat_threshold": self.heat_threshold, "cold_threshold": self.cold_threshold, "stops": results}
