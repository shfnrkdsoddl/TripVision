"""평가 시나리오 자동 생성.

실행 (Server/ai 에서):
    uv run python -m ai.make_scenarios            # 기존 시나리오를 두고, 모자란 만큼 새 규칙으로 추가
    uv run python -m ai.make_scenarios --fresh    # 처음부터 다시 생성 (검수 결과가 사라지니 주의)

설계 (docs/eval-design.md)
- 시나리오 = 부산 하루 경로(장소 4곳 + 방문 시각) + "비가 오는 장소" 1곳 + 조건.
- 비는 실시간 예보가 아니라 **시나리오에 고정**한다. 예보는 매일 바뀌어서, 실시간으로 조회하면
  같은 평가를 다시 돌려도 결과가 달라진다. 비 예보 판단(kma.py)은 따로 테스트한다.
- 정답은 장소 목록이 아니라 **조건**(실내·혼합, 거리, 경로 중복 아님)으로 정의한다.
  좋은 대체지가 여러 곳일 수 있어서, 조건을 만족하면 모두 인정한다.
- 고정 난수(SEED)로 만들어 같은 입력이면 언제 실행해도 같은 시나리오가 나온다.
- 생성 후 사람이 검수한다(review: pending → keep/drop). **검수한 시나리오는 다시 만들지 않는다.**
  keep만 평가에 쓰고, drop은 생성 규칙을 고친 근거로 남긴다.
"""
import argparse
import itertools
import json
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ai.collect_places import DATA_DIR, PLACES_FILE, _read_json

LABELS_FILE = DATA_DIR / "indoor_labels.json"
EVAL_DIR = Path(__file__).resolve().parents[2] / "eval"  # Server/ai/eval (git에 올림)
SCENARIOS_FILE = EVAL_DIR / "scenarios.json"
REVIEW_FILE = EVAL_DIR / "scenarios_review.md"

SCENARIO_VERSION = 3      # 생성 규칙을 바꾸면 올린다 (검수 지도의 저장 키도 바뀐다)
#   v1 (12-01): 경유지를 비 오는 장소 6km 이내에서만 뽑음 → 한 곳만 동떨어지거나 왕복하는 경로 (S03)
#   v2 (12-01): 한 구간 4km 이내 + 왕복 금지(가장 짧은 순서 대비 1.3배 이하) → 검수 통과 18/36 (50%)
#   v3 (12-01): v2 검수의 drop 이유로 규칙 추가 → 여행지가 아닌 곳 제외, 총 이동 7km, 왕복 1.15배,
#               경유지 유형 중복 금지, 이름이 겹치는 곳·0.3km 안의 곳 금지. v2의 검수 결과는 그대로 둔다.
SEED = 20261201
TARGET_KEEP = {"tune": 10, "test": 20}   # 평가에 쓸 keep 시나리오 목표
OVERGENERATE = 2.0        # 검수에서 빠질 것을 감안해 모자란 수의 이 배수만큼 만든다
MAX_ALT_KM = 5.0          # 대체지는 비 오는 장소에서 이 거리 안
ROUTE_RADIUS_KM = 4.0     # 경로의 다른 장소는 비 오는 장소에서 이 거리 안
MAX_LEG_KM = 3.5          # 연속한 두 장소(한 구간) 사이 거리 상한
MIN_GAP_KM = 0.3          # 어떤 두 장소도 이보다 가까우면 안 된다 (사실상 같은 곳)
MAX_TOTAL_KM = 7.0        # 하루 전체 이동 거리 상한 (v2 검수: 10km 가까운 경로는 drop)
MAX_ZIGZAG = 1.15         # 전체 이동 거리 ≤ 가장 짧은 순서 × 이 값 (v2 검수: 더 나은 순서가 보이면 drop)
TRIES_PER_TARGET = 200    # 조건을 만족하는 경로를 찾을 때까지 다시 뽑는 횟수
MIN_FEASIBLE = 3          # 조건을 만족하는 후보가 이보다 적으면 그 시나리오는 만들지 않는다
TRIP_DATE = datetime(2026, 12, 12, tzinfo=timezone(timedelta(hours=9)))  # 날짜는 평가에 영향 없음
VISIT_TIMES = [(10, 0), (13, 0), (15, 30), (18, 30)]   # 마지막은 저녁 식사

ALLOWED_INDOOR = ["indoor", "mixed"]     # 비 오는 날 후보 (mixed는 순위만 낮게)

# 경로(경유지·비 오는 장소)에 넣지 않는 곳: 여행 일정에 넣지 않거나 시간이 정해진 곳 (v2 검수 drop 이유)
NOT_TRIP_LCLS_PREFIX = (
    "AC05",      # 야영장·캠핑·카라반·글램핑 (숙박에 가까움)
    "VE09",      # 문화원·도서관·학교 (동네 시설)
    "VE10",      # 스포츠경기장·스포츠센터 (경기 시간에 맞춰 가는 곳)
)
NOT_TRIP_TITLE_WORDS = ("도서관", "문화원", "도매", "캠핑", "카라반", "야영", "수련원", "체육")


def km(a: dict, b: dict) -> float:
    """두 장소 사이 직선거리(km, 하버사인)."""
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def path_km(stops: list[dict]) -> float:
    return sum(km(a, b) for a, b in zip(stops, stops[1:]))


def is_trip_place(p: dict, label: dict | None) -> bool:
    """여행 일정에 넣을 만한 곳인가 (경유지·비 오는 장소용)."""
    if label and label.get("weak"):
        return False
    if (p.get("lcls3") or "").startswith(NOT_TRIP_LCLS_PREFIX):
        return False
    return not any(w in p["title"] for w in NOT_TRIP_TITLE_WORDS)


def _core(title: str) -> str:
    return title.replace("(부산)", "").replace("부산", "").replace(" ", "")


def route_ok(ordered: list[dict]) -> bool:
    """현실적인 동선인지 본다. (저녁 식사는 마지막에 고정)"""
    legs = [km(a, b) for a, b in zip(ordered, ordered[1:])]
    if max(legs) > MAX_LEG_KM or sum(legs) > MAX_TOTAL_KM:
        return False
    if any(km(a, b) < MIN_GAP_KM for a, b in itertools.combinations(ordered, 2)):
        return False
    sights, dinner = ordered[:-1], ordered[-1]
    # 비슷한 성격 연속 금지: 경유지끼리 분류 그룹(앞 4자리, 예: VE03 공원)이 겹치지 않게
    groups = [(p.get("lcls3") or "")[:4] for p in sights]
    if len(set(groups)) < len(groups):
        return False
    # 사실상 같은 곳 금지: 한 이름이 다른 이름에 포함 (예: 이기대 / 이기대해안산책로)
    cores = [_core(p["title"]) for p in sights]
    if any(a in b or b in a for a, b in itertools.combinations(cores, 2) if a and b):
        return False
    best = min(path_km(list(p) + [dinner]) for p in itertools.permutations(sights))
    return path_km(ordered) <= best * MAX_ZIGZAG


def detour_km(stops: list[dict], rain_order: int, alt: dict) -> float:
    """비 오는 장소를 alt로 바꿀 때 늘어나는 이동 거리(km, 직선). 줄어들면 음수.

    원래: 앞 → 비 오는 장소 → 다음 / 바꾼 뒤: 앞 → alt → 다음
    첫 장소면 '다음'만, 마지막이면 '앞'만 쓴다. 평가에서 동선 점수로 쓴다.
    """
    rain = stops[rain_order]
    neighbors = [stops[i] for i in (rain_order - 1, rain_order + 1) if 0 <= i < len(stops)]
    return sum(km(n, alt) - km(n, rain) for n in neighbors)


def stop_view(p: dict, label: dict | None) -> dict:
    return {
        "contentid": p["contentid"],
        "title": p["title"],
        "content_type": p["content_type"],
        "lat": p["lat"],
        "lon": p["lon"],
        "indoor": label["indoor"] if label else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="평가 시나리오 생성")
    parser.add_argument("--fresh", action="store_true", help="기존 시나리오를 버리고 처음부터 생성")
    args = parser.parse_args()

    places_doc = _read_json(PLACES_FILE, None)
    labels_doc = _read_json(LABELS_FILE, None)
    if not places_doc or not labels_doc:
        raise SystemExit("data/places_busan.json, data/indoor_labels.json이 필요하다.")
    if labels_doc["meta"]["snapshot_collected_at"] != places_doc["meta"]["collected_at"]:
        raise SystemExit("실내 판단 결과와 장소 스냅샷의 기준 시각이 다르다.")

    old = None if args.fresh or not SCENARIOS_FILE.exists() else json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))
    existing = old["scenarios"] if old else []
    if old and old["meta"]["snapshot_collected_at"] != places_doc["meta"]["collected_at"]:
        raise SystemExit("기존 시나리오와 장소 스냅샷의 기준 시각이 다르다. --fresh로 다시 만든다.")

    # 모자란 수: keep 목표 - (keep + 아직 검수 안 한 것)
    have = defaultdict(int)
    for s in existing:
        if s["review"] in ("keep", "pending"):
            have[s["split"]] += 1
    need = {k: max(0, v - have[k]) for k, v in TARGET_KEEP.items()}
    make = {k: math.ceil(v * OVERGENERATE) for k, v in need.items()}
    n_new = sum(make.values())
    if n_new == 0:
        print("모자란 시나리오가 없다. (keep + pending이 목표 이상)")
        return

    places = {p["contentid"]: p for p in places_doc["places"] if p["lat"] and p["lon"]}
    labels = labels_doc["labels"]
    rng = random.Random(f"{SEED}-v{SCENARIO_VERSION}")
    used_targets = {s["stops"][s["rain"]["stop_order"]]["contentid"] for s in existing}

    # 비 오는 장소 후보: 확실한 야외 + 여행지 + 관광지/레포츠 + 아직 안 쓴 곳
    targets = [
        places[c] for c, v in labels.items()
        if c in places and v["indoor"] == "outdoor" and is_trip_place(places[c], v)
        and places[c]["content_type_id"] in (12, 28) and c not in used_targets
    ]
    alts = [places[c] for c, v in labels.items() if c in places and v["indoor"] in ALLOWED_INDOOR]
    sights = [places[c] for c, v in labels.items() if c in places and is_trip_place(places[c], v)]
    restaurants = [p for p in places.values() if p["content_type_id"] == 39]

    # 유형이 고르게 섞이도록 분류 코드 앞 4자리(예: VE03 공원, NA02 해안)로 묶어 돌아가며 뽑는다
    groups: dict[str, list[dict]] = defaultdict(list)
    for t in targets:
        groups[t["lcls3"][:4]].append(t)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups, key=lambda k: -len(groups[k]))

    next_no = max((int(s["id"][1:]) for s in existing), default=0) + 1
    new, skipped = [], 0
    while len(new) < n_new and any(groups.values()):
        for g in order:
            if len(new) >= n_new or not groups[g]:
                continue
            target = groups[g].pop()
            near_sights = [p for p in sights if p["contentid"] != target["contentid"] and km(p, target) <= ROUTE_RADIUS_KM]
            near_food = [p for p in restaurants if km(p, target) <= ROUTE_RADIUS_KM]
            if len(near_sights) < 2 or not near_food:
                skipped += 1
                continue

            # 동선 조건을 만족하는 경로를 찾을 때까지 다시 뽑는다
            ordered = None
            for _ in range(TRIES_PER_TARGET):
                others = rng.sample(near_sights, 2)
                dinner = rng.choice(near_food)
                rain_index = rng.randrange(3)             # 비 오는 장소는 1~3번째 중 하나 (저녁 제외)
                cand = others[:rain_index] + [target] + others[rain_index:] + [dinner]
                if route_ok(cand):
                    ordered = cand
                    break
            if ordered is None:
                skipped += 1
                continue
            route_ids = {p["contentid"] for p in ordered}

            feasible = [p for p in alts if p["contentid"] not in route_ids and km(p, target) <= MAX_ALT_KM]
            if len(feasible) < MIN_FEASIBLE:
                skipped += 1
                continue

            stops = []
            for i, (p, (h, m)) in enumerate(zip(ordered, VISIT_TIMES)):
                stops.append({
                    "order": i,
                    "visit_at": TRIP_DATE.replace(hour=h, minute=m).isoformat(),
                    **stop_view(p, labels.get(p["contentid"])),
                })
            new.append({
                "id": f"S{next_no + len(new):02d}",
                "version": SCENARIO_VERSION,
                "split": None,  # 아래에서 정함
                "review": "pending",  # 검수 후 keep / drop
                "review_note": "",
                "target_group": g,
                "stops": stops,
                "rain": {"stop_order": rain_index, "pop": 80, "pty": "비"},
                "constraints": {
                    "allowed_indoor": ALLOWED_INDOOR,
                    "max_distance_km": MAX_ALT_KM,
                    "exclude_contentids": sorted(route_ids),
                },
                "feasible_count": len(feasible),
                "feasible_indoor_count": sum(1 for p in feasible if labels[p["contentid"]]["indoor"] == "indoor"),
            })

    # 새 시나리오의 튜닝/평가 나누기: 모자란 비율대로
    ids = [s["id"] for s in new]
    rng.shuffle(ids)
    n_tune = round(len(ids) * make["tune"] / n_new) if n_new else 0
    tune = set(ids[:n_tune])
    for s in new:
        s["split"] = "tune" if s["id"] in tune else "test"

    for s in existing:
        s.setdefault("version", 2)
    scenarios = existing + new
    EVAL_DIR.mkdir(exist_ok=True)
    doc = {
        "meta": {
            "snapshot_collected_at": places_doc["meta"]["collected_at"],
            "labels_created_at": labels_doc["meta"]["created_at"],
            "version": SCENARIO_VERSION,
            "seed": SEED,
            "max_alt_km": MAX_ALT_KM,
            "route_radius_km": ROUTE_RADIUS_KM,
            "max_leg_km": MAX_LEG_KM,
            "min_gap_km": MIN_GAP_KM,
            "max_total_km": MAX_TOTAL_KM,
            "max_zigzag": MAX_ZIGZAG,
            "count": len(scenarios),
            "target_keep": TARGET_KEEP,
            "last_added": {"count": len(new), "tune": n_tune, "test": len(new) - n_tune, "skipped_infeasible": skipped},
        },
        "scenarios": scenarios,
    }
    SCENARIOS_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    REVIEW_FILE.write_text(render_review(doc), encoding="utf-8")

    print(f"저장: {SCENARIOS_FILE}")
    print(f"  모자람: 튜닝 {need['tune']} / 평가 {need['test']} → 새로 {len(new)}개 (튜닝 {n_tune} / 평가 {len(new) - n_tune}),"
          f" 조건 부족으로 건너뜀 {skipped}")
    print(f"  전체 {len(scenarios)}개, 검수용: {REVIEW_FILE}")


def render_review(doc: dict) -> str:
    """사람이 보기 쉬운 표. 검수는 검수 지도(ai.scenario_map)에서 하고 결과를 scenarios.json에 반영한다."""
    lines = [
        "# 평가 시나리오 검수표",
        "",
        "검수 기준은 `docs/eval-design.md`의 \"검수 기준\". 검수는 검수 지도(`uv run python -m ai.scenario_map`)에서 한다.",
        "",
        "- ☔ = 비 오는 장소 / 괄호 = 실내 판단 / 후보 수 = 조건(실내·혼합, "
        f"{doc['meta']['max_alt_km']}km 이내, 경로 중복 아님)을 만족하는 장소 수",
        "- 이 문서는 `uv run python -m ai.make_scenarios`로 다시 만들어진다. 직접 고치지 않는다.",
        "",
    ]
    for s in doc["scenarios"]:
        lines.append(f"## {s['id']} · v{s.get('version', 2)} · {s['split']} · {s['review']} · "
                     f"후보 {s['feasible_count']}곳 (실내 {s['feasible_indoor_count']})")
        if s["review_note"]:
            lines.append(f"> {s['review_note']}")
        for st in s["stops"]:
            t = st["visit_at"][11:16]
            mark = " ☔" if st["order"] == s["rain"]["stop_order"] else ""
            lines.append(f"- {t} {st['title']} · {st['content_type']} ({st['indoor'] or '-'}){mark}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
