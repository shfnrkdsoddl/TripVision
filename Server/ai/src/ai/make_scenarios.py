"""평가 시나리오 자동 생성.

실행 (Server/ai 에서):
    uv run python -m ai.make_scenarios            # eval/scenarios.json + eval/scenarios_review.md

설계 (docs/eval-design.md)
- 시나리오 = 부산 하루 경로(장소 4곳 + 방문 시각) + "비가 오는 장소" 1곳 + 조건.
- 비는 실시간 예보가 아니라 **시나리오에 고정**한다. 예보는 매일 바뀌어서, 실시간으로 조회하면
  같은 평가를 다시 돌려도 결과가 달라진다. 비 예보 판단(kma.py)은 따로 테스트한다.
- 정답은 장소 목록이 아니라 **조건**(실내·혼합, 거리, 경로 중복 아님)으로 정의한다.
  좋은 대체지가 여러 곳일 수 있어서, 조건을 만족하면 모두 인정한다.
- 고정 난수(SEED)로 만들어 같은 스냅샷이면 언제 실행해도 같은 시나리오가 나온다.
- 생성 후 사람이 검수한다(review: pending → keep/drop). 검수 결과는 이 파일에 직접 고친다.
"""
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

SCENARIO_VERSION = 2      # 생성 규칙을 바꾸면 올린다 (검수 지도의 저장 키도 바뀐다)
#   v1 (12-01): 경유지를 비 오는 장소 6km 이내에서만 뽑음 → 한 곳만 동떨어지거나 왕복하는 경로가 나옴 (S03)
#   v2 (12-01): 한 구간 4km 이내 + 왕복 금지(가장 짧은 순서 대비 1.3배 이하) 추가
SEED = 20261201
N_SCENARIOS = 36          # 검수에서 빠질 것을 감안해 30개보다 넉넉히
TUNE_RATIO = 1 / 3        # 튜닝 : 평가 = 1 : 2  (목표 10 : 20)
MAX_ALT_KM = 5.0          # 대체지는 비 오는 장소에서 이 거리 안
ROUTE_RADIUS_KM = 4.0     # 경로의 다른 장소는 비 오는 장소에서 이 거리 안
MAX_LEG_KM = 4.0          # 연속한 두 장소(한 구간) 사이 거리 상한
MIN_LEG_KM = 0.3          # 사실상 같은 곳(예: 해수욕장과 바로 옆 거리)을 연달아 넣지 않는다
MAX_ZIGZAG = 1.3          # 전체 이동 거리 ≤ 같은 장소를 가장 짧은 순서로 돌 때 × 이 값 (왕복 금지)
TRIES_PER_TARGET = 60     # 조건을 만족하는 경로를 찾을 때까지 다시 뽑는 횟수
MIN_FEASIBLE = 3          # 조건을 만족하는 후보가 이보다 적으면 그 시나리오는 만들지 않는다
TRIP_DATE = datetime(2026, 12, 12, tzinfo=timezone(timedelta(hours=9)))  # 날짜는 평가에 영향 없음
VISIT_TIMES = [(10, 0), (13, 0), (15, 30), (18, 30)]   # 마지막은 저녁 식사

ALLOWED_INDOOR = ["indoor", "mixed"]     # 비 오는 날 후보 (mixed는 순위만 낮게)


def km(a: dict, b: dict) -> float:
    """두 장소 사이 직선거리(km, 하버사인)."""
    r = 6371.0
    la1, lo1, la2, lo2 = map(math.radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def path_km(stops: list[dict]) -> float:
    return sum(km(a, b) for a, b in zip(stops, stops[1:]))


def route_ok(ordered: list[dict]) -> bool:
    """한 구간 거리와 왕복 여부로 현실적인 동선인지 본다. (저녁 식사는 마지막에 고정)"""
    legs = [km(a, b) for a, b in zip(ordered, ordered[1:])]
    if max(legs) > MAX_LEG_KM or min(legs) < MIN_LEG_KM:
        return False
    sights, dinner = ordered[:-1], ordered[-1]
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
    places_doc = _read_json(PLACES_FILE, None)
    labels_doc = _read_json(LABELS_FILE, None)
    if not places_doc or not labels_doc:
        raise SystemExit("data/places_busan.json, data/indoor_labels.json이 필요하다.")
    if labels_doc["meta"]["snapshot_collected_at"] != places_doc["meta"]["collected_at"]:
        raise SystemExit("실내 판단 결과와 장소 스냅샷의 기준 시각이 다르다.")

    places = {p["contentid"]: p for p in places_doc["places"] if p["lat"] and p["lon"]}
    labels = labels_doc["labels"]
    rng = random.Random(SEED)

    # 비 오는 장소 후보: 확실한 야외 + 여행지로 약하지 않음 + 관광지/레포츠
    targets = [
        places[c] for c, v in labels.items()
        if c in places and v["indoor"] == "outdoor" and not v.get("weak")
        and places[c]["content_type_id"] in (12, 28)
    ]
    # 비 오는 날 대체 후보 (조건 판정용)
    alts = [places[c] for c, v in labels.items() if c in places and v["indoor"] in ALLOWED_INDOOR]
    # 경로의 다른 장소: 대체 후보 타입 전부(제외 900건 빼고) / 저녁은 음식점
    sights = [places[c] for c in labels if c in places]
    restaurants = [p for p in places.values() if p["content_type_id"] == 39]

    # 유형이 고르게 섞이도록 분류 코드 앞 4자리(예: VE03 공원, NA02 해안)로 묶어 돌아가며 뽑는다
    groups: dict[str, list[dict]] = defaultdict(list)
    for t in targets:
        groups[t["lcls3"][:4]].append(t)
    for g in groups.values():
        rng.shuffle(g)
    order = sorted(groups, key=lambda k: -len(groups[k]))

    scenarios, used_targets, skipped = [], set(), 0
    while len(scenarios) < N_SCENARIOS and any(groups.values()):
        for g in order:
            if len(scenarios) >= N_SCENARIOS or not groups[g]:
                continue
            target = groups[g].pop()
            near_sights = [p for p in sights if p["contentid"] != target["contentid"] and km(p, target) <= ROUTE_RADIUS_KM]
            near_food = [p for p in restaurants if km(p, target) <= ROUTE_RADIUS_KM]
            if len(near_sights) < 2 or not near_food:
                skipped += 1
                continue

            # 동선 조건(한 구간 4km, 왕복 금지)을 만족하는 경로를 찾을 때까지 다시 뽑는다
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
            scenarios.append({
                "id": f"S{len(scenarios) + 1:02d}",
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
            used_targets.add(target["contentid"])

    # 튜닝/평가 나누기: 섞은 뒤 앞 1/3을 튜닝용으로
    ids = [s["id"] for s in scenarios]
    rng.shuffle(ids)
    n_tune = round(len(ids) * TUNE_RATIO)
    tune = set(ids[:n_tune])
    for s in scenarios:
        s["split"] = "tune" if s["id"] in tune else "test"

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
            "min_leg_km": MIN_LEG_KM,
            "max_zigzag": MAX_ZIGZAG,
            "count": len(scenarios),
            "tune": n_tune,
            "test": len(scenarios) - n_tune,
            "skipped_infeasible": skipped,
        },
        "scenarios": scenarios,
    }
    SCENARIOS_FILE.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    REVIEW_FILE.write_text(render_review(doc), encoding="utf-8")

    print(f"저장: {SCENARIOS_FILE}")
    print(f"  시나리오 {len(scenarios)}개 (튜닝 {n_tune} / 평가 {len(scenarios) - n_tune}), 조건 부족으로 건너뜀 {skipped}")
    print(f"  검수용: {REVIEW_FILE}")


def render_review(doc: dict) -> str:
    """사람이 검수하기 쉬운 표. 판단은 scenarios.json의 review/review_note에 적는다."""
    lines = [
        "# 평가 시나리오 검수표",
        "",
        "자동 생성된 시나리오를 보고 **현실적인 여행 경로인지**만 판단한다.",
        "어색하면 `scenarios.json`에서 해당 시나리오의 `review`를 `drop`으로, 괜찮으면 `keep`으로 바꾸고 이유는 `review_note`에 쓴다.",
        "",
        "- ☔ = 비 오는 장소 / 괄호 = 실내 판단 / 후보 수 = 조건(실내·혼합, "
        f"{doc['meta']['max_alt_km']}km 이내, 경로 중복 아님)을 만족하는 장소 수",
        "- 이 문서는 `uv run python -m ai.make_scenarios`로 다시 만들어진다. 직접 고치지 않는다.",
        "",
    ]
    for s in doc["scenarios"]:
        lines.append(f"## {s['id']} · {s['split']} · 후보 {s['feasible_count']}곳 (실내 {s['feasible_indoor_count']})")
        for st in s["stops"]:
            t = st["visit_at"][11:16]
            mark = " ☔" if st["order"] == s["rain"]["stop_order"] else ""
            lines.append(f"- {t} {st['title']} · {st['content_type']} ({st['indoor'] or '-'}){mark}")
        lines.append("")
    return "\n".join(lines)


if __name__ == "__main__":
    main()
