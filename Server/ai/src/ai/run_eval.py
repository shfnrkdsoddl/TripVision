"""평가 실행: 추천 방법을 평가 시나리오에 돌리고 자동 지표를 잰다. (docs/eval-design.md)

실행 (Server/ai 에서):
    uv run python -m ai.run_eval --method b0 --split tune --limit 2 --repeats 1   # 시험 삼아 조금
    uv run python -m ai.run_eval --method b0 --split test --repeats 3              # 본 측정
    (--method b0 / b1 / b2: docs/eval-design.md "기준선")

- 시나리오는 eval/scenarios.json의 "use": true만 쓴다.
- 결과는 eval/runs/<시각>_<method>_<split>.json에 호출별 원본과 함께 저장한다 (git에 올림).
- 자동 지표: 데이터에 있는가 / 실내·혼합인가 / 5km 이내인가 / 경로 중복이 아닌가 / 우회 거리 / 응답 시간·토큰.
  비슷함·이유 품질(판단 필요)은 LLM 심판이 따로 채점한다.
"""
import argparse
import json
import re
import statistics
import time
from datetime import datetime
from pathlib import Path

from ai import baseline, recommend_graph
from ai.collect_places import DATA_DIR, KST, PLACES_FILE, _read_json
from ai.config import settings
from ai.detour import MAX_DETOUR_MIN, FileWalkTimes, walk_detours
from ai.llm import LlmError, OpenAIResponses
from ai.make_scenarios import EVAL_DIR, LABELS_FILE, SCENARIOS_FILE, detour_km, km
from ai.similar import EMB_MODELS, EmbeddingIndex

RUNS_DIR = EVAL_DIR / "runs"
LCLS_NAMES_FILE = DATA_DIR / "lcls_names.json"
# B0 이름 판정 (사람이 검수). 정확히 일치하지 않는 이름은 여기 판정으로만 연결한다.
NAME_REVIEW_FILE = EVAL_DIR / "b0_name_review.json"


def norm(title: str) -> str:
    """이름 비교용: 괄호 안·'부산'·공백·기호를 뺀다."""
    t = re.sub(r"\(.*?\)|\[.*?\]", "", title)
    t = t.replace("부산광역시", "").replace("부산", "")
    return re.sub(r"[\s·・\-_,.]", "", t)


class NameMatcher:
    """B0가 답한 장소 이름을 스냅샷 장소에 연결한다.

    1. 사람 판정(b0_name_review.json)이 있으면 그것을 따른다.
    2. 없으면 정규화한 이름이 **정확히** 같을 때만 연결한다.
    3. 그래도 없으면 'unreviewed'로 두고 따로 센다. (검수 후 재채점)

    처음에는 한쪽 이름이 다른 쪽에 들어 있으면 연결했지만, '부산'을 뺀 "박물관"·"도서관"끼리 붙어
    기장박물관 → 부산박물관처럼 엉뚱한 곳에 연결됐다. 그래서 부분 일치는 쓰지 않는다.
    """

    def __init__(self, places: dict[str, dict], review: dict[str, dict]) -> None:
        self.places = places
        self.review = review
        self.by_norm: dict[str, list[dict]] = {}
        for p in places.values():
            self.by_norm.setdefault(norm(p["title"]), []).append(p)

    def match(self, title: str, near: dict) -> tuple[dict | None, str]:
        r = self.review.get(title)
        if r:
            if r["verdict"] == "match":
                return self.places.get(r["contentid"]), "reviewed"
            return None, r["verdict"]            # real_not_in_data / fabricated / unsure
        n = norm(title)
        if n and n in self.by_norm:
            return min(self.by_norm[n], key=lambda p: km(p, near)), "exact"
        return None, "unreviewed"


def judge_rec(place: dict | None, scenario: dict, labels: dict, walk: FileWalkTimes | None = None) -> dict:
    """추천 하나의 자동 지표. walk를 주면 도보 우회 시간도 잰다(5km 안의 실내·혼합 장소만 시간표에 있다)."""
    c = scenario["constraints"]
    rain_order = scenario["rain"]["stop_order"]
    rain = scenario["stops"][rain_order]
    if place is None:
        return {"in_data": False, "indoor": None, "indoor_ok": False, "km": None, "distance_ok": False,
                "in_route": False, "detour_km": None, "detour_walk_min": None, "valid": False}
    label = labels.get(place["contentid"])
    indoor = label["indoor"] if label else None   # 음식점·숙박 등 후보 타입이 아니면 None
    d = km(place, rain)
    r = {
        "in_data": True,
        "indoor": indoor,
        "indoor_ok": indoor in c["allowed_indoor"],
        "km": round(d, 2),
        "distance_ok": d <= c["max_distance_km"],
        "in_route": place["contentid"] in c["exclude_contentids"],
        "detour_km": round(detour_km(scenario["stops"], rain_order, place), 2),
    }
    try:
        r["detour_walk_min"] = round(walk_detours(scenario, [place], walk)[0], 1) if walk else None
    except KeyError:
        r["detour_walk_min"] = None
    r["valid"] = r["in_data"] and r["indoor_ok"] and r["distance_ok"] and not r["in_route"]
    return r


def summarize(calls: list[dict]) -> dict:
    recs = [r for c in calls if "recs" in c for r in c["recs"]]
    ok_calls = [c for c in calls if "recs" in c]
    n = len(recs)

    def rate(key, want=True):
        return round(sum(1 for r in recs if r["auto"][key] == want) / n, 3) if n else None

    valid = [r for r in recs if r["auto"]["valid"]]
    walks = [r["auto"]["detour_walk_min"] for r in valid if r["auto"].get("detour_walk_min") is not None]
    usages = [c["usage"] for c in ok_calls]

    def match_rate(kind):
        return round(sum(1 for r in recs if r["match"] == kind) / n, 3) if n else None

    return {
        "calls": len(calls),
        "errors": len(calls) - len(ok_calls),
        "recommendations": n,
        "recs_per_call_ok": round(sum(1 for c in ok_calls if len(c["recs"]) == baseline.N_RECS) / len(ok_calls), 3) if ok_calls else None,
        "not_in_data_rate": rate("in_data", False),
        "fabricated_rate": match_rate("fabricated"),             # 실제로 없는 장소 (사람 판정)
        "real_not_in_data_rate": match_rate("real_not_in_data"),  # 실제로 있지만 데이터에 없음
        "unreviewed": sum(1 for r in recs if r["match"] in ("unreviewed", "unsure")),
        # 위반율은 모두 '전체 추천' 대비. 데이터에 없는 추천은 실내·거리를 잴 수 없어 위반으로 세지 않는다 (not_in_data_rate로 따로 셈)
        "indoor_violation_rate": round(sum(1 for r in recs if r["auto"]["in_data"] and not r["auto"]["indoor_ok"]) / n, 3) if n else None,
        "distance_violation_rate": round(sum(1 for r in recs if r["auto"]["in_data"] and not r["auto"]["distance_ok"]) / n, 3) if n else None,
        "in_route_rate": rate("in_route", True),
        "valid_rate": round(len(valid) / n, 3) if n else None,
        "detour_km_mean_valid": round(statistics.mean(r["auto"]["detour_km"] for r in valid), 2) if valid else None,
        # 유효 추천의 도보 우회 시간 (분모 = walk_measured). 4판은 상한 45분, 2곳이 안 되는 지역만 넘을 수 있다
        "walk_measured": len(walks),
        "detour_walk_min_mean_valid": round(statistics.mean(walks), 1) if walks else None,
        "detour_walk_min_median_valid": round(statistics.median(walks), 1) if walks else None,
        "detour_walk_min_max_valid": max(walks) if walks else None,
        "detour_over_30min": sum(1 for m in walks if m > 30),
        "detour_over_limit": sum(1 for m in walks if m > MAX_DETOUR_MIN),
        "seconds_mean": round(statistics.mean(u["seconds"] for u in usages), 2) if usages else None,
        "input_tokens_mean": round(statistics.mean(u["input_tokens"] for u in usages)) if usages else None,
        "output_tokens_mean": round(statistics.mean(u["output_tokens"] for u in usages)) if usages else None,
        "reasoning_tokens_total": sum(u["reasoning_tokens"] for u in usages),
        "cached_tokens_total": sum(u["cached_tokens"] for u in usages),
        **graph_summary(ok_calls),
    }


def graph_summary(ok_calls: list[dict]) -> dict:
    """LangGraph(lg)만: 재시도와 후보 수. 기준선(B0~B2)에는 없는 값이라 빈 dict."""
    g = [c["graph"] for c in ok_calls if "graph" in c]
    if not g:
        return {}
    return {
        "attempts_mean": round(statistics.mean(x["attempts"] for x in g), 2),
        "retry_rate": round(sum(1 for x in g if x["attempts"] > 1) / len(g), 3),       # 재시도가 한 번이라도 있었던 비율
        "gave_up_rate": round(sum(1 for x in g if x["final_errors"]) / len(g), 3),     # 재시도 후에도 문제가 남은 비율
        "candidates_mean": round(statistics.mean(x["candidates"] for x in g), 1),
        "shown_mean": round(statistics.mean(x.get("shown", x["candidates"]) for x in g), 1),
    }


def run_graph(graph, scenario: dict) -> tuple[dict, dict, dict]:
    """그래프를 한 번 돌려 (기준선과 같은 모양의 답, 합친 사용량, 그래프 기록)을 돌려준다.

    - 답은 검증을 통과한 추천(accepted)만이다. 재시도 후에도 실패하면 2곳보다 적을 수 있다 (recs_per_call_ok로 센다).
    - 사용량은 LLM 호출을 모두 더하고, 응답 시간은 그래프 전체의 실제 걸린 시간이다.
    """
    start = time.perf_counter()
    state = graph.invoke({"scenario": scenario})
    seconds = round(time.perf_counter() - start, 2)
    us = [c["usage"] for c in state.get("calls", [])]
    usage = {"model": recommend_graph.MODEL, "seconds": seconds, "llm_calls": len(us),
             **{k: sum(u[k] for u in us) for k in ("input_tokens", "cached_tokens", "output_tokens", "reasoning_tokens")}}
    # candidates = 거른 뒤 전체(1·2판 기록과 같은 뜻), shown = LLM에 준 수(3판은 상위 15곳)
    record = {"attempts": state.get("attempts", 0), "candidates": state.get("pool", len(state["candidates"])),
              "shown": len(state["candidates"]), "graph_version": state.get("graph_version"),
              "final_errors": state.get("errors", []), "calls": state.get("calls", []),
              "timings": state.get("timings", [])}
    return {"recommendations": state.get("accepted", [])}, usage, record


def main() -> None:
    parser = argparse.ArgumentParser(description="대체지 추천 평가")
    parser.add_argument("--method", choices=["b0", "b1", "b2", "lg"], help="새로 측정할 때 필요 (--rescore면 생략)")
    parser.add_argument("--split", choices=["tune", "test"], default="tune")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--limit", type=int, default=None, help="시나리오 수 제한 (시험용)")
    parser.add_argument("--graph", type=int, choices=[2, 3, 4], default=recommend_graph.GRAPH_VERSION,
                        help="lg의 그래프 판. 4 = 3판 + 도보 우회 +45분, 3 = 임베딩 유사도 상위 15곳, 2 = 거른 후보 전부")
    parser.add_argument("--rescore", default=None, help="저장된 실행 결과를 LLM 호출 없이 다시 채점 (B0 이름 판정 반영)")
    args = parser.parse_args()

    sdoc = json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    ldoc = _read_json(LABELS_FILE, {})
    labels = ldoc["labels"]
    names = _read_json(LCLS_NAMES_FILE, {})
    if ldoc["meta"]["snapshot_collected_at"] != sdoc["meta"]["snapshot_collected_at"]:
        raise SystemExit("시나리오와 실내 판단의 스냅샷이 다르다.")
    matcher = NameMatcher(places, _read_json(NAME_REVIEW_FILE, {}).get("names", {}))

    walk = FileWalkTimes.load()
    if args.rescore:
        rescore(args.rescore, sdoc, places, labels, matcher, walk)
        return
    if not args.method:
        parser.error("--method가 필요하다")

    scenarios = [s for s in sdoc["scenarios"] if s.get("use") and s["split"] == args.split]
    if args.limit:
        scenarios = scenarios[: args.limit]
    llm = OpenAIResponses(settings.openai_api_key)
    print(f"{args.method} · {args.split} {len(scenarios)}개 × {args.repeats}회 ({baseline.MODEL})")

    graph = None
    if args.method == "lg":
        emb = EmbeddingIndex.load(EMB_MODELS[recommend_graph.SHORTLIST_METHOD]) if args.graph >= 3 else None
        graph = recommend_graph.build_graph(llm, places, labels, names, emb, walk if args.graph == 4 else None)
    calls = []
    for s in scenarios:
        rain = s["stops"][s["rain"]["stop_order"]]
        if args.method == "lg":
            user = schema = None
        elif args.method == "b0":
            user, schema = baseline.user_prompt_b0(s), baseline.SCHEMA_B0
            cands = None
        else:
            cands = baseline.b1_candidates(s, places, set(labels), names)
            if args.method == "b1":
                user = baseline.user_prompt_b1(s, cands)
            else:
                user = baseline.user_prompt_b2(s, cands, places)
            schema = baseline.SCHEMA_B1
        for rep in range(args.repeats):
            call = {"scenario": s["id"], "repeat": rep}
            try:
                if graph is not None:
                    out, usage, call["graph"] = run_graph(graph, s)
                else:
                    out, u = llm.structured(baseline.MODEL, baseline.SYSTEM_PROMPT, user, "alternatives", schema)
                    usage = u.to_dict()
            except (LlmError, OSError) as e:
                call["error"] = str(e)
                calls.append(call)
                print(f"  ! {s['id']}#{rep}: {e}")
                continue
            recs = []
            for r in out["recommendations"][: baseline.N_RECS]:
                if args.method == "b0":
                    place, how = matcher.match(r["title"], rain)
                else:
                    place = places.get(r.get("id", ""))
                    how = "id" if place else "none"
                recs.append({
                    "answer": r,
                    "match": how,
                    "contentid": place["contentid"] if place else None,
                    "matched_title": place["title"] if place else None,
                    "auto": judge_rec(place, s, labels, walk),
                })
            call.update({"usage": usage, "returned": len(out["recommendations"]), "recs": recs})
            calls.append(call)
            ok = sum(1 for r in recs if r["auto"]["valid"])
            tries = f" (시도 {call['graph']['attempts']})" if "graph" in call else ""
            print(f"  {s['id']}#{rep}: 유효 {ok}/{len(recs)}{tries} · " + " / ".join(
                f"{r['answer']['title']}{'' if r['auto']['valid'] else ' ✗'}" for r in recs))

    summary = summarize(calls)
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(KST).strftime("%Y%m%d-%H%M")
    out_file = RUNS_DIR / f"{stamp}_{args.method}_{args.split}.json"
    out_file.write_text(json.dumps({
        "meta": {
            "method": args.method, "split": args.split, "repeats": args.repeats, "limit": args.limit,
            "model": baseline.MODEL, "prompt_version": baseline.PROMPT_VERSION, "n_recs": baseline.N_RECS,
            "b1_max_candidates": baseline.B1_MAX_CANDIDATES if args.method in ("b1", "b2") else None,
            "b2_overview_chars": baseline.B2_OVERVIEW_CHARS if args.method in ("b2", "lg") else None,
            "graph_version": args.graph if args.method == "lg" else None,
            "shortlist": {"k": recommend_graph.SHORTLIST_K, "method": recommend_graph.SHORTLIST_METHOD}
                         if args.method == "lg" and args.graph >= 3 else None,
            "max_detour_walk_min": MAX_DETOUR_MIN if args.method == "lg" and args.graph == 4 else None,
            "max_attempts": recommend_graph.MAX_ATTEMPTS if args.method == "lg" else None,
            "scenario_version": sdoc["meta"]["version"], "snapshot": sdoc["meta"]["snapshot_collected_at"],
            "labels_created_at": ldoc["meta"]["created_at"], "run_at": datetime.now(KST).isoformat(timespec="seconds"),
        },
        "summary": summary,
        "calls": calls,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n저장: {out_file}")
    for k, v in summary.items():
        print(f"  {k}: {v}")


def rescore(path: str, sdoc: dict, places: dict, labels: dict, matcher: NameMatcher,
            walk: FileWalkTimes) -> None:
    """LLM 답은 그대로 두고 매칭·지표만 다시 계산한다. 원본은 두고 _rescored 파일로 저장한다."""
    src = Path(path)
    doc = json.loads(src.read_text(encoding="utf-8"))
    by_id = {s["id"]: s for s in sdoc["scenarios"]}
    for c in doc["calls"]:
        s = by_id[c["scenario"]]
        rain = s["stops"][s["rain"]["stop_order"]]
        for r in c.get("recs", []):
            if doc["meta"]["method"] == "b0":
                place, how = matcher.match(r["answer"]["title"], rain)
            else:
                place = places.get(r["answer"].get("id", ""))
                how = "id" if place else "none"
            r.update({"match": how, "contentid": place["contentid"] if place else None,
                      "matched_title": place["title"] if place else None, "auto": judge_rec(place, s, labels, walk)})
    doc["summary_before_rescore"] = doc.get("summary_before_rescore", doc["summary"])
    doc["summary"] = summarize(doc["calls"])
    doc["meta"]["rescored_at"] = datetime.now(KST).isoformat(timespec="seconds")
    doc["meta"]["name_review"] = str(NAME_REVIEW_FILE.name)
    out = src.with_name(src.stem.replace("_rescored", "") + "_rescored.json")
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {out}")
    for k in doc["summary"]:
        print(f"  {k}: {doc['summary_before_rescore'].get(k)} → {doc['summary'][k]}")


if __name__ == "__main__":
    main()
