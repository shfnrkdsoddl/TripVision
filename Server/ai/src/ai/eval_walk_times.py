"""평가용 도보 시간표를 만든다: eval/walk_minutes.json (git에 올림).

평가를 돌릴 때마다 OSRM을 띄우지 않아도 되고, 누가 돌려도 같은 값으로 거르고 채점하게 값을 고정한다.
평가 시나리오("use": true)마다 앞·다음 장소 ↔ (비 오는 장소, 5km 안의 실내·혼합 장소 전부)의 도보 시간을 저장한다.

실행 (Server/ai 에서, OSRM이 도는 서버 아무 곳이나):
    uv run python -m ai.eval_walk_times --base https://tripvision.duckdns.org --osrm-tag 20261212
이미 있는 구간은 건너뛴다. OSRM 데이터를 바꾸면 파일을 지우고 다시 만든다.
"""
import argparse
import json
import time
from datetime import datetime

import httpx

from ai.collect_places import KST, PLACES_FILE, _read_json
from ai.config import settings
from ai.detour import WALK_MINUTES_FILE, neighbors, pair_key
from ai.make_scenarios import LABELS_FILE, SCENARIOS_FILE, km

LEGS_PER_REQUEST = 40      # /route/legs 상한
PAUSE_S = 2.2              # 분당 30회 제한


def needed_pairs(scenarios: list[dict], places: dict[str, dict], labels: dict[str, dict]) -> list[tuple[str, str]]:
    pairs: dict[tuple[str, str], None] = {}
    for s in scenarios:
        c, rain = s["constraints"], s["stops"][s["rain"]["stop_order"]]
        alts = [places[cid] for cid, label in labels.items()
                if cid in places and label["indoor"] in c["allowed_indoor"] and cid not in c["exclude_contentids"]
                and km(places[cid], rain) <= c["max_distance_km"]]
        prev, nxt = neighbors(s)
        for x in [rain, *alts]:
            if prev:
                pairs[(prev["contentid"], x["contentid"])] = None
            if nxt:
                pairs[(x["contentid"], nxt["contentid"])] = None
    return list(pairs)


def main() -> None:
    parser = argparse.ArgumentParser(description="평가용 도보 시간표 만들기")
    parser.add_argument("--base", required=True, help="AI 서버 주소 (POST /route/legs)")
    parser.add_argument("--osrm-tag", required=True, help="그 서버의 OSRM 이미지 태그 (기록용)")
    args = parser.parse_args()

    scenarios = [s for s in json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"] if s.get("use")]
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    doc = _read_json(WALK_MINUTES_FILE, {"meta": {}, "minutes": {}})
    if doc["minutes"] and doc["meta"].get("osrm_tag") != args.osrm_tag:
        raise SystemExit("파일의 OSRM 태그가 다르다. 값이 섞이지 않게 파일을 지우고 다시 만든다.")
    pairs = [p for p in needed_pairs(scenarios, places, _read_json(LABELS_FILE, {})["labels"])
             if pair_key({"contentid": p[0]}, {"contentid": p[1]}) not in doc["minutes"]]
    print(f"시나리오 {len(scenarios)}개, 새로 물을 구간 {len(pairs)}개")
    headers = {"X-App-Key": settings.app_api_key} if settings.app_api_key else {}
    with httpx.Client(timeout=60, headers=headers) as client:
        for i in range(0, len(pairs), LEGS_PER_REQUEST):
            legs = [{"from_id": a, "to_id": b, "mode": "walk"} for a, b in pairs[i:i + LEGS_PER_REQUEST]]
            for leg in client.post(f"{args.base.rstrip('/')}/route/legs", json={"legs": legs}).raise_for_status().json()["legs"]:
                doc["minutes"][f"{leg['from_id']}>{leg['to_id']}"] = leg["walk"]["minutes"]
            time.sleep(PAUSE_S)
    doc["meta"] = {"osrm_tag": args.osrm_tag, "walking_speed_kmh": 4, "count": len(doc["minutes"]),
                   "created_at": datetime.now(KST).isoformat(timespec="seconds"),
                   "source": "OSRM foot, © OpenStreetMap contributors (ODbL)"}
    doc["minutes"] = dict(sorted(doc["minutes"].items()))
    WALK_MINUTES_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=0), encoding="utf-8")
    print(f"저장: {WALK_MINUTES_FILE} ({len(doc['minutes'])}구간)")


if __name__ == "__main__":
    main()
