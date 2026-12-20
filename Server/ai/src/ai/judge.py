"""LLM 심판: 대체지 추천을 채점한다. (docs/eval-design.md "LLM 심판과 직접 대조")

실행 (Server/ai 에서):
    uv run python -m ai.judge --calibrate     # 대조 20건 채점 → 사람 점수와 일치도 (tune / test 따로)
    uv run python -m ai.judge --run b0 b1 b2 lg  # 기준선·LangGraph 유효 추천 전체 채점 (이어서 실행 가능, --token-budget으로 하루 한도 관리)

채점 항목 (루브릭 v2, ai.judge_calibration.RUBRIC)
- 1~5점: 경험 유사도 / 대체지 적합성 / 설명 품질
- 있음·없음: 사실 오류
- 거리·실내는 자동 지표가 재므로 심판은 보지 않는다.

- 심판 모델은 추천 모델(gpt-5.4-mini)과 다른 상위 모델(gpt-5.4)을 쓴다. 같은 모델이 자기 답을 채점하면 후하게 줄 수 있다.
- 심판에게도 추천 방법(B0/B1)은 알려 주지 않는다.
- 점수보다 근거(rationale)를 먼저 쓰게 한다. 근거를 쓴 뒤 점수를 매기면 점수가 근거와 일관된다.
- 프롬프트는 tune 세트만 보고 고친다. 최종 일치도는 test 세트(사람이 심판 점수를 보지 않은 것)로만 발표한다.

v1 (12-01): 비슷함·이유 품질 2항목. 10건 대조에서 비슷함 순위 상관 0.83, 이유 0.27 (결과: calibration_judge.json)
"""
import argparse
import json
import statistics
from pathlib import Path

from ai.collect_places import PLACES_FILE, _read_json
from ai.config import settings
from ai.judge_calibration import ITEMS_FILE, JUDGE_DIR, RUBRIC, RUBRIC_VERSION, RUNS as CAL_RUNS, make_item
from ai.llm import LlmError, OpenAIResponses
from ai.make_scenarios import EVAL_DIR, SCENARIOS_FILE

MODEL = "gpt-5.4"
PROMPT_VERSION = 2
HUMAN_FILE = JUDGE_DIR / "calibration_v2_human.json"
CAL_RESULT_FILE = JUDGE_DIR / f"calibration_v2_judge_p{PROMPT_VERSION}.json"
RUN_RESULT_FILE = JUDGE_DIR / f"baseline_judge_p{PROMPT_VERSION}.json"
# --run으로 채점할 측정 결과. 대조 항목을 만든 b0·b1(CAL_RUNS)에 B2를 더한다.
# CAL_RUNS 자체는 대조 항목 생성에 쓰므로 바꾸지 않는다 (바꾸면 대조 항목이 달라진다).
RUN_FILES = {**CAL_RUNS,
             "b2": EVAL_DIR / "runs" / "20261204-1956_b2_test.json",
             "lg": EVAL_DIR / "runs" / "20261204-2024_lg_test.json",
             "lg2": EVAL_DIR / "runs" / "20261206-1806_lg_test.json"}   # 그래프 2판: 우회 +3km 상한
# 평가 세트 2판(12-07: S10 → S54, 다대씨파크 weak, B1 정렬 고정)으로 다시 잰 결과. 1판 결과와 섞지 않고 따로 채점한다.
RUN_FILES_SET2: dict[str, Path] = {
    "b0": EVAL_DIR / "runs" / "20261207-1928_b0_test_rescored.json",   # 이름 판정 반영 (12-07)
    "b1": EVAL_DIR / "runs" / "20261207-1931_b1_test.json",
    "b2": EVAL_DIR / "runs" / "20261207-1934_b2_test.json",
    "lg2": EVAL_DIR / "runs" / "20261207-1937_lg_test.json",   # 그래프 2판 (거른 후보 전부)
    "lg3": EVAL_DIR / "runs" / "20261207-1940_lg_test.json",   # 그래프 3판 (임베딩 상위 15곳)
    "lg4": EVAL_DIR / "runs" / "20261220-2145_lg_test.json",   # 그래프 4판 (도보 우회 +45분)
}
RUN_SETS = {
    1: (RUN_FILES, RUN_RESULT_FILE),
    2: (RUN_FILES_SET2, JUDGE_DIR / f"set2_judge_p{PROMPT_VERSION}.json"),
}
SCORE_KEYS = list(RUBRIC["scores"])
FLAG_KEYS = list(RUBRIC["flags"])


def system_prompt() -> str:
    lines = ["너는 여행 대체지 추천을 채점하는 심사위원이다.",
             "사용자의 하루 부산 일정 중 한 장소에 비가 예보돼, 시스템이 실내 대체지와 추천 이유를 제시했다.",
             "아래 기준으로 채점한다. 점수는 1~5 정수이고 2와 4는 그 사이다.", ""]
    for k, r in RUBRIC["scores"].items():
        lines += [f"[{k}] {r['name']}: {r['question']}",
                  f"  5: {r['anchors']['5']}", f"  3: {r['anchors']['3']}", f"  1: {r['anchors']['1']}", ""]
    for k, r in RUBRIC["flags"].items():
        lines += [f"[{k}] {r['name']} (true/false): {r['question']}", ""]
    lines += [RUBRIC["note"],
              "rationale에 근거를 한국어 2~3문장으로 먼저 쓰고, 그 뒤에 점수를 매긴다."]
    return "\n".join(lines)


SCHEMA = {
    "type": "object",
    "properties": {
        "rationale": {"type": "string"},
        **{k: {"type": "integer", "enum": [1, 2, 3, 4, 5]} for k in SCORE_KEYS},
        **{k: {"type": "boolean"} for k in FLAG_KEYS},
    },
    "required": ["rationale", *SCORE_KEYS, *FLAG_KEYS],
    "additionalProperties": False,
}


def user_prompt(it: dict) -> str:
    route = "\n".join(f"{r['time']} {r['title']} ({r['type']}){'  ← 비 예보' if r['rain'] else ''}" for r in it["route"])
    o, a = it["original"], it["alternative"]
    return (
        f"[하루 일정]\n{route}\n\n"
        f"[원래 장소] {o['title']} ({o['type']})\n설명: {o['overview'] or '(없음)'}\n\n"
        f"[추천 대체지] {a['title']} ({a['type']})\n설명: {a['overview'] or '(없음)'}\n\n"
        f"[추천 이유]\n{it['reason']}"
    )


def spearman(x: list[float], y: list[float]) -> float | None:
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            for k in range(i, j + 1):
                r[order[k]] = (i + j) / 2 + 1
            i = j + 1
        return r
    rx, ry = ranks(x), ranks(y)
    if statistics.pstdev(rx) == 0 or statistics.pstdev(ry) == 0:
        return None
    return round(statistics.correlation(rx, ry), 3)


def agreement(ids: list[str], human: dict, judge: dict) -> dict:
    out = {}
    for k in SCORE_KEYS:
        h = [human[i][k] for i in ids]
        j = [judge[i][k] for i in ids]
        diff = [jj - hh for hh, jj in zip(h, j)]
        out[k] = {
            "exact": round(sum(1 for d in diff if d == 0) / len(ids), 2),
            "within_1": round(sum(1 for d in diff if abs(d) <= 1) / len(ids), 2),
            "mean_abs_diff": round(statistics.mean(abs(d) for d in diff), 2),
            "mean_bias(judge-human)": round(statistics.mean(diff), 2),
            "spearman": spearman(h, j),
        }
    for k in FLAG_KEYS:
        out[k] = {"agree": round(sum(1 for i in ids if bool(human[i][k]) == bool(judge[i][k])) / len(ids), 2),
                  "human_true": sum(1 for i in ids if human[i][k]), "judge_true": sum(1 for i in ids if judge[i][k])}
    return out


def calibrate() -> None:
    items = json.loads(ITEMS_FILE.read_text(encoding="utf-8"))["items"]
    human = json.loads(HUMAN_FILE.read_text(encoding="utf-8"))["scores"]
    llm = OpenAIResponses(settings.openai_api_key)
    sys_prompt = system_prompt()
    results = {}
    for it in items:
        try:
            out, usage = llm.structured(MODEL, sys_prompt, user_prompt(it), "judge", SCHEMA)
        except LlmError as e:
            print(f"  ! {it['item']}: {e}")
            continue
        results[it["item"]] = {**out, "usage": usage.to_dict()}
        hs = human[it["item"]]
        print(f"  {it['item']} [{it['set']}] " + " · ".join(f"{k} {hs[k]}/{out[k]}" for k in SCORE_KEYS + FLAG_KEYS))

    agree = {}
    for split in ("tune", "test"):
        ids = [it["item"] for it in items if it["set"] == split and it["item"] in results]
        agree[split] = agreement(ids, human, results)
    CAL_RESULT_FILE.write_text(json.dumps({
        "meta": {"model": MODEL, "rubric_version": RUBRIC_VERSION, "prompt_version": PROMPT_VERSION,
                 "system_prompt": sys_prompt},
        "agreement": agree, "results": results,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n저장: {CAL_RESULT_FILE}  (사람/심판 순)")
    for split, a in agree.items():
        print(f"[{split}]")
        for k, v in a.items():
            print(f"  {k}: {v}")


def summarize(results: dict, run_files: dict[str, Path] = RUN_FILES) -> dict:
    """방법별 평균. 대조 결과에 따라 경험 유사도·적합성만 주 지표로 쓴다 (적합성은 상대 비교만)."""
    out = {}
    for method in run_files:
        rows = [r for r in results.values() if r["method"] == method]
        if not rows:
            continue
        out[method] = {"n": len(rows),
                       **{k: round(statistics.mean(r[k] for r in rows), 2) for k in SCORE_KEYS},
                       **{f"{k}_rate": round(sum(1 for r in rows if r[k]) / len(rows), 3) for k in FLAG_KEYS},
                       "tokens": sum(r["usage"]["input_tokens"] + r["usage"]["output_tokens"] for r in rows)}
    return out


def run(methods: list[str], token_budget: int, limit: int | None, eval_set: int = 1) -> None:
    """기준선 결과의 유효 추천을 모두 채점한다. 이미 채점한 건은 건너뛰어 여러 날에 나눠 돌릴 수 있다.

    - 대상은 유효 추천(auto.valid)만: 데이터에 없거나 실내·거리 조건을 어긴 추천은 자동 지표가 이미 잡았고,
      지어낸 장소는 설명글이 없어 사실 오류를 볼 수도 없다.
    - token_budget: 이번 실행에서 쓸 토큰 상한. 하루 무료 한도(gpt-5.4 25만)를 넘지 않게 끊는다.
    """
    run_files, result_file = RUN_SETS[eval_set]
    missing = [m for m in methods if m not in run_files]
    if missing:
        raise SystemExit(f"평가 세트 {eval_set}에 {missing} 측정 파일이 없다 (judge.RUN_FILES_SET2)")
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    scenarios = {s["id"]: s for s in json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"]}
    saved = json.loads(result_file.read_text(encoding="utf-8")) if result_file.exists() else {}
    results = saved.get("results", {})

    todo = []
    for method in methods:
        doc = json.loads(run_files[method].read_text(encoding="utf-8"))
        for c in doc["calls"]:
            for i, r in enumerate(c.get("recs", [])):
                key = f"{method}:{c['scenario']}:r{c['repeat']}:{i}"
                if r["auto"]["valid"] and key not in results:
                    todo.append((key, make_item(method, c, r, scenarios[c["scenario"]], places)))
    if limit is not None:
        todo = todo[:limit]
    print(f"채점할 추천 {len(todo)}건 (이미 채점 {len(results)}건, 이번 토큰 상한 {token_budget:,})")

    llm = OpenAIResponses(settings.openai_api_key)
    sys_prompt = system_prompt()
    used = 0

    def save() -> None:
        result_file.write_text(json.dumps({
            "meta": {"model": MODEL, "rubric_version": RUBRIC_VERSION, "prompt_version": PROMPT_VERSION,
                     "eval_set": eval_set,
                     "runs": {k: v.name for k, v in run_files.items()}, "system_prompt": sys_prompt},
            "summary": summarize(results, run_files), "results": results,
        }, ensure_ascii=False, indent=1), encoding="utf-8")

    for n, (key, it) in enumerate(todo, 1):
        if used >= token_budget:
            print(f"토큰 상한 도달 ({used:,}) → 멈춤. 다시 실행하면 이어서 채점한다.")
            break
        try:
            out, usage = llm.structured(MODEL, sys_prompt, user_prompt(it), "judge", SCHEMA)
        except LlmError as e:
            print(f"  ! {key}: {e}")
            continue
        used += usage.input_tokens + usage.output_tokens
        results[key] = {"method": it["method"], "scenario": it["scenario"], "repeat": it["repeat"],
                        "alternative": it["alternative"]["title"], **out, "usage": usage.to_dict()}
        print(f"  [{n}/{len(todo)}] {key} {it['alternative']['title']} · "
              + " · ".join(f"{k} {out[k]}" for k in SCORE_KEYS + FLAG_KEYS) + f"  (누적 {used:,})")
        if n % 10 == 0:
            save()
    save()
    print(f"\n저장: {result_file}  (이번 실행 토큰 {used:,})")
    for method, s in summarize(results, run_files).items():
        print(f"  {method}: {s}")


def main() -> None:
    parser = argparse.ArgumentParser(description="LLM 심판")
    parser.add_argument("--calibrate", action="store_true", help="대조 20건 채점 후 사람 점수와 비교")
    parser.add_argument("--run", nargs="+", choices=sorted(set(RUN_FILES) | set(RUN_FILES_SET2)),
                        help="기준선 결과의 유효 추천 전체 채점 (예: --run b0 b1)")
    parser.add_argument("--set", type=int, choices=sorted(RUN_SETS), default=1, dest="eval_set",
                        help="평가 세트 판. 2 = 12-07 다시 잰 결과 (결과 파일도 따로)")
    parser.add_argument("--token-budget", type=int, default=200_000, help="이번 실행 토큰 상한 (기본 20만)")
    parser.add_argument("--limit", type=int, help="이번 실행에서 채점할 최대 건수 (시험용)")
    args = parser.parse_args()
    if args.calibrate:
        calibrate()
    elif args.run:
        run(args.run, args.token_budget, args.limit, args.eval_set)
    else:
        parser.error("--calibrate 또는 --run 중 하나를 준다")


if __name__ == "__main__":
    main()
