"""모든 테스트에 공통으로 거는 설정."""
import pytest

from ai.config import settings
from ai.guard import RateLimiter, get_recommend_limiter
from ai.main import app


@pytest.fixture(autouse=True)
def no_guard(monkeypatch):
    """기능 테스트는 앱 키·호출 제한과 상관없이 돈다. 둘은 test_guard.py에서 따로 확인한다.

    - 앱 키: .env에 APP_API_KEY가 있어도 테스트 결과가 바뀌지 않게 비운다
    - 호출 제한: 서버 전체가 공유하는 카운터라 테스트끼리 횟수가 쌓이지 않게 테스트마다 넉넉한 새 것을 쓴다
    """
    monkeypatch.setattr(settings, "app_api_key", "")
    app.dependency_overrides[get_recommend_limiter] = lambda: RateLimiter(per_minute=1000, per_day=1000)
    yield
    app.dependency_overrides.pop(get_recommend_limiter, None)
