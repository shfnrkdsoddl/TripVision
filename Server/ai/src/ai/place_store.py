"""장소 스냅샷을 메모리에 두고 이름으로 찾는다.

- 2천여 건이라 전체를 훑어도 1ms 안팎이다. DB나 검색 엔진을 두지 않는다.
- 이름만 찾는다. 주소까지 찾으면 "부산"처럼 거의 전체가 나온다.
- 추천·검증과 같은 스냅샷을 읽는다. 앱이 보는 장소와 서버가 검증하는 장소가 항상 같다.
"""
import json
import logging
from pathlib import Path

from ai.collect_places import DATA_DIR, PLACES_FILE
from ai.indoor_rules import EXCLUDED_LCLS3

logger = logging.getLogger(__name__)

LABELS_FILE = DATA_DIR / "indoor_labels.json"


def normalize_text(text: str) -> str:
    """공백과 대소문자를 무시하고 비교한다 ("감천 문화마을" = "감천문화마을")."""
    return "".join(text.split()).casefold()


class PlaceStore:
    def __init__(self, places: list[dict], labels: dict[str, dict] | None = None) -> None:
        self._labels = labels or {}
        # 여행코스(unused)는 장소가 아니고, 좌표가 없으면 앱과 거리 계산에서 쓸 수 없다.
        usable = [
            p for p in places
            if p["role"] != "unused" and p["lat"] is not None and p["lon"] is not None
        ]
        self._by_id = {p["contentid"]: p for p in usable}
        self._entries = [(normalize_text(p["title"]), p) for p in usable]

    @classmethod
    def load(cls, places_file: Path = PLACES_FILE, labels_file: Path = LABELS_FILE) -> "PlaceStore":
        if not places_file.exists():
            raise RuntimeError(
                f"장소 데이터가 없다: {places_file}. 먼저 `uv run python -m ai.collect_places`로 받는다."
            )
        places = json.loads(places_file.read_text(encoding="utf-8"))["places"]
        labels: dict[str, dict] = {}
        if labels_file.exists():
            labels = json.loads(labels_file.read_text(encoding="utf-8"))["labels"]
        else:
            logger.warning("실내 판단 결과가 없다: %s. 모든 장소의 indoor가 null이 된다.", labels_file)
        return cls(places, labels)

    def search(
        self, query: str = "", content_type_id: int | None = None, limit: int = 20, offset: int = 0,
    ) -> tuple[int, list[dict]]:
        """(전체 건수, 이번 페이지)를 돌려준다."""
        q = normalize_text(query)
        hits = [
            (title, p) for title, p in self._entries
            if q in title and (content_type_id is None or p["content_type_id"] == content_type_id)
        ]
        hits.sort(key=lambda hit: self._sort_key(q, *hit))
        return len(hits), [p for _, p in hits[offset:offset + limit]]

    @property
    def by_id(self) -> dict[str, dict]:
        """좌표가 있는 장소 전부 (contentid → 장소). 추천 그래프가 후보를 고를 때 쓴다."""
        return self._by_id

    @property
    def labels(self) -> dict[str, dict]:
        """실내 판단 결과 (contentid → {indoor, weak, ...})."""
        return self._labels

    def get(self, content_id: str) -> dict | None:
        return self._by_id.get(content_id)

    def indoor(self, content_id: str) -> str | None:
        """indoor / mixed / outdoor. 판단하지 않은 장소(식당·숙박 등)는 None."""
        label = self._labels.get(content_id)
        return label["indoor"] if label else None

    @staticmethod
    def _sort_key(q: str, title: str, place: dict) -> tuple:
        # "부산 감천문화마을"은 "감천문화마을"로도 비교한다. "부산대학교"처럼 이어 쓴 이름은 떼면 뜻이 달라져 그대로 둔다.
        short_title = normalize_text(place["title"].removeprefix("부산 "))
        if q in (title, short_title):
            match = 0
        elif title.startswith(q) or short_title.startswith(q):
            match = 1
        else:
            match = 2
        # 사후면세점(900곳)이 결과를 채우지 않게 뒤로 보낸다. 마지막 contentid는 같은 이름의 순서를 고정해
        # 페이지를 넘길 때 빠지거나 겹치지 않게 한다.
        return place["lcls3"] in EXCLUDED_LCLS3, match, short_title, title, place["contentid"]
