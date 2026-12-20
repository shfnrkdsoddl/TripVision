import json
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from enum import IntEnum
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator

from ai.collect_places import DATA_DIR, KST
from ai.config import settings
from ai.guard import APP_KEY_HEADER, limit_recommend, limit_route, require_app_key
from ai.feedback_store import REASON_TEXT_MAX, FeedbackError, FeedbackStore, RejectReason, SqliteFeedbackStore
from ai.kma import KmaClient, KmaError
from ai.llm import LlmError, OpenAIResponses
from ai.origin_store import OriginStore
from ai.place_store import PlaceStore
from ai import recommend_graph
from ai.recommend_service import Recommender, RequestError, StopInput
from ai import route_service
from ai.route_service import DailyCounter, LegPlanner
from ai.routing import KakaoTransitClient, OsrmClient, OsrmWalkTimes, RoutingError
from ai.transit_cache import TransitCache
from ai.similar import EMB_MODELS, EmbeddingIndex
from ai.weather_service import WeatherChecker

logger = logging.getLogger(__name__)
# uvicorn은 자기 로거만 설정한다. ai.* 로거에 처리기를 달아야 INFO(추천 시간 기록)가 docker logs에 보인다.
_ai_logger = logging.getLogger("ai")
if not _ai_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    _ai_logger.addHandler(_handler)
    _ai_logger.setLevel(logging.INFO)
LCLS_NAMES_FILE = DATA_DIR / "lcls_names.json"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 요청마다 읽지 않고 시작할 때 한 번만 읽는다. 데이터가 없으면 여기서 바로 실패한다.
    app.state.places = PlaceStore.load()
    # 출발지·도착지 후보 (숙소 데이터가 없으면 교통 거점만)
    app.state.origins = OriginStore.load()
    # 구간 이동 계산: OSRM(도보)은 필수, 카카오 키가 없으면 대중교통 없이 도보만 (로컬 개발)
    kakao = KakaoTransitClient(settings.kakao_rest_api_key) if settings.kakao_rest_api_key else None
    if kakao is None:
        logger.warning("KAKAO_REST_API_KEY가 없다. POST /route/legs는 도보만 계산한다.")
    app.state.legs = LegPlanner(app.state.places, app.state.origins, OsrmClient(settings.osrm_url), kakao,
                                TransitCache(settings.transit_cache_path, settings.transit_cache_days),
                                DailyCounter(settings.kakao_transit_per_day), settings.walk_max_minutes)
    # 키가 없으면 해당 API만 503으로 거절하고, 장소 검색은 그대로 동작한다.
    app.state.recommender = None
    if settings.openai_api_key_app:
        names = json.loads(LCLS_NAMES_FILE.read_text(encoding="utf-8")) if LCLS_NAMES_FILE.exists() else {}
        app.state.recommender = Recommender(OpenAIResponses(settings.openai_api_key_app), app.state.places, names,
                                            load_embeddings(), OsrmWalkTimes(settings.osrm_url), app.state.legs,
                                            app.state.origins)
    else:
        logger.warning("OPENAI_API_KEY_APP가 없다. POST /recommend는 503을 돌려준다.")
    app.state.weather = None
    if settings.kma_api_key:
        app.state.weather = WeatherChecker(KmaClient(settings.kma_api_key), app.state.places, settings.rain_pop_threshold,
                                           settings.heat_tmp_threshold, settings.cold_tmp_threshold)
    else:
        logger.warning("KMA_API_KEY가 없다. POST /weather/rain은 503을 돌려준다.")
    app.state.feedback = SqliteFeedbackStore(settings.feedback_db_path)
    if not settings.app_api_key:
        logger.warning("APP_API_KEY가 없다. %s 헤더를 검사하지 않는다 (로컬 개발용, 배포 서버에는 꼭 넣는다).", APP_KEY_HEADER)
    yield


app = FastAPI(title="TripVision AI Server", lifespan=lifespan)


def load_embeddings() -> EmbeddingIndex | None:
    """그래프 3판용 임베딩 파일. 없으면 2판(거른 후보 전부)으로 동작한다. 만들기: uv run python -m ai.embed_places"""
    model = EMB_MODELS[recommend_graph.SHORTLIST_METHOD]
    try:
        return EmbeddingIndex.load(model)
    except FileNotFoundError:
        logger.warning("임베딩 파일(%s)이 없다. 추천 그래프는 2판(후보 전부)으로 동작한다.", model)
        return None


def get_places(request: Request) -> PlaceStore:
    return request.app.state.places


Places = Annotated[PlaceStore, Depends(get_places)]


def get_origins(request: Request) -> OriginStore:
    return request.app.state.origins


Origins = Annotated[OriginStore, Depends(get_origins)]


def get_legs(request: Request) -> LegPlanner:
    return request.app.state.legs


def get_recommender(request: Request) -> Recommender:
    rec = request.app.state.recommender
    if rec is None:
        raise HTTPException(status_code=503, detail="추천 기능이 설정되지 않았다 (OPENAI_API_KEY_APP)")
    return rec


def get_weather(request: Request) -> WeatherChecker:
    w = request.app.state.weather
    if w is None:
        raise HTTPException(status_code=503, detail="날씨 기능이 설정되지 않았다 (KMA_API_KEY)")
    return w


def get_feedback(request: Request) -> FeedbackStore:
    return request.app.state.feedback


Feedback = Annotated[FeedbackStore, Depends(get_feedback)]


class ContentType(IntEnum):
    """TourAPI contentTypeId. 여행코스(25)는 장소가 아니라 뺀다."""

    ATTRACTION = 12
    CULTURE = 14
    FESTIVAL = 15
    LEISURE = 28
    LODGING = 32
    SHOPPING = 38
    RESTAURANT = 39


class PlaceSummary(BaseModel):
    content_id: str
    title: str
    content_type_id: ContentType
    content_type: str
    lat: float
    lon: float
    addr: str | None
    image: str | None


class PlaceDetail(PlaceSummary):
    overview: str | None
    indoor: Literal["indoor", "mixed", "outdoor"] | None


class PlaceSearchResult(BaseModel):
    total: int
    items: list[PlaceSummary]


def _summary(place: dict) -> dict:
    return {
        "content_id": place["contentid"],
        **{k: place[k] for k in ("title", "content_type_id", "content_type", "lat", "lon", "addr", "image")},
    }


@app.get("/health")
def health() -> dict[str, str]:
    """서버가 살아 있는지 확인한다."""
    return {"status": "ok"}


@app.get("/places", dependencies=[Depends(require_app_key)])
def search_places(
    places: Places,
    q: Annotated[str, Query(max_length=50, description="장소 이름. 비우면 전체")] = "",
    type: Annotated[ContentType | None, Query(description="관광 타입. 생략하면 전체")] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PlaceSearchResult:
    """장소를 이름으로 찾는다. 공백과 대소문자는 무시한다."""
    total, found = places.search(q, type, limit, offset)
    return PlaceSearchResult(total=total, items=[PlaceSummary(**_summary(p)) for p in found])


@app.get("/places/{content_id}", responses={404: {"description": "없는 장소"}},
         dependencies=[Depends(require_app_key)])
def get_place(content_id: str, places: Places) -> PlaceDetail:
    """장소 하나를 설명글, 실내 여부와 함께 돌려준다."""
    place = places.get(content_id)
    if place is None:
        raise HTTPException(status_code=404, detail="장소를 찾을 수 없다")
    return PlaceDetail(
        **_summary(place),
        overview=place.get("overview") or None,
        indoor=places.indoor(content_id),
    )


# ---- GET /origins: 출발지·도착지 후보 ----

class Origin(BaseModel):
    id: str = Field(description="hub:… (교통 거점) 또는 lodging:… (숙소, 인허가 관리번호)")
    name: str
    kind: Literal["hub", "lodging"]
    category: str = Field(description="거점 종류(기차역, 공항 등) 또는 숙박 업태(일반호텔, 여관업 등)")
    addr: str | None
    lat: float
    lon: float


class OriginSearchResult(BaseModel):
    total: int
    items: list[Origin]


@app.get("/origins", dependencies=[Depends(require_app_key)])
def search_origins(
    origins: Origins,
    q: Annotated[str, Query(max_length=50, description="이름. 비우면 교통 거점만")] = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OriginSearchResult:
    """하루의 출발지·도착지 후보(역·터미널·공항, 숙소)를 이름으로 찾는다. 거점이 숙소보다 앞에 온다."""
    total, found = origins.search(q, limit, offset)
    return OriginSearchResult(total=total, items=[Origin(**o) for o in found])


# ---- POST /route/legs: 구간 이동 계산 ----

class LegIn(BaseModel):
    from_id: str = Field(description="출발 지점 id: 장소 content_id 또는 /origins의 id(hub:…, lodging:…)")
    to_id: str
    mode: Literal["walk", "transit"] | None = Field(default=None, description="사용자가 고른 수단. 생략하면 자동")


class LegsRequest(BaseModel):
    legs: list[LegIn] = Field(min_length=1, max_length=40)


class TransitStepOut(BaseModel):
    type: str = Field(description="BUS / SUBWAY / WALKING(환승 통로 걷기)")
    minutes: float
    meters: int
    guidance: str
    vehicles: list[str]
    stops: int


class TransitOut(BaseModel):
    minutes: float = Field(description="정류장까지 걷기 포함, 배차 대기 제외")
    meters: int
    transfers: int
    fare: int | None = Field(description="요금(원)")
    steps: list[TransitStepOut]


class WalkOut(BaseModel):
    minutes: float
    meters: int


class LegOut(BaseModel):
    index: int
    from_id: str
    to_id: str
    mode: Literal["walk", "transit"] = Field(description="이 구간에 쓴 수단")
    requested_mode: Literal["walk", "transit"] | None
    minutes: float
    meters: int
    path: list[tuple[float, float]] = Field(description="지도에 그릴 [위도, 경도] 목록")
    walk: WalkOut = Field(description="도보로 갈 때 (항상 계산)")
    transit: TransitOut | None
    transit_status: Literal["used", "not_needed", "slower", "no_route", "unavailable"] = Field(
        description="used: 대중교통을 씀 / not_needed: 대중교통이 필요 없음(도보 15분 이하 또는 사용자가 도보를 고름) / slower: 대중교통이 더 느려 도보 / "
                    "no_route: 대중교통 경로 없음 / unavailable: 지금 받을 수 없음(한도·오류)")
    transit_fetched_at: str | None = Field(description="대중교통 정보를 받은 시각 (캐시면 처음 받은 시각)")
    transit_stale: bool = Field(description="30일이 지난 정보를 새로 받지 못해 그대로 썼다")


class LegsResponse(BaseModel):
    legs: list[LegOut]


@app.post(
    "/route/legs",
    dependencies=[Depends(require_app_key), Depends(limit_route)],
    responses={422: {"description": "없는 장소"}, 502: {"description": "도보 경로 엔진(OSRM) 호출 실패"}},
)
def route_legs(req: LegsRequest, planner: Annotated[LegPlanner, Depends(get_legs)]) -> LegsResponse:
    """구간마다 이동 수단·시간·거리·경로 좌표를 계산한다. 도착 시각은 앱이 계산한다.

    자동이면 도보 15분 이하는 도보, 넘으면 대중교통(카카오, 30일 캐시). 대중교통을 받을 수 없으면 도보로 답한다.
    """
    try:
        legs = planner.plan([route_service.LegRequest(l.from_id, l.to_id, l.mode) for l in req.legs])
    except route_service.RequestError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except RoutingError as e:
        logger.warning("도보 경로 실패: %s", e)
        raise HTTPException(status_code=502, detail="도보 경로 계산에 실패했다") from None
    return LegsResponse(legs=[LegOut(**l) for l in legs])


# ---- 경로 요청 공통 ----

class StopIn(BaseModel):
    stop_id: int = Field(description="앱의 장소 줄 id. 응답에서 어느 장소인지 가리킨다")
    content_id: str
    visit_at: datetime = Field(description="방문 시각 (한국 시각, 예: 2026-12-06T13:00)")

    @field_validator("visit_at")
    @classmethod
    def to_kst_naive(cls, v: datetime) -> datetime:
        """시간대가 붙어 오면 한국 시각으로 바꾸고 시간대를 뗀다. 예보·평가가 모두 한국 시각이다."""
        return v.astimezone(KST).replace(tzinfo=None) if v.tzinfo else v

    def to_input(self) -> StopInput:
        return StopInput(self.stop_id, self.content_id, self.visit_at)


# ---- POST /recommend ----

class RecommendRequest(BaseModel):
    stops: list[StopIn] = Field(min_length=1, max_length=30)
    rain_stop_id: int = Field(description="바꿀 장소(비 예보 등)의 stop_id")
    start_id: str | None = Field(default=None, description="그날 출발지 (/origins의 id). 첫 장소를 바꿀 때 이동 시간에 쓴다")
    end_id: str | None = Field(default=None, description="그날 도착지 (/origins의 id). 마지막 장소를 바꿀 때 쓴다")


class Alternative(BaseModel):
    content_id: str
    title: str
    content_type_id: ContentType
    content_type: str
    lat: float
    lon: float
    addr: str | None
    image: str | None
    indoor: Literal["indoor", "mixed", "outdoor"] | None
    km: float = Field(description="바꿀 장소에서의 직선거리")
    detour_km: float = Field(description="앞뒤 장소를 거칠 때 늘어나는 이동 거리 (직선, 줄면 음수)")
    added_minutes: int | None = Field(
        description="바꾸면 늘어나는 실제 이동 시간(분, 줄면 음수). 도보 15분 이하는 도보, 넘으면 대중교통. "
                    "앞뒤 지점이 없거나 구하지 못하면 null")
    reason: str


class TimingMs(BaseModel):
    """서버 안에서 걸린 시간(ms). 앱이 잰 전체 시간에서 server를 빼면 네트워크·대기 시간이다."""
    prepare: float = Field(description="후보 거르기 + 유사도 상위 15곳 (코드)")
    select: list[float] = Field(description="LLM 선택, 시도마다 하나 (프롬프트 만들기 포함, 대부분 LLM 응답 대기)")
    verify: list[float] = Field(description="존재 검증, 시도마다 하나 (코드)")
    graph: float = Field(description="LangGraph 전체")
    travel: float = Field(description="최종 대체지의 실제 이동 시간 계산 (도보·카카오, 동시에)")
    recommend: float = Field(description="요청 변환 + 그래프 + 응답 조립")
    server: float = Field(description="엔드포인트 전체 (추천 기록 저장 포함, 요청 파싱·키 확인은 제외)")


class RecommendMeta(BaseModel):
    candidates: int = Field(description="거른 뒤 남은 후보 수 (실내·혼합, 5km 이내, 경로에 없음, 도보 우회 +45분 이하)")
    shown: int = Field(description="LLM에 준 후보 수. 그래프 3판은 설명글이 비슷한 상위 15곳")
    attempts: int = Field(description="LLM 선택 시도 횟수 (검증 실패 시 재시도, 최대 3)")
    llm_calls: int
    model: str
    graph_version: int
    input_tokens: int
    output_tokens: int
    timing_ms: TimingMs


class RecommendResponse(BaseModel):
    recommendation_id: str = Field(description="이 추천의 id. 피드백(POST /feedback) 때 보낸다")
    alternatives: list[Alternative] = Field(description="검증을 통과한 대체지. 후보가 없으면 빈 목록")
    meta: RecommendMeta


@app.post(
    "/recommend",
    dependencies=[Depends(require_app_key), Depends(limit_recommend)],
    responses={422: {"description": "없는 장소, 경로에 없는 rain_stop_id"},
               502: {"description": "LLM 호출 실패"}, 503: {"description": "앱용 OpenAI 키 없음"}},
)
def recommend(
    req: RecommendRequest, recommender: Annotated[Recommender, Depends(get_recommender)], feedback: Feedback
) -> RecommendResponse:
    """경로 중 한 장소를 대신할 실내 대체지를 추천한다 (LangGraph: 후보 거르기 → 선택 → 검증 → 재시도).

    평가와 같은 그래프·프롬프트·조건을 쓴다 (docs/eval-design.md "LangGraph 1단계", "2판").
    추천 조건과 결과를 기록하고 recommendation_id를 함께 돌려준다 (대체지가 0곳이어도 기록한다).
    """
    start = time.perf_counter()
    try:
        result = recommender.recommend([s.to_input() for s in req.stops], req.rain_stop_id, req.start_id, req.end_id)
    except RequestError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except LlmError as e:
        logger.warning("추천 LLM 실패: %s", e)
        raise HTTPException(status_code=502, detail="추천 모델 호출에 실패했다") from None
    rec_id = feedback.save_recommendation(req.model_dump(mode="json"), result)
    result["meta"]["timing_ms"]["server"] = round((time.perf_counter() - start) * 1000, 1)
    t = result["meta"]["timing_ms"]
    logger.info("추천 %s: server %.0fms (prepare %.0f, select %s, verify %s, travel %.0f), 시도 %d, 그래프 %d판",
                rec_id[:8], t["server"], t["prepare"], t["select"], t["verify"], t["travel"],
                result["meta"]["attempts"], result["meta"]["graph_version"])
    return RecommendResponse(recommendation_id=rec_id, **result)


# ---- POST /feedback ----

class FeedbackRequest(BaseModel):
    recommendation_id: str
    action: Literal["accept", "reject"] = Field(description="accept: 대체지로 바꿈, reject: 마음에 드는 곳이 없음")
    content_id: str | None = Field(default=None, description="accept일 때 고른 장소. reject면 보내지 않는다")
    reasons: list[RejectReason] | None = Field(
        default=None, description="reject 사유 코드(여러 개 가능, 선택). 건너뛰면 보내지 않는다")
    reason_text: str | None = Field(
        default=None, max_length=REASON_TEXT_MAX, description="기타 사유 글. reasons에 other가 있을 때만")


FEEDBACK_STATUS = {"not_found": 404, "duplicate": 409, "invalid": 422}


@app.post(
    "/feedback",
    dependencies=[Depends(require_app_key)],
    status_code=204,
    responses={404: {"description": "없는 recommendation_id"}, 409: {"description": "이미 피드백을 받은 추천"},
               422: {"description": "제안하지 않은 장소를 수락, reject에 content_id, accept에 사유, other 없이 reason_text"}},
)
def post_feedback(req: FeedbackRequest, feedback: Feedback) -> None:
    """추천에 대한 사용자 반응을 기록한다. 추천 하나에 한 번만 받는다."""
    try:
        feedback.save_feedback(req.recommendation_id, req.action, req.content_id, req.reasons, req.reason_text)
    except FeedbackError as e:
        raise HTTPException(status_code=FEEDBACK_STATUS[e.code], detail=str(e)) from None


# ---- POST /weather/rain ----

class WeatherRequest(BaseModel):
    stops: list[StopIn] = Field(min_length=1, max_length=30)


class StopRain(BaseModel):
    stop_id: int
    indoor: Literal["indoor", "mixed", "outdoor"] | None = Field(
        description="실내 판단. 식당·숙박처럼 판단하지 않은 장소는 null")
    forecast_available: bool = Field(description="방문 시각이 단기예보 범위(약 3일) 안인가")
    rain: bool = Field(description="강수형태가 비·눈이거나 강수확률이 기준 이상")
    pty: str | None = Field(description="강수형태: 없음 / 비 / 비/눈 / 눈 / 소나기")
    pop: int | None = Field(description="강수확률(%)")
    tmp: float | None = Field(description="기온(°C)")
    alerts: list[Literal["rain", "snow", "heat", "cold"]] = Field(
        description="경고: rain 비(비·소나기 또는 강수확률 기준 이상), snow 눈(눈·비/눈), heat 기온 기준 이상, cold 기온 기준 이하. "
                    "실내 여부와 상관없이 준다(실내 장소는 앱이 경고하지 않음)")


class WeatherResponse(BaseModel):
    base_time: datetime | None = Field(description="기상청 예보 발표 시각")
    pop_threshold: int
    heat_threshold: float
    cold_threshold: float
    stops: list[StopRain]


@app.post(
    "/weather/rain",
    dependencies=[Depends(require_app_key)],
    responses={422: {"description": "없는 장소"}, 502: {"description": "기상청 호출 실패"},
               503: {"description": "기상청 키 없음"}},
)
def weather_rain(req: WeatherRequest, weather: Annotated[WeatherChecker, Depends(get_weather)]) -> WeatherResponse:
    """경로 장소별로 방문 시각의 날씨 경고(비·눈·폭염·한파)를 확인한다. 앱이 주기적으로(WorkManager) 부른다.

    주소에 rain이 남은 것은 앞선 앱과의 호환 때문이다 (경고 확장 12-08)."""
    try:
        return WeatherResponse(**weather.check([s.to_input() for s in req.stops]))
    except RequestError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    except KmaError as e:
        logger.warning("기상청 실패: %s", e)
        raise HTTPException(status_code=502, detail="기상청 예보 조회에 실패했다") from None
