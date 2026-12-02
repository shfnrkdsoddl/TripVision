from contextlib import asynccontextmanager
from enum import IntEnum
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel

from ai.place_store import PlaceStore


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 요청마다 읽지 않고 시작할 때 한 번만 읽는다. 데이터가 없으면 여기서 바로 실패한다.
    app.state.places = PlaceStore.load()
    yield


app = FastAPI(title="TripVision AI Server", lifespan=lifespan)


def get_places(request: Request) -> PlaceStore:
    return request.app.state.places


Places = Annotated[PlaceStore, Depends(get_places)]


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


@app.get("/places")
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


@app.get("/places/{content_id}", responses={404: {"description": "없는 장소"}})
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
