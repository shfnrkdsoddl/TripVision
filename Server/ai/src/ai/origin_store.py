"""경로의 출발지·도착지 후보: 교통 거점 고정 목록 + 숙소 스냅샷. (GET /origins, 12-13 결정 5-②)

- 하루는 "출발지 → 장소들 → 도착지"이고, 출발·도착은 보통 숙소나 역·터미널·공항이다.
- TourAPI에는 역·터미널·공항이 없고 숙박도 126곳뿐이라, 거점은 여기 고정 목록으로, 숙소는 공공 숙박 데이터
  (ai.collect_lodgings → data/origins_busan.json)로 둔다. 실행 중에는 외부 API를 부르지 않는다.
- 이름만 찾는다(PlaceStore와 같은 규칙: 공백·대소문자 무시). 거점이 숙소보다 앞에 온다.
"""
import json
import logging
from pathlib import Path

from ai.collect_lodgings import ORIGINS_FILE
from ai.place_store import normalize_text

logger = logging.getLogger(__name__)

# 교통 거점. 좌표는 OpenStreetMap(2026-12-12판)의 역·터미널 지점 또는 건물 중심 (© OpenStreetMap contributors).
# 김해국제공항은 터미널 안 우체국 지점(국제선 쪽)이다.
HUBS: list[dict] = [
    {"id": "hub:busan_station", "name": "부산역", "category": "기차역 (KTX·지하철 1호선)", "lat": 35.115726, "lon": 129.039903},
    {"id": "hub:bujeon_station", "name": "부전역", "category": "기차역", "lat": 35.16399, "lon": 129.060464},
    {"id": "hub:gupo_station", "name": "구포역", "category": "기차역", "lat": 35.205306, "lon": 128.996871},
    {"id": "hub:central_bus", "name": "부산종합버스터미널 (노포)", "category": "고속·시외버스", "lat": 35.284737, "lon": 129.09546},
    {"id": "hub:west_bus", "name": "부산서부시외버스터미널 (사상)", "category": "시외버스", "lat": 35.163163, "lon": 128.983063},
    {"id": "hub:haeundae_bus", "name": "해운대시외버스터미널", "category": "시외버스", "lat": 35.165295, "lon": 129.160732},
    {"id": "hub:gimhae_airport", "name": "김해국제공항", "category": "공항", "lat": 35.173229, "lon": 128.946596},
    {"id": "hub:intl_ferry", "name": "부산항국제여객터미널", "category": "여객선", "lat": 35.117573, "lon": 129.049042},
]
for _h in HUBS:
    _h.update(kind="hub", addr=None)


class OriginStore:
    def __init__(self, lodgings: list[dict]) -> None:
        self._all = HUBS + lodgings
        self._by_id = {o["id"]: o for o in self._all}
        self._entries = [(normalize_text(o["name"]), o) for o in self._all]

    @classmethod
    def load(cls, path: Path = ORIGINS_FILE) -> "OriginStore":
        if not path.exists():
            logger.warning("숙소 데이터가 없다: %s. 교통 거점만 찾는다. 만들기: uv run --group collect python -m ai.collect_lodgings", path)
            return cls([])
        return cls(json.loads(path.read_text(encoding="utf-8"))["origins"])

    def get(self, origin_id: str) -> dict | None:
        return self._by_id.get(origin_id)

    def search(self, query: str = "", limit: int = 20, offset: int = 0) -> tuple[int, list[dict]]:
        """(전체 건수, 이번 페이지). 빈 검색어면 거점만 돌려준다(숙소 2천여 곳을 이름순으로 보여 줄 이유가 없다)."""
        q = normalize_text(query)
        if not q:
            return len(HUBS), HUBS[offset:offset + limit]
        hits = [(name, o) for name, o in self._entries if q in name]
        hits.sort(key=lambda h: (h[1]["kind"] != "hub", 0 if h[0] == q else 1 if h[0].startswith(q) else 2, h[0], h[1]["id"]))
        return len(hits), [o for _, o in hits[offset:offset + limit]]
