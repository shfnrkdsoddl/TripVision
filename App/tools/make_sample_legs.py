"""예시 경로의 구간을 미리 계산해 앱 assets에 저장한다 (12-13 결정 5-⑤, 12-16 8단계).

배포 서버 POST /route/legs에 예시 경로의 구간(출발 id, 도착 id)을 묻고, 받은 구간을
App/app/src/main/assets/sample_legs.json에 "출발>도착" 키로 저장한다. 앱은 처음 DB를 만들 때
SampleRoutes의 날마다 이 파일에서 구간을 찾아 붙이고 시각을 계산한다(서버 호출 없음, 오프라인 가능).

SampleRoutes.kt의 장소·출발지·도착지를 바꾸면 아래 SAMPLE_DAYS도 같이 바꾸고 다시 실행한다.
어긋나면 PC 테스트 SampleRoutesTest가 "구간이 없다"로 잡는다.

실행 (저장소 최상위에서): python -I -X utf8 App/tools/make_sample_legs.py
앱 키는 App/local.properties의 APP_API_KEY를 읽는다(출력하지 않는다).
"""
import json
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

SERVER = "https://tripvision.duckdns.org"
APP_DIR = Path(__file__).resolve().parents[1]
OUT = APP_DIR / "app" / "src" / "main" / "assets" / "sample_legs.json"

STATION = "hub:busan_station"
TOYOKO = "lodging:3270000-201-2008-00002"   # 토요코인 부산역Ⅰ

# SampleRoutes.kt와 같은 순서: 출발지, 장소들(contentId), 도착지
SAMPLE_DAYS = {
    "부산 1박 2일 1일차": [STATION, "126081", "1997221", "132190", "2609623", TOYOKO],
    "부산 1박 2일 2일차": [TOYOKO, "2684712", "1825843", STATION],
    "해운대 당일치기": [STATION, "126078", "126081", STATION],
}


def app_key() -> str:
    for line in (APP_DIR / "local.properties").read_text(encoding="utf-8").splitlines():
        if line.startswith("APP_API_KEY="):
            return line.split("=", 1)[1].strip()
    sys.exit("App/local.properties에 APP_API_KEY가 없다")


def main() -> None:
    pairs = list(dict.fromkeys(  # 순서 유지 + 중복 제거
        (a, b) for ids in SAMPLE_DAYS.values() for a, b in zip(ids, ids[1:])
    ))
    body = json.dumps({"legs": [{"from_id": a, "to_id": b} for a, b in pairs]}).encode()
    req = urllib.request.Request(
        f"{SERVER}/route/legs", data=body, method="POST",
        headers={"Content-Type": "application/json", "X-App-Key": app_key()},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        legs = json.load(resp)["legs"]

    kst = timezone(timedelta(hours=9))
    out = {
        # 도보 구간의 fetchedAt(앱이 받은 시각)으로 쓴다. 대중교통은 구간의 transit_fetched_at
        "generated_at": datetime.now(kst).replace(tzinfo=None).isoformat(timespec="seconds"),
        "legs": {f"{l['from_id']}>{l['to_id']}": l for l in legs},
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    for l in legs:
        print(f"{l['from_id']:>32} > {l['to_id']:<32} {l['mode']:7} {l['minutes']:6.1f}분 "
              f"{l['meters']:6}m 좌표 {len(l['path']):4} {l['transit_status']}")
    print(f"{len(legs)}구간, {OUT.stat().st_size / 1024:.1f}KB → {OUT.relative_to(APP_DIR.parent)}")


if __name__ == "__main__":
    main()
