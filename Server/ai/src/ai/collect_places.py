"""부산 TourAPI 장소 데이터 수집.

실행 (Server/ai 에서):
    uv run python -m ai.collect_places                 # 목록 + 설명글(하루 한도 안에서)
    uv run python -m ai.collect_places --max-detail-calls 300

- 모든 관광 타입의 목록을 받고, 타입마다 역할(role)을 붙인다.
- 설명글(overview)은 대체 후보 타입만 받는다. 장소마다 1회 호출이라 하루 한도를 넘지 않게
  나눠 받고, 이미 받은 것은 캐시에서 건너뛴다. 여러 번 실행하면 이어서 받는다.
- 받은 건수가 API의 totalCount와 다르면 멈춘다. (docs/troubleshooting.md TS-01)
"""
import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ai.config import settings
from ai.tourapi import BUSAN_LDONG_REGN_CD, TourApiClient, TourApiError

DATA_DIR = Path(__file__).resolve().parents[2] / "data"  # Server/ai/data (git 제외)
PLACES_FILE = DATA_DIR / "places_busan.json"
OVERVIEW_CACHE_FILE = DATA_DIR / "overview_cache.json"

KST = timezone(timedelta(hours=9))

# contentTypeId → (이름, 역할)
#   candidate : 경로에도 쓰고, 실내라면 대체 후보도 된다 (설명글 수집)
#   route_only: 경로 구성·맥락에만 쓴다
#   unused    : 장소가 아니라 코스 묶음이라 받아만 둔다
CONTENT_TYPES: dict[int, tuple[str, str]] = {
    12: ("관광지", "candidate"),
    14: ("문화시설", "candidate"),
    28: ("레포츠", "candidate"),
    38: ("쇼핑", "candidate"),
    15: ("축제공연행사", "route_only"),
    32: ("숙박", "route_only"),
    39: ("음식점", "route_only"),
    25: ("여행코스", "unused"),
}


def _float(value: str | None) -> float | None:
    try:
        return float(value) if value else None
    except ValueError:
        return None


def normalize(item: dict) -> dict:
    """TourAPI 응답 항목을 이 프로젝트에서 쓰는 형태로 정리한다."""
    type_id = int(item["contenttypeid"])
    type_name, role = CONTENT_TYPES[type_id]
    return {
        "contentid": item["contentid"],
        "title": item.get("title", ""),
        "content_type_id": type_id,
        "content_type": type_name,
        "role": role,
        "cat1": item.get("cat1") or None,
        "cat2": item.get("cat2") or None,
        "cat3": item.get("cat3") or None,
        "lcls1": item.get("lclsSystm1") or None,
        "lcls2": item.get("lclsSystm2") or None,
        "lcls3": item.get("lclsSystm3") or None,
        "addr": item.get("addr1") or None,
        "signgu_cd": item.get("lDongSignguCd") or None,
        "lon": _float(item.get("mapx")),
        "lat": _float(item.get("mapy")),
        "image": item.get("firstimage") or None,
        "tel": item.get("tel") or None,
        "copyright": item.get("cpyrhtDivCd") or None,
        "modified": item.get("modifiedtime") or None,
    }


def _read_json(path: Path, default):
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def _write_json(path: Path, data) -> None:
    # 임시 파일에 쓴 뒤 바꿔치기: 중간에 멈춰도 기존 파일이 깨지지 않는다.
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def collect_lists(api: TourApiClient) -> tuple[list[dict], dict]:
    places: dict[str, dict] = {}
    counts: dict[str, int] = {}
    for type_id, (name, role) in CONTENT_TYPES.items():
        items, total = api.area_based_list(BUSAN_LDONG_REGN_CD, type_id)
        if len(items) != total:
            raise RuntimeError(f"{name}({type_id}): 받은 {len(items)}건 ≠ totalCount {total}")
        for it in items:
            places[it["contentid"]] = normalize(it)
        counts[f"{type_id} {name}"] = total
        print(f"  {name:<6} ({type_id:>2}, {role:<10}) {total:>5}건")
    return list(places.values()), counts


def collect_overviews(api: TourApiClient, places: list[dict], max_calls: int) -> tuple[dict, int, bool]:
    """후보 타입의 설명글을 캐시에 채운다. (캐시, 이번 호출 수, 중단 여부)를 돌려준다."""
    cache: dict[str, str] = _read_json(OVERVIEW_CACHE_FILE, {})
    todo = [p["contentid"] for p in places if p["role"] == "candidate" and p["contentid"] not in cache]
    print(f"  설명글: 캐시 {len(cache)}건, 남은 {len(todo)}건, 이번 실행 한도 {max_calls}회")

    calls, stopped = 0, False
    for cid in todo[:max_calls]:
        try:
            cache[cid] = api.detail_common(cid).get("overview") or ""
        except TourApiError as e:
            # 일일 한도 초과 등: 받은 데까지 저장하고 멈춘다. 다음 실행에서 이어 받는다.
            print(f"  ! 중단: {e}")
            stopped = True
            break
        calls += 1
        if calls % 50 == 0:
            _write_json(OVERVIEW_CACHE_FILE, cache)
            print(f"    {calls}/{min(len(todo), max_calls)}")
    _write_json(OVERVIEW_CACHE_FILE, cache)
    return cache, calls, stopped


def main() -> None:
    parser = argparse.ArgumentParser(description="부산 TourAPI 장소 데이터 수집")
    parser.add_argument(
        "--max-detail-calls", type=int, default=900,
        help="이번 실행에서 설명글을 받을 최대 호출 수 (개발 계정 일일 한도 보통 1,000회)",
    )
    args = parser.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    api = TourApiClient(settings.tour_api_key)

    print("[1/2] 목록 수집 (lDongRegnCd=26, 부산)")
    places, counts = collect_lists(api)

    print("[2/2] 설명글 수집 (대체 후보 타입만)")
    cache, calls, stopped = collect_overviews(api, places, args.max_detail_calls)
    for p in places:
        p["overview"] = cache.get(p["contentid"]) if p["role"] == "candidate" else None

    candidates = [p for p in places if p["role"] == "candidate"]
    filled = sum(1 for p in candidates if p["overview"] is not None)
    _write_json(PLACES_FILE, {
        "meta": {
            "collected_at": datetime.now(KST).isoformat(timespec="seconds"),
            "source": "TourAPI KorService2 areaBasedList2 / detailCommon2",
            "region": {"lDongRegnCd": BUSAN_LDONG_REGN_CD, "name": "부산"},
            "counts_by_type": counts,
            "total": len(places),
            "candidates": len(candidates),
            "overview_filled": filled,
        },
        "places": places,
    })

    print(f"\n저장: {PLACES_FILE}")
    print(f"  전체 {len(places)}건, 후보 {len(candidates)}건, 설명글 {filled}/{len(candidates)}")
    print(f"  이번 실행 TourAPI 호출: 목록 {len(CONTENT_TYPES)}회 이상 + 설명글 {calls}회")
    if filled < len(candidates):
        print("  → 설명글이 남았다. 같은 명령을 다시 실행하면 이어서 받는다 (일일 한도 초과로 멈췄다면 다음 날).")
    if stopped:
        print("  → TourAPI 오류로 설명글 수집을 중간에 멈췄다. 위 메시지를 확인한다.")


if __name__ == "__main__":
    main()
