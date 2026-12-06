"""대체 후보의 실내 여부를 판단해 data/indoor_labels.json에 저장한다.

실행 (Server/ai 에서):
    uv run python -m ai.classify_indoor --dry-run     # 규칙 결과 건수만 (LLM 호출 없음)
    uv run python -m ai.classify_indoor --limit 10    # 애매한 곳 10건만 LLM으로
    uv run python -m ai.classify_indoor               # 애매한 곳 전부

1. 분류 코드 규칙(indoor_rules)으로 실내 / 야외 / 애매를 나눈다.
2. 애매한 곳만 LLM이 이름·분류·설명글을 읽고 indoor / outdoor / mixed로 판단한다.
   결과는 캐시에 저장해 다시 실행해도 같은 장소는 다시 부르지 않는다.
3. 직접 검수한 장소(review/indoor_manual.json)는 사람 판단으로 덮어쓴다. (source: manual)
   같은 파일의 weak 목록에 있는 장소는 분류 코드와 상관없이 weak로 표시한다(12-06, 다대씨파크).
- 장소 스냅샷(places_busan.json)은 읽기만 한다. 측정은 같은 스냅샷으로 해야 하기 때문이다.
"""
import argparse
import json
from collections import Counter
from datetime import datetime

from ai.collect_places import DATA_DIR, KST, PLACES_FILE, _read_json, _write_json
from ai.config import settings
from ai.indoor_rules import is_excluded, is_weak, rule_label
from ai.llm import LlmError, OpenAIResponses

LCLS_NAMES_FILE = DATA_DIR / "lcls_names.json"
LLM_CACHE_FILE = DATA_DIR / "indoor_llm_cache.json"
LABELS_FILE = DATA_DIR / "indoor_labels.json"
# 직접 검수 결과. 사람이 만든 작은 기준 데이터라 git에 올린다 (data/와 달리 다시 받을 수 없음).
MANUAL_FILE = DATA_DIR.parent / "review" / "indoor_manual.json"

MODEL = "gpt-5.4-mini"
OVERVIEW_MAX_CHARS = 800  # 설명글이 길면 앞부분만 보낸다 (토큰 절약)

# 프롬프트를 바꾸면 버전을 올린다. 캐시의 버전이 다르면 다시 분류한다.
#   v1 (11-30): "주요 관람·활동 대부분"이 실내인가  ← 사용 중
#   v2 (11-30, 쓰지 않음): "그곳에 가는 주된 목적"이 실내인가 + 예시(전망·거리 → 야외).
#       새 검수 표본에서 v1과 3단계 일치가 같고(15/25), 후보 여부 일치는 더 낮았다(16 vs 18/25).
#       예시를 지나치게 일반화해 부산타워(실내 전망대)를 야외로 판단했다. (docs/data-notes.md)
PROMPT_VERSION = 1

SYSTEM_PROMPT = """너는 부산 관광지 데이터를 분류한다.
비가 오는 날 여행 일정을 대신할 장소를 찾기 위해, 장소가 실내인지 판단한다.

- indoor: 방문객이 하는 주요 관람·활동 대부분을 지붕 아래에서 할 수 있다.
- outdoor: 주요 관람·활동이 야외에서 이루어진다.
- mixed: 실내 공간이 의미 있게 있지만 야외 관람의 비중도 크다. (예: 실내 전시관이 있는 야외 공원)

판단은 장소 이름, 분류, 설명글에 근거한다. 설명글에 근거가 없으면 이름과 분류로 가장 그럴듯하게 판단한다.
reason은 판단 근거를 한국어 한 문장으로 쓴다."""

SCHEMA = {
    "type": "object",
    "properties": {
        "indoor": {"type": "string", "enum": ["indoor", "outdoor", "mixed"]},
        "reason": {"type": "string"},
    },
    "required": ["indoor", "reason"],
    "additionalProperties": False,
}


def user_prompt(place: dict, names: dict[str, str]) -> str:
    overview = (place.get("overview") or "").strip()
    if len(overview) > OVERVIEW_MAX_CHARS:
        overview = overview[:OVERVIEW_MAX_CHARS] + "…"
    return (
        f"이름: {place['title']}\n"
        f"타입: {place['content_type']}\n"
        f"분류: {names.get(place['lcls2'] or '', '?')} > {names.get(place['lcls3'] or '', '?')}\n"
        f"설명글: {overview or '(없음)'}"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="대체 후보 실내 판단")
    parser.add_argument("--dry-run", action="store_true", help="규칙 결과만 보고 LLM은 부르지 않는다")
    parser.add_argument("--limit", type=int, default=None, help="이번 실행에서 LLM으로 판단할 최대 건수")
    args = parser.parse_args()

    snapshot = _read_json(PLACES_FILE, None)
    if snapshot is None:
        raise SystemExit(f"{PLACES_FILE}가 없다. 먼저 장소 데이터를 준비한다.")
    names: dict[str, str] = _read_json(LCLS_NAMES_FILE, {})
    places = [p for p in snapshot["places"] if p["role"] == "candidate"]
    excluded = [p for p in places if is_excluded(p)]
    candidates = [p for p in places if not is_excluded(p)]

    rule = {p["contentid"]: rule_label(p) for p in candidates}
    ambiguous = [p for p in candidates if rule[p["contentid"]] == "ambiguous"]
    print(f"스냅샷 {snapshot['meta']['collected_at']}: 후보 {len(places)}건 중 제외 {len(excluded)}건 → {len(candidates)}건")
    print(f"  규칙: {dict(Counter(rule.values()))}")

    # 프롬프트 버전이 다른 캐시는 쓰지 않는다 (버전 표시가 없으면 v1)
    cache: dict[str, dict] = {
        k: v for k, v in _read_json(LLM_CACHE_FILE, {}).items() if v.get("prompt_version", 1) == PROMPT_VERSION
    }
    todo = [p for p in ambiguous if p["contentid"] not in cache]
    if args.limit is not None:
        todo = todo[: args.limit]
    print(f"  LLM: 애매 {len(ambiguous)}건, 캐시 {len(ambiguous) - len([p for p in ambiguous if p['contentid'] not in cache])}건, 이번 호출 {0 if args.dry_run else len(todo)}건 ({MODEL})")
    if args.dry_run:
        return

    if todo:
        llm = OpenAIResponses(settings.openai_api_key)
        for i, p in enumerate(todo, 1):
            try:
                result, usage = llm.structured(MODEL, SYSTEM_PROMPT, user_prompt(p, names), "indoor_label", SCHEMA)
            except (LlmError, OSError) as e:
                print(f"  ! 중단 ({p['title']}): {e}")
                break
            cache[p["contentid"]] = {**result, "prompt_version": PROMPT_VERSION, "usage": usage.to_dict()}
            if i % 20 == 0:
                _write_json(LLM_CACHE_FILE, cache)
                print(f"    {i}/{len(todo)}")
        _write_json(LLM_CACHE_FILE, cache)

    manual_doc = _read_json(MANUAL_FILE, {})
    manual: dict[str, dict] = manual_doc.get("labels", {})
    manual_weak: dict[str, dict] = manual_doc.get("weak", {})
    labels, pending = {}, 0
    for p in candidates:
        cid = p["contentid"]
        if rule[cid] != "ambiguous":
            labels[cid] = {"indoor": rule[cid], "source": "rule"}
        elif cid in cache:
            labels[cid] = {"indoor": cache[cid]["indoor"], "source": "llm", "reason": cache[cid]["reason"]}
        else:
            labels[cid] = {"indoor": "ambiguous", "source": "pending"}
            pending += 1
        if cid in manual:
            # 직접 검수한 장소는 사람 판단을 쓴다. 규칙·LLM 결과는 비교용으로 남긴다.
            labels[cid] = {"indoor": manual[cid]["indoor"], "source": "manual", "auto": labels[cid]["indoor"]}
        labels[cid].update(title=p["title"], lcls3=p["lcls3"], weak=is_weak(p) or cid in manual_weak)

    used = [cache[p["contentid"]]["usage"] for p in ambiguous if p["contentid"] in cache]
    tokens = {k: sum(u[k] for u in used) for k in ("input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens")}
    final = Counter(v["indoor"] for v in labels.values())
    _write_json(LABELS_FILE, {
        "meta": {
            "created_at": datetime.now(KST).isoformat(timespec="seconds"),
            "snapshot_collected_at": snapshot["meta"]["collected_at"],
            "model": MODEL,
            "prompt_version": PROMPT_VERSION,
            "excluded": len(excluded),
            "candidates": len(candidates),
            "rule_counts": dict(Counter(rule.values())),
            "final_counts": dict(final),
            "weak": sum(1 for v in labels.values() if v["weak"]),
            "source_counts": dict(Counter(v["source"] for v in labels.values())),
            "manual_changed": sum(1 for v in labels.values() if v["source"] == "manual" and v["auto"] != v["indoor"]),
            "llm_calls": len(used),
            "llm_tokens": tokens,
            "llm_seconds_avg": round(sum(u["seconds"] for u in used) / len(used), 2) if used else None,
        },
        "labels": labels,
    })
    print(f"\n저장: {LABELS_FILE}")
    print(f"  최종: {dict(final)} / weak {sum(1 for v in labels.values() if v['weak'])}건 / 남은 애매 {pending}건")
    print(f"  LLM 누적 {len(used)}회, 토큰 {tokens}")


if __name__ == "__main__":
    main()
