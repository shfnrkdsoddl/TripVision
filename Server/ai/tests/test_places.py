"""장소 검색 API 테스트. data/ 없이 돌도록 작은 가짜 데이터를 쓴다."""
import pytest
from fastapi.testclient import TestClient

from ai.main import app, get_places
from ai.place_store import PlaceStore


def place(content_id: str, title: str, type_id: int = 12, **extra) -> dict:
    return {
        "contentid": content_id, "title": title, "content_type_id": type_id, "content_type": "관광지",
        "role": "candidate", "lcls3": "NA020500", "addr": None, "image": None, "lat": 35.1, "lon": 129.0, **extra,
    }


STORE = PlaceStore(
    [
        place("1", "부산 감천문화마을", overview="산복도로 마을"),
        place("2", "감천문화마을"),
        place("3", "감천문화마을 안내센터"),
        place("4", "감천면세점", 38, lcls3="SH040300"),
        place("5", "BEXCO", 14),
        place("6", "감천 코스", 25, role="unused"),
        place("7", "감천 좌표없음", lat=None),
    ],
    {"1": {"indoor": "outdoor"}},
)


@pytest.fixture
def client():
    app.dependency_overrides[get_places] = lambda: STORE
    yield TestClient(app)  # with 문을 쓰지 않아 lifespan(실제 데이터 읽기)은 실행되지 않는다
    app.dependency_overrides.clear()


def ids(res) -> list[str]:
    assert res.status_code == 200, res.text
    return [p["content_id"] for p in res.json()["items"]]


def test_정확히_일치_앞부분_일치_포함_순서이고_면세점은_맨_뒤다(client):
    assert ids(client.get("/places", params={"q": "감천문화마을"})) == ["2", "1", "3"]
    assert ids(client.get("/places", params={"q": "감천"})) == ["2", "1", "3", "4"]
    assert ids(client.get("/places", params={"q": "문화마을"})) == ["2", "1", "3"]


def test_이름_앞의_부산을_떼고도_순위를_비교하지만_이어_쓴_이름은_그대로_둔다():
    store = PlaceStore([place("1", "대학교 거리"), place("2", "부산대학교"), place("3", "부산 대학교")])
    assert [p["contentid"] for p in store.search("대학교")[1]] == ["3", "1", "2"]
    assert {p["contentid"] for p in store.search("부산대학교")[1]} == {"2", "3"}


def test_같은_순위_안에서는_부산을_뗀_이름순이다():
    store = PlaceStore([place("1", "부산 해운대도서관"), place("2", "해운대 가야밀면"), place("3", "해운대해수욕장")])
    assert [p["contentid"] for p in store.search("해운대")[1]] == ["2", "1", "3"]


@pytest.mark.parametrize("q", ["감천 문화마을", " 감천문화 마을 "])
def test_공백을_무시한다(client, q):
    assert ids(client.get("/places", params={"q": q})) == ["2", "1", "3"]


def test_대소문자를_무시한다(client):
    assert ids(client.get("/places", params={"q": "bexco"})) == ["5"]


def test_여행코스와_좌표_없는_장소는_나오지_않는다(client):
    res = client.get("/places")
    assert res.json()["total"] == 5
    assert not {"6", "7"} & set(ids(res))
    assert client.get("/places/6").status_code == 404


def test_유형으로_거른다(client):
    assert ids(client.get("/places", params={"type": 14})) == ["5"]


def test_페이지를_나눠도_빠지거나_겹치지_않는다(client):
    pages = [client.get("/places", params={"limit": 2, "offset": o}) for o in (0, 2, 4, 6)]
    assert [p.json()["total"] for p in pages] == [5] * 4
    assert [i for p in pages for i in ids(p)] == ids(client.get("/places"))


def test_결과가_없으면_빈_목록이다(client):
    assert client.get("/places", params={"q": "없는곳"}).json() == {"total": 0, "items": []}


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 51}, {"offset": -1}, {"type": 25}, {"type": "x"}, {"q": "가" * 51}])
def test_잘못된_값은_422다(client, params):
    assert client.get("/places", params=params).status_code == 422


def test_상세는_설명글과_실내_여부를_준다(client):
    body = client.get("/places/1").json()
    assert (body["overview"], body["indoor"]) == ("산복도로 마을", "outdoor")


def test_설명글과_실내_판단이_없으면_null이다(client):
    body = client.get("/places/2").json()
    assert (body["overview"], body["indoor"]) == (None, None)


def test_없는_장소는_404다(client):
    assert client.get("/places/999").status_code == 404


def test_데이터_파일이_없으면_받는_방법을_알린다(tmp_path):
    with pytest.raises(RuntimeError, match="collect_places"):
        PlaceStore.load(tmp_path / "none.json")
