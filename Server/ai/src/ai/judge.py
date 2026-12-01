"""LLM 심판: 대체지 추천의 '비슷함'과 '이유 품질'을 1~5점으로 채점한다. (docs/eval-design.md)

실행 (Server/ai 에서):
    uv run python -m ai.judge --calibrate     # 대조 10건 채점 → 사람 점수와 일치도

- 심판 모델은 추천 모델(gpt-5.4-mini)과 다른 상위 모델(gpt-5.4)을 쓴다. 같은 모델이 자기 답을 채점하면 후하게 줄 수 있다.
- 심판에게도 추천 방법(B0/B1)은 알려 주지 않는다.
- 점수보다 근거(rationale)를 먼저 쓰게 한다. 근거를 쓴 뒤 점수를 매기면 점수가 근거와 일관된다.
"""
import argparse
import json
import statistics

from ai.config import settings
from ai.judge_calibration import ITEMS_FILE, JUDGE_DIR, RUBRIC
from ai.llm import LlmError, OpenAIResponses

MODEL = "gpt-5.4"
PROMPT_VERSION = 1
HUMAN_FILE = JUDGE_DIR / "calibration_human.json"
CAL_RESULT_FILE = JUDGE_DIR / "calibration_judge.json"


def system_prompt() -> str:
    lines = ["너는 여행 대체지 추천을 채점하는 심사위원이다.",
             "사용자의 하루 부산 일정 중 한 장소에 비가 예보돼, 시스템이 실내 대체지와 추천 이유를 제시했다.",
             "아래 기준으로 1~5점(정수)을 매긴다. 2와 4는 그 사이다.", ""]
    for k in ("similarity", "reason"):
        r = RUBRIC[k]
        lines += [f"[{k}] {r['name']}: {r['question']}",
                  f"  5: {r['anchors']['5']}", f"  3: {r['anchors']['3']}", f"  1: {r['anchors']['1']}", ""]
    lines += [RUBRIC["note"],
              "추천 이유에 장소 설명글과 맞지 않는 내용(없는 시설·잘못된 사실)이 있으면 reason을 낮게 준다.",
              "rationale에 근거를 한국어 2~3문장으로 먼저 쓰고, 그 뒤에 점수를 매긴다."]
    return "\n".join(lines)


SCHEMA = {
    "type": "object",
    "properties": {
        "rationale": {"type": "string"},
        "similarity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "reason": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
    },
    "required": ["rationale", "similarity", "reason"],
    "additionalProperties": False,
}


def user_prompt(it: dict) -> str:
    route = "\n".join(f"{r['time']} {r['title']} ({r['type']}){'  ← 비 예보' if r['rain'] else ''}" for r in it["route"])
    o, a = it["original"], it["alternative"]
    return (
        f"[하루 일정]\n{route}\n\n"
        f"[원래 장소] {o['title']} ({o['type']})\n설명: {o['overview'] or '(없음)'}\n\n"
        f"[추천 대체지] {a['title']} ({a['type']}) · 원래 장소에서 {it['km']}km · 동선 우회 {it['detour_km']:+}km\n"
        f"설명: {a['overview'] or '(없음)'}\n\n"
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


def agreement(human: dict, judge: dict, key: str) -> dict:
    ids = sorted(human)
    h = [human[i][key] for i in ids]
    j = [judge[i][key] for i in ids]
    diff = [jj - hh for hh, jj in zip(h, j)]
    return {
        "exact": round(sum(1 for d in diff if d == 0) / len(ids), 2),
        "within_1": round(sum(1 for d in diff if abs(d) <= 1) / len(ids), 2),
        "mean_abs_diff": round(statistics.mean(abs(d) for d in diff), 2),
        "mean_bias(judge-human)": round(statistics.mean(diff), 2),
        "spearman": spearman(h, j),
    }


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
        print(f"  {it['item']} ({it['method']}) 비슷함 사람 {hs['similarity']} / 심판 {out['similarity']}"
              f" · 이유 사람 {hs['reason']} / 심판 {out['reason']}")

    agree = {k: agreement({i: human[i] for i in results}, results, k) for k in ("similarity", "reason")}
    CAL_RESULT_FILE.write_text(json.dumps({
        "meta": {"model": MODEL, "prompt_version": PROMPT_VERSION, "system_prompt": sys_prompt},
        "agreement": agree, "results": results,
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n저장: {CAL_RESULT_FILE}")
    for k, v in agree.items():
        print(f"  {k}: {v}")


def main() -> None:
    parser = argparse.ArgumentParser(description="LLM 심판")
    parser.add_argument("--calibrate", action="store_true", help="대조 10건 채점 후 사람 점수와 비교")
    args = parser.parse_args()
    if args.calibrate:
        calibrate()
    else:
        parser.error("지금은 --calibrate만 지원한다 (일치도 확인 후 전체 채점 추가)")


if __name__ == "__main__":
    main()
