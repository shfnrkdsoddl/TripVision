"""LLM 심판: 대체지 추천을 채점한다. (docs/eval-design.md "LLM 심판과 직접 대조")

실행 (Server/ai 에서):
    uv run python -m ai.judge --calibrate     # 대조 20건 채점 → 사람 점수와 일치도 (tune / test 따로)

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

from ai.config import settings
from ai.judge_calibration import ITEMS_FILE, JUDGE_DIR, RUBRIC, RUBRIC_VERSION
from ai.llm import LlmError, OpenAIResponses

MODEL = "gpt-5.4"
PROMPT_VERSION = 2
HUMAN_FILE = JUDGE_DIR / "calibration_v2_human.json"
CAL_RESULT_FILE = JUDGE_DIR / f"calibration_v2_judge_p{PROMPT_VERSION}.json"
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


def main() -> None:
    parser = argparse.ArgumentParser(description="LLM 심판")
    parser.add_argument("--calibrate", action="store_true", help="대조 20건 채점 후 사람 점수와 비교")
    args = parser.parse_args()
    if args.calibrate:
        calibrate()
    else:
        parser.error("지금은 --calibrate만 지원한다 (일치도 확인 후 전체 채점 추가)")


if __name__ == "__main__":
    main()
