"""후보 추리기 재현율: 심판이 좋다고 본 장소가 방식별 상위 K곳 안에 드는가. (임베딩 3단계, LLM 호출 없음)

    uv run python -m ai.candidate_recall

정답 만들기 (labels_from_judge)
- 지난 측정(B0~LG2)의 추천을 심판(gpt-5.4, 루브릭 v2)이 매긴 경험 유사도 점수를 (시나리오, 장소)별로 평균한다.
- 평균 4 이상 = 좋은 장소, 2 이하 = 나쁜 장소. 3 근처는 빼고 본다.
- 정렬할 후보는 그래프 2판 거르기 결과(lg_candidates)다. 그 밖의 장소(실외·5km 밖 등)는 어느 방식으로도 뽑히지 않으므로 뺀다.

지표 (방식 × K)
- 재현율 = 상위 K곳에 든 좋은 장소 / 후보 안의 좋은 장소. 높을수록 LLM이 좋은 장소를 볼 기회가 남는다.
- 나쁜 장소 포함률 = 상위 K곳에 든 나쁜 장소 / 후보 안의 나쁜 장소. 낮을수록 좋다.
- 후보가 K곳 이하인 시나리오는 어느 방식이든 전부 남아 차이가 없으므로, "잘린 시나리오만" 수치를 따로 낸다.
- 순서 맞춤률 (K와 무관): 같은 시나리오 안에서 심판 3점 이상 장소가 2점 이하 장소보다 앞에 놓인 쌍의 비율.
  0.5면 무작위, 1이면 항상 좋은 쪽이 앞. 4점 이상 장소가 적어(후보 안 5곳) 재현율만으로는 판단이 어려워 함께 본다.
  95% 구간은 시나리오를 다시 뽑는 부트스트랩(2,000회, 시드 고정).

한계: 정답은 지난 방식들이 실제로 추천한 장소에만 있다. 아무도 추천하지 않은 좋은 장소는 정답에 없다.
LG·LG2는 후보 전체(거리순)를 보고 골랐으므로 특정 정렬 방식에 유리한 정답은 아니지만, 거리순으로 앞에 있던 장소가 조금 더 많이 뽑혔을 수 있다.
"""
import json
import random
import statistics
from collections import defaultdict
from pathlib import Path

from ai.collect_places import DATA_DIR, PLACES_FILE, _read_json
from ai.judge import RUN_FILES, RUN_RESULT_FILE
from ai.make_scenarios import EVAL_DIR, LABELS_FILE, SCENARIOS_FILE
from ai.recommend_graph import lg_candidates
from ai.similar import EMB_MODELS, METHODS, EmbeddingIndex, rank

LCLS_NAMES_FILE = DATA_DIR / "lcls_names.json"
OUT_FILE = EVAL_DIR / "recall" / "candidate_recall.json"
KS = (5, 10, 15, 20, 30)
GOOD, BAD = 4.0, 2.0
PAIR_HI, PAIR_LO = 3.0, 2.0
BOOTSTRAP = 2000


def labels_from_judge(judge_results: dict, runs: dict[str, list[dict]]) -> dict[tuple[str, str], float]:
    """(시나리오, contentid) → 심판 유사도 평균. 심판 키는 '방법:시나리오:r반복:추천순번'."""
    scores = defaultdict(list)
    for key, j in judge_results.items():
        method, scenario, r, i = key.split(":")
        call = next(c for c in runs[method] if c["scenario"] == scenario and c["repeat"] == int(r[1:]))
        cid = call["recs"][int(i)].get("contentid")
        if cid:
            scores[(scenario, cid)].append(j["similarity"])
    return {k: statistics.mean(v) for k, v in scores.items()}


def recall_table(rankings: dict[str, dict[str, list[str]]], labels: dict[tuple[str, str], float],
                 ks=KS) -> dict:
    """rankings: 방식 → 시나리오 → 정렬된 후보 id. 방식·K별 재현율과 나쁜 장소 포함률."""
    some = next(iter(rankings.values()))
    out = {}
    for only_cut in (False, True):
        part = {}
        for k in ks:
            scen = [s for s, ids in some.items() if not only_cut or len(ids) > k]
            row = {"scenarios": len(scen)}
            for method, by_s in rankings.items():
                g_in = g_top = b_in = b_top = 0
                for s in scen:
                    ids = by_s[s]
                    top = set(ids[:k])
                    for cid in ids:
                        v = labels.get((s, cid))
                        if v is None:
                            continue
                        if v >= GOOD:
                            g_in += 1
                            g_top += cid in top
                        elif v <= BAD:
                            b_in += 1
                            b_top += cid in top
                row[method] = {"recall": round(g_top / g_in, 3) if g_in else None, "good": g_in,
                               "bad_kept": round(b_top / b_in, 3) if b_in else None, "bad": b_in}
            part[str(k)] = row
        out["cut_only" if only_cut else "all"] = part
    return out


def pair_counts(order: list[str], scenario: str, labels: dict[tuple[str, str], float]) -> tuple[int, int]:
    """한 시나리오에서 (좋은 쪽이 앞인 쌍 수, 전체 쌍 수). 3점 이상 vs 2점 이하."""
    pos = {cid: i for i, cid in enumerate(order)}
    scored = [(pos[c], v) for (s, c), v in labels.items() if s == scenario and c in pos]
    hi = [i for i, v in scored if v >= PAIR_HI]
    lo = [i for i, v in scored if v <= PAIR_LO]
    return sum(h < l for h in hi for l in lo), len(hi) * len(lo)


def pairwise(rankings: dict[str, dict[str, list[str]]], labels: dict[tuple[str, str], float],
             n_boot: int = BOOTSTRAP, seed: int = 0) -> dict:
    """방식별 순서 맞춤률과 시나리오 부트스트랩 95% 구간."""
    scen = sorted(next(iter(rankings.values())))
    rng = random.Random(seed)
    samples = [[rng.choice(scen) for _ in scen] for _ in range(n_boot)]   # 모든 방식에 같은 표본
    out = {}
    for method, by_s in rankings.items():
        counts = {s: pair_counts(by_s[s], s, labels) for s in scen}
        win, tot = sum(c[0] for c in counts.values()), sum(c[1] for c in counts.values())
        boots = sorted(sum(counts[s][0] for s in b) / t for b in samples
                       if (t := sum(counts[s][1] for s in b)))
        out[method] = {"rate": round(win / tot, 3) if tot else None, "pairs": tot,
                       "ci95": [round(boots[int(0.025 * len(boots))], 3), round(boots[int(0.975 * len(boots)) - 1], 3)]}
    return out


def main() -> None:
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    labels_doc = _read_json(LABELS_FILE, {})["labels"]
    names = _read_json(LCLS_NAMES_FILE, {})
    scenarios = [s for s in _read_json(SCENARIOS_FILE, {})["scenarios"] if s.get("use") and s["split"] == "test"]
    judge = _read_json(RUN_RESULT_FILE, {})
    runs = {m: _read_json(Path(f), {})["calls"] for m, f in RUN_FILES.items()}
    gold = labels_from_judge(judge["results"], runs)
    index = {m: EmbeddingIndex.load(model) for m, model in EMB_MODELS.items()}

    rankings = {m: {} for m in METHODS}
    pool = {}
    for s in scenarios:
        rid = s["stops"][s["rain"]["stop_order"]]["contentid"]
        cands = lg_candidates(s, places, labels_doc, names)
        pool[s["id"]] = {c["id"] for c in cands}
        for m in METHODS:
            rankings[m][s["id"]] = [r.id for r in rank(rid, cands, places, m, index.get(m))]

    judged = [(s, c) for (s, c) in gold if s in pool]
    in_pool = [(s, c) for (s, c) in judged if c in pool[s]]
    table = recall_table(rankings, gold)
    result = {
        "meta": {"judge": RUN_RESULT_FILE.name, "runs": {m: Path(f).name for m, f in RUN_FILES.items()},
                 "graph_filter": "lg_candidates (그래프 2판)", "good": f">= {GOOD}", "bad": f"<= {BAD}",
                 "judged_places": len(judged), "in_pool": len(in_pool),
                 "good_in_pool": sum(gold[p] >= GOOD for p in in_pool),
                 "bad_in_pool": sum(gold[p] <= BAD for p in in_pool),
                 "candidates": {s: len(p) for s, p in pool.items()}},
        "table": table,
        "pairwise": pairwise(rankings, gold),
    }
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")

    m = result["meta"]
    print(f"심판이 채점한 (시나리오, 장소) {m['judged_places']}쌍 중 2판 후보 안 {m['in_pool']}쌍: "
          f"좋은 {m['good_in_pool']}, 나쁜 {m['bad_in_pool']}")
    for part, label in (("all", "전체 시나리오"), ("cut_only", "후보가 K곳보다 많은 시나리오만")):
        print(f"\n[{label}] 재현율 (나쁜 장소 포함률)")
        print("K    시나리오 " + "".join(f"{x:>18}" for x in METHODS))
        for k, row in table[part].items():
            cells = "".join(f"{row[x]['recall']!s:>9} ({row[x]['bad_kept']!s:>5})" for x in METHODS)
            print(f"{k:<4} {row['scenarios']:>6}  {cells}")
    print("\n순서 맞춤률 (같은 시나리오에서 3점 이상이 2점 이하보다 앞, 0.5 = 무작위)")
    for x, v in result["pairwise"].items():
        print(f"  {x:10s} {v['rate']}  95% {v['ci95'][0]}~{v['ci95'][1]}  ({v['pairs']}쌍)")
    print(f"\n저장: {OUT_FILE}")


if __name__ == "__main__":
    main()
