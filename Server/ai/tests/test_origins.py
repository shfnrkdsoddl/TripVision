"""출발지·도착지 후보 검색(GET /origins)과 숙소 수집의 정리 규칙 테스트. 네트워크·data/ 없이 돈다."""
import pytest
from fastapi.testclient import TestClient

from ai.collect_lodgings import display_name, merge, name_key
from ai.main import app, get_origins
from ai.origin_store import HUBS, OriginStore


def lodging(i: str, name: str, lat: float = 35.11, lon: float = 129.04, category: str = "일반호텔") -> dict:
    return {"id": f"lodging:{i}", "name": name, "kind": "lodging", "category": category, "addr": None, "lat": lat, "lon": lon}


STORE = OriginStore([
    lodging("1", "토요코인 부산역Ⅰ"),
    lodging("2", "부산역 게스트하우스"),
    lodging("3", "신라스테이 해운대", 35.16, 129.16),
])


@pytest.fixture
def client():
    app.dependency_overrides[get_origins] = lambda: STORE
    yield TestClient(app)
    app.dependency_overrides.clear()


def ids(res) -> list[str]:
    assert res.status_code == 200, res.text
    return [o["id"] for o in res.json()["items"]]


def test_빈_검색어면_교통_거점만(client):
    res = client.get("/origins")
    assert ids(res) == [h["id"] for h in HUBS]
    assert all(o["kind"] == "hub" for o in res.json()["items"])


def test_거점이_숙소보다_앞에_온다(client):
    assert ids(client.get("/origins", params={"q": "부산역"})) == ["hub:busan_station", "lodging:2", "lodging:1"]


def test_공백과_대소문자를_무시한다(client):
    assert ids(client.get("/origins", params={"q": "신라 스테이"})) == ["lodging:3"]


def test_페이지를_나눈다(client):
    res = client.get("/origins", params={"q": "부산", "limit": 2, "offset": 1})
    assert res.json()["total"] >= 3 and len(ids(res)) == 2


def test_없는_데이터_파일이면_거점만(tmp_path):
    store = OriginStore.load(tmp_path / "none.json")
    assert store.search("토요코인") == (0, []) and store.get("hub:gimhae_airport") is not None


# ---- 수집 정리 규칙 ----

def test_법인_표기를_뗀다():
    assert display_name("(주)호텔롯데 시그니엘 부산") == "호텔롯데 시그니엘 부산"
    assert display_name("㈜파라다이스호텔부산") == "파라다이스호텔부산"
    assert name_key("토요코인 부산역 1") == name_key("토요코인부산역 1")
    assert name_key("토요코인 부산 해운대-Ⅱ") == name_key("토요코인 부산 해운대Ⅱ")


def test_같은_이름이_150m_안이면_하나로_합친다():
    a = lodging("a", "토요코인 부산역1")
    b = lodging("b", "토요코인부산역1", lat=35.1103)          # 약 33m
    c = lodging("c", "토요코인 부산역1", lat=35.12)           # 약 1km: 다른 지점
    d = lodging("d", "아바니 센트럴 부산")
    e = lodging("e", "토요코인 부산역Ⅰ")                     # 로마 숫자
    assert [o["id"] for o in merge([a, b, c, d, e])] == ["lodging:a", "lodging:c", "lodging:d"]


def test_가까운_곳에서_한_이름이_다른_이름에_들어_있으면_같은_숙소():
    a = lodging("a", "신라스테이 해운대", 35.16, 129.16)
    b = lodging("b", "신라스테이 해운대호텔", 35.1601, 129.16)   # 약 11m
    far = lodging("f", "신라스테이 해운대호텔", 35.20, 129.16)  # 약 4km
    assert [o["id"] for o in merge([a, b, far])] == ["lodging:a", "lodging:f"]
