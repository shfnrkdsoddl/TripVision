"""앱 키(X-App-Key)와 POST /recommend 호출 제한 테스트. 데이터·네트워크 없이 돈다."""
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from ai.collect_places import KST
from ai.config import settings
from ai.guard import APP_KEY_HEADER, RateLimiter, get_recommend_limiter
from ai.main import app, get_places, get_recommender
from ai.place_store import PlaceStore

KEY = "test-app-key"
# 빈 저장소: 키 검사만 보려는 것이라 장소는 필요 없다
EMPTY = PlaceStore([], {})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "app_api_key", KEY)
    app.dependency_overrides[get_places] = lambda: EMPTY
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---- 앱 키 ----

@pytest.mark.parametrize("headers", [{}, {APP_KEY_HEADER: "wrong"}, {APP_KEY_HEADER: ""}])
def test_키가_없거나_틀리면_401(client, headers):
    assert client.get("/places", headers=headers).status_code == 401


def test_맞는_키면_통과(client):
    assert client.get("/places", headers={APP_KEY_HEADER: KEY}).status_code == 200


@pytest.mark.parametrize("method, path", [
    ("get", "/places/1"), ("post", "/recommend"), ("post", "/feedback"), ("post", "/weather/rain"),
])
def test_앱이_쓰는_API는_모두_키를_검사한다(client, method, path):
    assert getattr(client, method)(path).status_code == 401   # 본문 검사(422)보다 먼저 막는다


def test_health는_키_없이_열려_있다(client):
    assert client.get("/health").status_code == 200        # 서버 상태 확인용 (배포 후 점검)


def test_키를_설정하지_않으면_검사하지_않는다(client, monkeypatch):
    monkeypatch.setattr(settings, "app_api_key", "")      # 로컬 개발
    assert client.get("/places").status_code == 200


# ---- 호출 제한 ----

class Clock:
    def __init__(self, t: datetime) -> None:
        self.now = t.timestamp()

    def __call__(self) -> float:
        return self.now


def test_같은_IP는_1분에_N번까지():
    clock = Clock(datetime(2026, 12, 11, 14, 0, 10, tzinfo=KST))
    limiter = RateLimiter(per_minute=2, per_day=100, clock=clock)
    limiter.check("1.1.1.1")
    limiter.check("1.1.1.1")
    with pytest.raises(HTTPException) as e:
        limiter.check("1.1.1.1")
    assert e.value.status_code == 429 and e.value.headers["Retry-After"] == "50"
    limiter.check("2.2.2.2")                  # 다른 IP는 따로 센다
    clock.now += 60                           # 다음 1분 창
    limiter.check("1.1.1.1")


def test_서버_전체로_하루_M번까지_한국_날짜로_센다():
    clock = Clock(datetime(2026, 12, 11, 23, 59, 0, tzinfo=KST))
    limiter = RateLimiter(per_minute=100, per_day=2, clock=clock)
    limiter.check("1.1.1.1")
    limiter.check("2.2.2.2")
    with pytest.raises(HTTPException) as e:
        limiter.check("3.3.3.3")
    assert e.value.status_code == 429 and e.value.headers["Retry-After"] == "60"   # 자정까지
    clock.now += 60                           # 한국 날짜가 바뀌면 다시 센다
    limiter.check("3.3.3.3")


def test_한도를_넘은_요청은_세지_않는다():
    clock = Clock(datetime(2026, 12, 11, 14, 0, 0, tzinfo=KST))
    limiter = RateLimiter(per_minute=1, per_day=2, clock=clock)
    limiter.check("1.1.1.1")
    for _ in range(3):
        with pytest.raises(HTTPException):
            limiter.check("1.1.1.1")          # 분당 한도로 막힌 요청이 하루 한도를 쓰지 않는다
    limiter.check("2.2.2.2")


def test_추천은_키_다음에_호출_제한을_건다(client):
    app.dependency_overrides[get_recommend_limiter] = lambda: RateLimiter(per_minute=0, per_day=100)
    app.dependency_overrides[get_recommender] = lambda: None
    headers = {APP_KEY_HEADER: KEY}
    assert client.post("/recommend", json={}).status_code == 401              # 키가 없으면 횟수를 쓰기 전에 막는다
    assert client.post("/recommend", json={}, headers=headers).status_code == 429
