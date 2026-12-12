"""POST /recommend, POST /feedback, POST /weather/rain 테스트. 가짜 LLM·가짜 기상청·메모리 DB로 네트워크·data/ 없이 돈다."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from ai.kma import Forecast, to_grid
from ai.llm import LlmError, Usage
from ai.feedback_store import SqliteFeedbackStore
from ai.main import app, get_feedback, get_recommender, get_weather
from ai.place_store import PlaceStore
from ai.recommend_service import Recommender
from ai.weather_service import WeatherChecker


def place(cid: str, title: str, lat: float, lon: float = 129.0, type_id: int = 12) -> dict:
    return {"contentid": cid, "title": title, "content_type_id": type_id, "content_type": "관광지",
            "role": "candidate", "lcls3": "VE0101", "addr": None, "image": None,
            "lat": lat, "lon": lon, "overview": f"{title} 설명"}


# 위도 0.01도 ≈ 1.1km
STORE = PlaceStore(
    [
        place("start", "해수욕장", 35.08),
        place("rain", "폭포", 35.10),
        place("end", "시장", 35.12),
        place("museum", "박물관", 35.11, type_id=14),
        place("gallery", "미술관", 35.105, type_id=14),
        place("park", "야외 공원", 35.10),
        place("far", "먼 전시관", 35.30, type_id=14),
    ],
    {"museum": {"indoor": "indoor"}, "gallery": {"indoor": "mixed"}, "park": {"indoor": "outdoor"},
     "far": {"indoor": "indoor"}, "rain": {"indoor": "outdoor"}},
)

ROUTE = [
    {"stop_id": 11, "content_id": "start", "visit_at": "2026-12-06T10:00"},
    {"stop_id": 12, "content_id": "rain", "visit_at": "2026-12-06T13:00"},
    {"stop_id": 13, "content_id": "end", "visit_at": "2026-12-06T16:00"},
]


class FakeLlm:
    def __init__(self, answers: list[list[dict]] | None = None, fail: bool = False) -> None:
        self.answers = answers or []
        self.fail = fail
        self.prompts: list[str] = []

    def structured(self, model, system, user, schema_name, schema):
        if self.fail:
            raise LlmError("HTTP 500")
        self.prompts.append(user)
        return {"recommendations": self.answers[len(self.prompts) - 1]}, Usage(model, 1000, 0, 100, 0, 0.1)


class FakeKma:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int]] = []

    def forecast(self, nx, ny, now=None):
        self.calls.append((nx, ny))
        by_time = {
            datetime(2026, 12, 6, 10): {"PTY": "0", "POP": "20", "TMP": "32"},    # 기온이 기준(32)과 같으면 폭염
            datetime(2026, 12, 6, 13): {"PTY": "1", "POP": "80", "TMP": "12"},
            datetime(2026, 12, 6, 16): {"PTY": "0", "POP": "70", "TMP": "-5"},    # 강수확률 70 = 기준, 기온 -5 = 한파 기준
            datetime(2026, 12, 6, 19): {"PTY": "2", "POP": "90", "TMP": "0"},     # 비/눈 → 눈으로 구분
        }
        return Forecast(by_time, ("20261205", "1400"))


@pytest.fixture
def store():
    return SqliteFeedbackStore(":memory:")   # 테스트마다 새 메모리 DB


@pytest.fixture
def client(store):
    app.dependency_overrides[get_feedback] = lambda: store
    yield TestClient(app)   # with 문을 쓰지 않아 lifespan(실제 데이터·키·DB 파일)은 실행되지 않는다
    app.dependency_overrides.clear()


def use_llm(llm: FakeLlm) -> FakeLlm:
    app.dependency_overrides[get_recommender] = lambda: Recommender(llm, STORE, {})
    return llm


def rec(cid: str) -> dict:
    return {"id": cid, "title": cid, "reason": "비슷한 볼거리"}


# ---- /recommend ----

def test_추천은_거른_후보에서_고르고_거리와_우회_거리를_붙인다(client):
    llm = use_llm(FakeLlm([[rec("museum"), rec("gallery")]]))
    res = client.post("/recommend", json={"stops": ROUTE, "rain_stop_id": 12})
    assert res.status_code == 200, res.text
    body = res.json()
    assert [a["content_id"] for a in body["alternatives"]] == ["museum", "gallery"]
    museum = body["alternatives"][0]
    assert museum["indoor"] == "indoor" and museum["reason"] == "비슷한 볼거리"
    assert "addr" in museum and "image" in museum                  # 앱이 장소를 바꿀 때 필요
    assert museum["km"] == pytest.approx(1.11, abs=0.02)
    assert museum["detour_km"] == pytest.approx(0.0, abs=0.02)   # 해수욕장 → 박물관 → 시장: 같은 직선 위
    assert body["meta"]["candidates"] == 2                         # 야외·먼 곳·경로 장소 제외
    assert body["meta"]["attempts"] == 1
    assert "id=museum" in llm.prompts[0] and "id=park" not in llm.prompts[0]


def test_검증에_실패하면_재시도하고_통과한_것만_돌려준다(client):
    use_llm(FakeLlm([[rec("park"), rec("museum")]] * 3))           # 야외 공원은 후보 목록에 없다
    body = client.post("/recommend", json={"stops": ROUTE, "rain_stop_id": 12}).json()
    assert [a["content_id"] for a in body["alternatives"]] == ["museum"]
    assert body["meta"]["attempts"] == 3
    t = body["meta"]["timing_ms"]                                  # 시도마다 select·verify 시간이 하나씩
    assert len(t["select"]) == len(t["verify"]) == 3
    assert t["server"] >= t["recommend"] >= t["graph"] >= t["prepare"] + sum(t["select"]) + sum(t["verify"]) - 1


def test_방문_시각순으로_정렬해_앞뒤_장소를_정한다(client):
    llm = use_llm(FakeLlm([[rec("museum"), rec("gallery")]]))
    shuffled = [ROUTE[2], ROUTE[0], ROUTE[1]]
    assert client.post("/recommend", json={"stops": shuffled, "rain_stop_id": 12}).status_code == 200
    assert llm.prompts[0].index("해수욕장") < llm.prompts[0].index("폭포") < llm.prompts[0].index("시장")


@pytest.mark.parametrize("body", [
    {"stops": ROUTE, "rain_stop_id": 99},                                                      # 경로에 없는 장소
    {"stops": [*ROUTE[:2], {**ROUTE[2], "content_id": "nope"}], "rain_stop_id": 12},           # 데이터에 없는 장소
    {"stops": [*ROUTE[:2], {**ROUTE[2], "stop_id": 11}], "rain_stop_id": 12},                  # stop_id 중복
    {"stops": [], "rain_stop_id": 12},                                                         # 빈 경로
])
def test_잘못된_요청은_422(client, body):
    llm = use_llm(FakeLlm())
    assert client.post("/recommend", json=body).status_code == 422
    assert llm.prompts == []                                       # LLM을 부르지 않는다


def test_LLM이_실패하면_502(client):
    use_llm(FakeLlm(fail=True))
    assert client.post("/recommend", json={"stops": ROUTE, "rain_stop_id": 12}).status_code == 502


def test_앱용_키가_없으면_503(client):
    app.state.recommender = None   # lifespan이 키가 없을 때 두는 값
    assert client.post("/recommend", json={"stops": ROUTE, "rain_stop_id": 12}).status_code == 503


# ---- /feedback ----

def recommend_once(client) -> dict:
    use_llm(FakeLlm([[rec("museum"), rec("gallery")]]))
    return client.post("/recommend", json={"stops": ROUTE, "rain_stop_id": 12}).json()


def test_추천을_기록하고_id를_돌려준다(client, store):
    body = recommend_once(client)
    row = store._conn.execute("SELECT graph_version, candidates, request, alternatives FROM recommendations "
                              "WHERE id = ?", (body["recommendation_id"],)).fetchone()
    assert row[0] == body["meta"]["graph_version"] and row[1] == 2
    assert '"rain_stop_id": 12' in row[2] and "museum" in row[3]


def test_수락과_거절을_기록한다(client, store):
    accepted, rejected = recommend_once(client), recommend_once(client)
    assert client.post("/feedback", json={"recommendation_id": accepted["recommendation_id"],
                                          "action": "accept", "content_id": "gallery"}).status_code == 204
    assert client.post("/feedback", json={"recommendation_id": rejected["recommendation_id"],
                                          "action": "reject"}).status_code == 204
    rows = dict(store._conn.execute("SELECT action, content_id FROM feedback").fetchall())
    assert rows == {"accept": "gallery", "reject": None}


@pytest.mark.parametrize("body, status", [
    ({"action": "accept", "content_id": "park"}, 422),      # 제안하지 않은 장소
    ({"action": "accept"}, 422),                            # 고른 장소 없음
    ({"action": "reject", "content_id": "museum"}, 422),    # 거절에 장소
    ({"action": "maybe"}, 422),                             # 없는 행동
    ({"action": "accept", "content_id": "museum", "reasons": ["too_far"]}, 422),   # 수락에 사유
    ({"action": "reject", "reasons": ["boring"]}, 422),                           # 없는 사유 코드
    ({"action": "reject", "reasons": ["too_far"], "reason_text": "멀다"}, 422),   # other 없이 글
    ({"action": "reject", "reasons": ["other"], "reason_text": "가" * 201}, 422),  # 200자 초과
])
def test_잘못된_피드백은_거절한다(client, body, status):
    rec_id = recommend_once(client)["recommendation_id"]
    assert client.post("/feedback", json={"recommendation_id": rec_id, **body}).status_code == status


def test_없는_추천이면_404_두_번째_피드백은_409(client):
    assert client.post("/feedback", json={"recommendation_id": "nope", "action": "reject"}).status_code == 404
    rec_id = recommend_once(client)["recommendation_id"]
    assert client.post("/feedback", json={"recommendation_id": rec_id, "action": "reject"}).status_code == 204
    assert client.post("/feedback", json={"recommendation_id": rec_id, "action": "reject"}).status_code == 409


# ---- /weather/rain ----

def use_kma() -> FakeKma:
    kma = FakeKma()
    app.dependency_overrides[get_weather] = lambda: WeatherChecker(kma, STORE, pop_threshold=70)
    return kma


def test_장소별_비_예보를_돌려준다(client):
    use_kma()
    res = client.post("/weather/rain", json={"stops": ROUTE})
    assert res.status_code == 200, res.text
    by_id = {s["stop_id"]: s for s in res.json()["stops"]}
    assert by_id[11]["rain"] is False and by_id[11]["pop"] == 20
    assert by_id[12]["rain"] is True and by_id[12]["pty"] == "비"
    assert by_id[12]["indoor"] == "outdoor" and by_id[11]["indoor"] is None
    assert by_id[13]["rain"] is True and by_id[13]["pty"] == "없음"   # 강수확률 70% = 기준
    assert res.json()["base_time"] == "2026-12-05T14:00:00"


def test_예보_범위_밖이면_forecast_available이_false(client):
    use_kma()
    late = [{**ROUTE[0], "visit_at": "2026-12-12T10:00"}]
    s = client.post("/weather/rain", json={"stops": late}).json()["stops"][0]
    assert s["forecast_available"] is False and s["rain"] is False and s["pop"] is None


def test_같은_격자의_장소는_기상청을_한_번만_부른다(client):
    kma = use_kma()
    client.post("/weather/rain", json={"stops": ROUTE})
    expected = {to_grid(p["lat"], p["lon"]) for p in (STORE.get("start"), STORE.get("rain"), STORE.get("end"))}
    assert sorted(kma.calls) == sorted(expected)


def test_시간대가_붙은_시각은_한국_시각으로_바꾼다(client):
    use_kma()
    utc = [{**ROUTE[1], "visit_at": "2026-12-06T04:00:00Z"}]   # = 한국 시각 13:00
    s = client.post("/weather/rain", json={"stops": utc}).json()["stops"][0]
    assert s["rain"] is True and s["pty"] == "비"


def test_기상청_키가_없으면_503(client):
    app.state.weather = None
    assert client.post("/weather/rain", json={"stops": ROUTE}).status_code == 503


def test_거절_사유를_기록한다(client, store):
    ids = [recommend_once(client)["recommendation_id"] for _ in range(3)]
    bodies = [
        {"reasons": ["too_far", "not_similar", "too_far"]},                 # 중복은 한 번만
        {"reasons": ["other"], "reason_text": "  아이와 가기 어려워요  "},    # 앞뒤 공백 제거
        {"reasons": []},                                                    # 건너뜀
    ]
    for rec_id, body in zip(ids, bodies):
        assert client.post("/feedback", json={"recommendation_id": rec_id, "action": "reject",
                                              **body}).status_code == 204
    rows = [store._conn.execute("SELECT reasons, reason_text FROM feedback WHERE recommendation_id = ?",
                                (i,)).fetchone() for i in ids]
    assert rows == [('["too_far", "not_similar"]', None), ('["other"]', "아이와 가기 어려워요"), (None, None)]


def test_예전_DB에_사유_열을_추가한다(tmp_path):
    import sqlite3
    path = tmp_path / "old.sqlite3"
    old = sqlite3.connect(path)   # 1판 스키마: 사유 열 없음, user_version 0
    old.executescript("""
        CREATE TABLE recommendations (id TEXT PRIMARY KEY, created_at TEXT, graph_version INTEGER, model TEXT,
            request TEXT, alternatives TEXT, candidates INTEGER, attempts INTEGER,
            input_tokens INTEGER, output_tokens INTEGER);
        CREATE TABLE feedback (recommendation_id TEXT PRIMARY KEY, action TEXT, content_id TEXT, created_at TEXT);
        INSERT INTO recommendations VALUES ('r1', 't', 2, 'm', '{}', '[]', 1, 1, 0, 0);
        INSERT INTO feedback VALUES ('r1', 'reject', NULL, 't');
    """)
    old.close()
    store = SqliteFeedbackStore(path)
    assert store._conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert store._conn.execute("SELECT action, reasons FROM feedback").fetchall() == [("reject", None)]
    SqliteFeedbackStore(path)     # 다시 열어도 같은 열을 또 추가하지 않는다


def test_비_눈_폭염_한파_경고(client):
    use_kma()
    stops = ROUTE + [{"stop_id": 14, "content_id": "rain", "visit_at": "2026-12-06T19:30"}]
    res = client.post("/weather/rain", json={"stops": stops}).json()
    by_id = {s["stop_id"]: s for s in res["stops"]}
    assert by_id[11]["alerts"] == ["heat"] and by_id[11]["tmp"] == 32
    assert by_id[12]["alerts"] == ["rain"]
    assert by_id[13]["alerts"] == ["rain", "cold"]
    assert by_id[14]["alerts"] == ["snow"] and by_id[14]["rain"] is True    # 앞선 앱용 rain 필드는 그대로
    assert res["heat_threshold"] == 32 and res["cold_threshold"] == -5

