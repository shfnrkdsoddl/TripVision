"""부산 숙소 데이터 수집 (경로의 출발지·도착지 후보). 결정: docs/devlog.md 2026-12-13 결정 5-②

실행 (Server/ai 에서, 좌표 변환 라이브러리 pyproj는 수집 전용 그룹이라 서버 이미지에 들어가지 않는다):
    uv run --group collect python -m ai.collect_lodgings

- 행정안전부 숙박업(lodgings)·관광숙박업(tourist_accommodations) 인허가 정보를 부산 16개 구·군 코드로 받는다.
  TourAPI 숙박은 126곳뿐이라 사용자의 실제 숙소가 대부분 없다.
- 영업 중이고 좌표가 있는 곳만 남긴다. 좌표는 EPSG:5174(Bessel TM)라 위도·경도(WGS84)로 바꾼다.
- 두 데이터에 같은 숙소가 겹친다(12-13 확인 398곳). 정리한 이름이 같고 100m 안이면 하나로 합친다.
- 키는 TourAPI와 같은 공공데이터포털 키(TOUR_API_KEY)를 쓴다.
"""
import json
import math
import re
import time
from datetime import datetime

import httpx

from ai.collect_places import DATA_DIR, KST
from ai.config import settings

ORIGINS_FILE = DATA_DIR / "origins_busan.json"
BASE_URL = "https://apis.data.go.kr/1741000"
APIS = {"lodgings": "숙박업", "tourist_accommodations": "관광숙박업"}
# 부산 구·군 개방자치단체코드: 중구 3250000 ~ 기장군 3400000 (12-13 주소로 확인, 16곳)
BUSAN_GU_CODES = [str(c) for c in range(3250000, 3400001, 10000)]
PAGE_SIZE = 100            # API 최대
DEDUPE_M = 150             # 이름이 겹치고 이 거리 안이면 같은 숙소 (신라스테이 해운대: 두 데이터의 좌표가 약 113m 차이)

_CORP = re.compile(r"\(주\)|㈜|\(유\)|주식회사|유한회사")


def display_name(raw: str) -> str:
    """인허가 사업장명에서 법인 표기를 뗀다: "(주)호텔롯데 시그니엘 부산" → "호텔롯데 시그니엘 부산"."""
    return " ".join(_CORP.sub(" ", raw).split())


_SYMBOLS = re.compile(r"[^0-9A-Za-z가-힣]")
# casefold가 Ⅰ(U+2160)을 ⅰ(U+2170)로 바꾸므로 숫자로 먼저 바꾼다
_ROMAN = str.maketrans({"Ⅰ": "1", "Ⅱ": "2", "Ⅲ": "3", "Ⅳ": "4", "Ⅴ": "5", "ⅰ": "1", "ⅱ": "2", "ⅲ": "3", "ⅳ": "4", "ⅴ": "5"})


def name_key(raw: str) -> str:
    """비교용 이름: 공백·기호·대소문자 무시, 로마 숫자는 아라비아 숫자로
    ("토요코인 부산역Ⅰ" = "토요코인부산역1", "해운대-Ⅱ" = "해운대Ⅱ")."""
    return _SYMBOLS.sub("", display_name(raw).translate(_ROMAN)).casefold()


def same_lodging(a: dict, b: dict) -> bool:
    """150m 안에서 한쪽 이름이 다른 쪽에 들어 있으면 같은 숙소 ("신라스테이 해운대" ⊂ "신라스테이 해운대호텔")."""
    ka, kb = name_key(a["name"]), name_key(b["name"])
    return (ka in kb or kb in ka) and meters(a, b) <= DEDUPE_M


def meters(a: dict, b: dict) -> float:
    r = 6371000.0
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def fetch(client: httpx.Client, api: str) -> list[dict]:
    rows: list[dict] = []
    for code in BUSAN_GU_CODES:
        page = 1
        while True:
            params = {"serviceKey": settings.tour_api_key, "pageNo": page, "numOfRows": PAGE_SIZE,
                      "returnType": "json", "cond[OPN_ATMY_GRP_CD::EQ]": code}
            body = client.get(f"{BASE_URL}/{api}/info", params=params).raise_for_status().json()["response"]["body"]
            items = body["items"]["item"] if body["items"] else []
            rows += items
            if page * PAGE_SIZE >= int(body["totalCount"]) or not items:
                break
            page += 1
            time.sleep(0.1)
    return rows


def to_origin(row: dict, api: str, tr) -> dict | None:
    """영업 중이고 좌표가 있으면 출발지 후보 한 건으로 바꾼다."""
    if not (row.get("SALS_STTS_NM") or "").startswith("영업"):
        return None
    x, y = row.get("CRD_INFO_X"), row.get("CRD_INFO_Y")
    if not x or not y:
        return None
    lon, lat = tr.transform(float(x), float(y))
    return {
        "id": f"lodging:{row['MNG_NO']}",
        "name": display_name(row["BPLC_NM"]),
        "kind": "lodging",
        "category": row.get("BZSTAT_SE_NM") or APIS[api],
        "addr": row.get("ROAD_NM_ADDR") or row.get("LOTNO_ADDR") or None,
        "lat": round(lat, 7),
        "lon": round(lon, 7),
    }


def merge(origins: list[dict]) -> list[dict]:
    """같은 숙소(same_lodging)는 먼저 온 것만 남긴다(숙박업이 먼저: 업태가 있다).
    가까운 것끼리만 비교하려고 0.001도 칸(위도 약 111m, 경도 약 91m)으로 나누고 양옆 두 칸까지 본다(150m를 덮는다)."""
    kept: list[dict] = []
    grid: dict[tuple[int, int], list[dict]] = {}
    for o in origins:
        cell = (round(o["lat"] * 1000), round(o["lon"] * 1000))
        near = [k for dy in range(-2, 3) for dx in range(-2, 3) for k in grid.get((cell[0] + dy, cell[1] + dx), [])]
        if any(same_lodging(o, k) for k in near):
            continue
        grid.setdefault(cell, []).append(o)
        kept.append(o)
    return kept


def main() -> None:
    # pyproj는 수집 전용 그룹에만 있다. 서버(origin_store)가 이 모듈의 상수를 불러와도 import 되지 않게 여기서 부른다.
    from pyproj import Transformer

    tr = Transformer.from_crs("EPSG:5174", "EPSG:4326", always_xy=True)
    raw_counts, origins = {}, []
    with httpx.Client(timeout=30) as client:
        for api in APIS:   # 숙박업 먼저: 중복이면 업태가 있는 쪽이 남는다
            rows = fetch(client, api)
            converted = [o for o in (to_origin(r, api, tr) for r in rows) if o]
            raw_counts[api] = {"rows": len(rows), "open_with_xy": len(converted)}
            origins += converted
            print(f"{APIS[api]}: {len(rows)}건, 영업 중·좌표 있음 {len(converted)}건")
    merged = merge(origins)
    print(f"합친 뒤 {len(merged)}곳 (중복 {len(origins) - len(merged)}곳 제외)")
    ORIGINS_FILE.write_text(json.dumps({
        "meta": {
            "collected_at": datetime.now(KST).isoformat(timespec="seconds"),
            "source": "행정안전부 숙박업·관광숙박업 조회서비스 (apis.data.go.kr/1741000)",
            "region": {"name": "부산", "gu_codes": BUSAN_GU_CODES},
            "counts": raw_counts,
            "total": len(merged),
        },
        "origins": merged,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {ORIGINS_FILE}")


if __name__ == "__main__":
    main()
