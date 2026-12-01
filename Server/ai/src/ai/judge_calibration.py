"""LLM 심판 대조용 채점 화면을 만든다. (docs/eval-design.md "LLM 심판과 직접 대조")

실행 (Server/ai 에서):
    uv run python -m ai.judge_calibration     # eval/judge/calibration_v2_items.json + data/calibration.html

v1 (12-01): 비슷함·이유 품질 2항목. 대조 10건에서 이유 품질의 순위 상관이 0.27로 낮았다.
    사람은 "대체지로 납득되는가"(거리·실용성 포함)로, 심판은 "글이 구체적인가"로 읽어 서로 다른 것을 쟀다.
v2 (12-01): 항목을 나눈다. 거리는 자동 지표(우회 거리)가 재므로 심판 항목에서 뺀다.
    ① 경험 유사도 ② 대체지 적합성 ③ 설명 품질 (각 1~5) + ④ 사실 오류 (있음/없음)

대조 세트 (20건)
- tune 10건: v1 대조 10건(J01~J10). 사람이 이미 심판 점수를 봤으므로 블라인드가 아니다 → 심판 프롬프트를 맞추는 데만 쓴다.
- test 10건: 새로 뽑은 10건(J11~J20, v1과 다른 시나리오). 튜닝한 심판의 최종 일치도는 이것으로만 잰다.
- 채점 화면에는 추천 방법(B0/B1)과 tune/test 구분을 숨긴다.
"""
import json
import random

from ai.collect_places import DATA_DIR, PLACES_FILE, _read_json
from ai.make_scenarios import EVAL_DIR, SCENARIOS_FILE

JUDGE_DIR = EVAL_DIR / "judge"
V1_ITEMS_FILE = JUDGE_DIR / "calibration_items.json"
ITEMS_FILE = JUDGE_DIR / "calibration_v2_items.json"
PAGE_FILE = DATA_DIR / "calibration.html"
RUNS = {"b0": EVAL_DIR / "runs" / "20261201-2038_b0_test_rescored.json",
        "b1": EVAL_DIR / "runs" / "20261201-2041_b1_test_rescored.json"}
SEED = 20261201
PER_METHOD = 5
OVERVIEW_CHARS = 300
RUBRIC_VERSION = 2

RUBRIC = {
    "scores": {
        "similarity": {
            "name": "경험 유사도",
            "question": "원래 하려던 경험(주제·분위기·볼거리)이 대체지에서 얼마나 이어지는가",
            "anchors": {"5": "주제나 분위기가 이어져 '그거 대신 이거'가 자연스럽다 (전망대 → 지역 풍경 전시관, 유람선 → 아쿠아리움)",
                        "3": "넓은 공통점만 있다 ('부산 문화', '실내 관람')",
                        "1": "성격이 완전히 다르다 (서핑 → 스파)"},
        },
        "suitability": {
            "name": "대체지 적합성",
            "question": "비 오는 날 이 일정에서 실제로 갈 만한 곳인가 (거리는 제외: 자동 지표가 잰다)",
            "anchors": {"5": "언제 가도 즐길 수 있는 여행지이고, 이 여행자의 일정·취향에 맞다",
                        "3": "갈 수는 있지만 조건이 붙는다 (행사·전시 일정에 따라 다름 → 벡스코)",
                        "1": "여행 대체지로 부적절하다 (이 여행자가 갈 리 없음 → 서퍼에게 스파)"},
        },
        "explanation": {
            "name": "설명 품질",
            "question": "추천 이유가 무엇이 비슷한지 구체적으로, 솔직하게 말하는가",
            "anchors": {"5": "무엇이 이어지는지 구체적이고, 덜 비슷한 점이 있으면 솔직하게 인정한다",
                        "3": "일반적인 말 위주 ('실내라 좋아요', '부산의 매력')",
                        "1": "근거가 없거나 엉뚱하다"},
        },
    },
    "flags": {
        "fact_error": {
            "name": "사실 오류",
            "question": "추천 이유에 장소 설명글과 맞지 않는 내용(없는 시설·볼 수 없는 풍경 등)이 있는가",
        },
    },
    "note": "거리·실내 여부는 자동 지표가 따로 잰다. 여기서는 감점하지 않는다.",
}


def place_view(p: dict) -> dict:
    ov = (p.get("overview") or "").strip()
    return {"contentid": p["contentid"], "title": p["title"], "type": p["content_type"],
            "overview": ov[:OVERVIEW_CHARS] + ("…" if len(ov) > OVERVIEW_CHARS else "")}


def make_item(method: str, c: dict, r: dict, s: dict, places: dict) -> dict:
    rain = s["stops"][s["rain"]["stop_order"]]
    return {
        "method": method, "scenario": s["id"], "repeat": c["repeat"],
        "route": [{"time": st["visit_at"][11:16], "title": st["title"], "type": st["content_type"],
                   "rain": st["order"] == s["rain"]["stop_order"]} for st in s["stops"]],
        "original": place_view(places[rain["contentid"]]),
        "alternative": place_view(places[r["contentid"]]),
        "answer_title": r["answer"]["title"],
        "reason": r["answer"]["reason"],
        "km": r["auto"]["km"], "detour_km": r["auto"]["detour_km"], "indoor": r["auto"]["indoor"],
    }


def main() -> None:
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    scenarios = {s["id"]: s for s in json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"]}

    # tune: v1 대조 10건 그대로
    v1 = json.loads(V1_ITEMS_FILE.read_text(encoding="utf-8"))["items"]
    items = [{**it, "set": "tune"} for it in v1]
    used = {it["scenario"] for it in v1}

    # test: v1과 다른 시나리오에서 새로 10건 (B0 5 + B1 5)
    rng = random.Random(f"{SEED}-v2")
    new = []
    for method, path in RUNS.items():
        doc = json.loads(path.read_text(encoding="utf-8"))
        pool = [(c, r) for c in doc["calls"] for r in c.get("recs", []) if r["auto"]["valid"]]
        rng.shuffle(pool)
        picked = 0
        for c, r in pool:
            if picked >= PER_METHOD or c["scenario"] in used:
                continue
            new.append({**make_item(method, c, r, scenarios[c["scenario"]], places), "set": "test"})
            used.add(c["scenario"])
            picked += 1
    rng.shuffle(new)
    for i, it in enumerate(new, len(items) + 1):
        it["item"] = f"J{i:02d}"
    items += new

    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    ITEMS_FILE.write_text(json.dumps({"meta": {"rubric_version": RUBRIC_VERSION, "seed": SEED,
                                               "runs": {k: v.name for k, v in RUNS.items()}, "rubric": RUBRIC},
                                      "items": items}, ensure_ascii=False, indent=1), encoding="utf-8")
    # 채점 화면에는 방법(B0/B1)과 tune/test를 숨기고, 순서를 섞는다
    view = [{k: v for k, v in it.items() if k not in ("method", "repeat", "set")} for it in items]
    random.Random(f"{SEED}-view").shuffle(view)
    PAGE_FILE.write_text(PAGE.replace("__ITEMS__", json.dumps(view, ensure_ascii=False))
                         .replace("__RUBRIC__", json.dumps(RUBRIC, ensure_ascii=False))
                         .replace("__KEY__", f"tv-judge-calibration-v{RUBRIC_VERSION}"), encoding="utf-8")
    print(f"저장: {ITEMS_FILE} ({len(items)}건: tune {len(v1)} / test {len(new)})")
    print(f"채점 화면: {PAGE_FILE} → http://localhost:8765/calibration.html")


PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>심판 대조 채점 v2</title>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:system-ui,'Malgun Gothic',sans-serif;color:#222;background:#fafafa}
 main{max-width:860px;margin:0 auto;padding:16px}
 .card{background:#fff;border:1px solid #ddd;border-radius:10px;padding:16px;margin:12px 0}
 .row{display:flex;gap:12px;flex-wrap:wrap} .col{flex:1;min-width:260px}
 .muted{color:#777;font-size:13px} .rain{color:#c00;font-weight:600}
 .reason{background:#f3f6ff;border-radius:8px;padding:10px;margin:8px 0}
 .ov{font-size:13px;color:#444;background:#f7f7f7;border-radius:6px;padding:8px;margin-top:4px}
 .score{margin:6px 0} .score button{width:40px;height:34px;margin:2px;border:1px solid #999;border-radius:6px;background:#fff;cursor:pointer;font-size:15px}
 .score button.wide{width:auto;padding:0 12px}
 .score button.on{background:#333;color:#fff}
 textarea{width:100%;height:44px} .anchors{font-size:12px;color:#555;margin:2px 0 8px}
 nav{display:flex;gap:6px;flex-wrap:wrap} nav button{padding:6px 10px;border-radius:6px;border:1px solid #999;background:#fff;cursor:pointer}
 nav button.done{background:#d8f5d8} nav button.cur{outline:2px solid #333}
 details summary{cursor:pointer;font-weight:600}
</style></head><body><main>
<h2>LLM 심판 대조 · 직접 채점 v2 <span class="muted" id="prog"></span></h2>
<div class="muted">추천 방법(B0/B1)은 숨겨져 있다. 점수는 브라우저에 저장된다. 거리·실내는 자동 지표가 재니 감점하지 않는다.</div>
<div class="card"><details open><summary>채점 기준</summary><div id="rubric"></div></details></div>
<nav id="nav"></nav>
<div id="item"></div>
<button onclick="copyOut()" style="padding:8px 16px;margin-top:8px">결과 복사</button> <span class="muted" id="copied"></span>
</main>
<script>
const ITEMS = __ITEMS__, RUBRIC = __RUBRIC__, KEY = '__KEY__';
const SK = Object.keys(RUBRIC.scores), FK = Object.keys(RUBRIC.flags);
let sc = {}; try { sc = JSON.parse(localStorage.getItem(KEY) || '{}') } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(sc)) } catch (e) {} };
let cur = 0;
document.getElementById('rubric').innerHTML = SK.map(k => { const r = RUBRIC.scores[k];
  return `<b>${r.name}</b>: ${r.question}<div class="anchors">5 = ${r.anchors['5']}<br>3 = ${r.anchors['3']}<br>1 = ${r.anchors['1']}</div>` }).join('') +
  FK.map(k => `<b>${RUBRIC.flags[k].name}</b> (있음/없음): ${RUBRIC.flags[k].question}`).join('') +
  `<div class="muted" style="margin-top:6px">${RUBRIC.note}</div>`;
const done = id => sc[id] && SK.every(k => sc[id][k]) && FK.every(k => sc[id][k] !== undefined);
function nav() {
  document.getElementById('prog').textContent = `${ITEMS.filter(it => done(it.item)).length} / ${ITEMS.length}`;
  document.getElementById('nav').innerHTML = ITEMS.map((it, i) =>
    `<button class="${done(it.item)?'done':''} ${i===cur?'cur':''}" onclick="show(${i})">${it.item}</button>`).join('');
}
function scoreRow(id, k) {
  const v = sc[id] && sc[id][k];
  return `<div class="score"><b>${RUBRIC.scores[k].name}</b> ` + [1,2,3,4,5].map(n =>
    `<button class="${v===n?'on':''}" onclick="setVal('${k}',${n})">${n}</button>`).join('') + `</div>`;
}
function flagRow(id, k) {
  const v = sc[id] && sc[id][k];
  return `<div class="score"><b>${RUBRIC.flags[k].name}</b> ` +
    `<button class="wide ${v===true?'on':''}" onclick="setVal('${k}',true)">있음</button>` +
    `<button class="wide ${v===false?'on':''}" onclick="setVal('${k}',false)">없음</button></div>`;
}
function show(i) {
  cur = i; const it = ITEMS[i], id = it.item, s = sc[id] || {};
  document.getElementById('item').innerHTML = `<div class="card">
   <h3>${id} · 시나리오 ${it.scenario}</h3>
   <div class="muted">하루 일정</div>
   ${it.route.map(r => `<div class="${r.rain?'rain':''}">${r.time} ${r.title} · ${r.type}${r.rain?' ☔ 비 예보':''}</div>`).join('')}
   <div class="row" style="margin-top:12px">
    <div class="col"><b>원래 장소</b> ${it.original.title} <span class="muted">${it.original.type}</span><div class="ov">${it.original.overview || '(설명 없음)'}</div></div>
    <div class="col"><b>추천 대체지</b> ${it.alternative.title} <span class="muted">${it.alternative.type} · ${it.indoor} · ${it.km}km · 우회 ${it.detour_km>=0?'+':''}${it.detour_km}km</span><div class="ov">${it.alternative.overview || '(설명 없음)'}</div></div>
   </div>
   <div class="reason"><b>추천 이유</b><br>${it.reason}</div>
   ${SK.map(k => scoreRow(id, k)).join('')}${FK.map(k => flagRow(id, k)).join('')}
   <textarea placeholder="메모 (선택)" oninput="setNote(this.value)">${s.note || ''}</textarea>
   <button onclick="show(Math.min(cur+1, ITEMS.length-1))" style="margin-top:6px;padding:6px 12px">다음 →</button>
  </div>`;
  nav();
}
function setVal(k, v) { const id = ITEMS[cur].item; sc[id] = {...(sc[id]||{}), [k]: v}; save(); show(cur); }
function setNote(v) { const id = ITEMS[cur].item; sc[id] = {...(sc[id]||{}), note: v}; save(); }
function copyOut() {
  const text = JSON.stringify(sc);
  navigator.clipboard.writeText(text).then(() => document.getElementById('copied').textContent = '복사됨',
    () => prompt('아래 내용을 복사하세요', text));
}
show(0);
</script></body></html>
"""

if __name__ == "__main__":
    main()
