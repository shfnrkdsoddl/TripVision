"""공개 주소에 올렸을 때 서버를 지키는 장치: 앱 전용 키 확인과 추천 호출 제한.

- 앱 키(X-App-Key): 앱과 서버만 아는 값을 헤더로 받는다. 주소만 알아낸 사람이 API를 부르지 못하게 하는 1차 장치다.
  APK를 뜯으면 꺼낼 수 있는 값이라 완전한 보안은 아니다. 그래서 비용이 드는 /recommend에는 호출 제한을 함께 건다.
- 호출 제한: /recommend는 내 OpenAI 키로 과금된다. 같은 곳(IP)에서 1분에 N번, 서버 전체로 하루 M번까지만 받는다.
  하루 한도는 키가 새어 나가도 하루 비용의 상한이 된다 (OpenAI 월 사용 한도 $10과 함께 두 겹).
- 저장은 메모리에 한다. 서버가 하나(워커 1개)라 충분하고, 재시작하면 카운터가 처음부터 다시 센다.
"""
import hmac
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime

from fastapi import Depends, Header, HTTPException, Request

from ai.collect_places import KST
from ai.config import settings

APP_KEY_HEADER = "X-App-Key"


def require_app_key(x_app_key: str | None = Header(default=None, alias=APP_KEY_HEADER)) -> None:
    """설정한 앱 키와 헤더가 같을 때만 통과시킨다. 키를 설정하지 않았으면(로컬 개발) 검사하지 않는다."""
    expected = settings.app_api_key
    if not expected:
        return
    # 비교 시간이 맞은 글자 수에 따라 달라지지 않게 compare_digest로 비교한다 (한 글자씩 맞혀 보는 공격 방지)
    if x_app_key is None or not hmac.compare_digest(x_app_key.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="앱 키가 없거나 틀렸다")


class RateLimiter:
    """고정 창(fixed window) 방식 호출 제한. 1분 창은 IP별, 하루 창(한국 날짜)은 서버 전체로 센다."""

    def __init__(self, per_minute: int, per_day: int,
                 clock: Callable[[], float] = time.time, label: str = "추천") -> None:
        self.label = label
        self.per_minute = per_minute
        self.per_day = per_day
        self.clock = clock
        self._minute: dict[tuple[str, int], int] = defaultdict(int)
        self._day: dict[str, int] = defaultdict(int)

    def check(self, client: str) -> None:
        """한도 안이면 한 번을 세고 통과, 넘으면 429. 넘은 요청은 세지 않는다."""
        now = self.clock()
        minute = int(now // 60)
        day = datetime.fromtimestamp(now, KST).date().isoformat()
        if self._day[day] >= self.per_day:
            raise HTTPException(status_code=429, detail=f"오늘 {self.label} 한도를 다 썼다. 내일 다시 시도한다",
                                headers={"Retry-After": str(self._seconds_to_midnight(now))})
        if self._minute[(client, minute)] >= self.per_minute:
            raise HTTPException(status_code=429, detail=f"{self.label} 요청이 너무 잦다. 잠시 뒤 다시 시도한다",
                                headers={"Retry-After": str(60 - int(now) % 60)})
        self._minute[(client, minute)] += 1
        self._day[day] += 1
        # 지난 창의 카운터는 버린다 (메모리가 계속 늘지 않게)
        for key in [k for k in self._minute if k[1] < minute]:
            del self._minute[key]
        for key in [k for k in self._day if k != day]:
            del self._day[key]

    def _seconds_to_midnight(self, now: float) -> int:
        t = datetime.fromtimestamp(now, KST)
        return (23 - t.hour) * 3600 + (59 - t.minute) * 60 + (60 - t.second)


recommend_limiter = RateLimiter(settings.recommend_per_minute, settings.recommend_per_day)


def get_recommend_limiter() -> RateLimiter:
    return recommend_limiter


def client_ip(request: Request) -> str:
    """요청 보낸 곳. 리버스 프록시(Caddy) 뒤에서는 uvicorn --proxy-headers가 원래 IP로 바꿔 준다."""
    return request.client.host if request.client else "unknown"


def limit_recommend(request: Request, limiter: RateLimiter = Depends(get_recommend_limiter)) -> None:
    limiter.check(client_ip(request))


# POST /route/legs: LLM 비용은 없지만 카카오 쿼터와 서버 부담이 있어 추천보다 느슨하게 막는다
route_limiter = RateLimiter(settings.route_per_minute, settings.route_per_day, label="이동 계산")


def get_route_limiter() -> RateLimiter:
    return route_limiter


def limit_route(request: Request, limiter: RateLimiter = Depends(get_route_limiter)) -> None:
    limiter.check(client_ip(request))
