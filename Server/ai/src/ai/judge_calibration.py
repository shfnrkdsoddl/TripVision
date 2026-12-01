"""LLM 심판 대조용 채점 화면을 만든다. (docs/eval-design.md "LLM 심판과 직접 대조")

실행 (Server/ai 에서):
    uv run python -m ai.judge_calibration     # eval/judge/calibration_items.json + data/calibration.html

- 기준선 결과(B0 5건 + B1 5건, 서로 다른 시나리오, 유효 추천만)에서 10건을 고정 난수로 뽑는다.
- **블라인드:** 이 단계에서는 심판을 실행하지 않는다. 사람이 먼저 채점하고, 그 뒤에 심판을 처음 실행해 비교한다.
- 채점 화면은 로컬 서버(http://localhost:8765/calibration.html)로 연다. 결과는 "결과 복사"로 가져온다.
"""
import json
import random

from ai.collect_places import DATA_DIR, PLACES_FILE, _read_json
from ai.make_scenarios import EVAL_DIR, SCENARIOS_FILE

JUDGE_DIR = EVAL_DIR / "judge"
ITEMS_FILE = JUDGE_DIR / "calibration_items.json"
PAGE_FILE = DATA_DIR / "calibration.html"
RUNS = {"b0": EVAL_DIR / "runs" / "20261201-2038_b0_test_rescored.json",
        "b1": EVAL_DIR / "runs" / "20261201-2041_b1_test_rescored.json"}
SEED = 20261201
PER_METHOD = 5
OVERVIEW_CHARS = 300

RUBRIC = {
    "similarity": {
        "name": "비슷함",
        "question": "원래 장소에서 하려던 경험(볼거리·분위기·활동)과 얼마나 비슷한가",
        "anchors": {"5": "경험의 핵심이 거의 같다 (예: 야외 미술 거리 → 실내 미술관)",
                    "3": "일부 공통점이 있다 (예: 해변 산책 → 해양 박물관: 바다 주제는 같지만 활동은 다름)",
                    "1": "공통점이 거의 없다 (예: 등산 → 쇼핑몰)"},
    },
    "reason": {
        "name": "이유 품질",
        "question": "추천 이유가 사실에 맞고, 구체적이며, 일정의 앞뒤 맥락을 고려했는가",
        "anchors": {"5": "사실에 맞고, 무엇이 비슷한지 구체적이며, 동선·다음 일정까지 언급",
                    "3": "대체로 맞지만 일반적인 말 위주 (\"실내라서 좋아요\")",
                    "1": "사실과 다르거나(없는 시설 언급 등) 근거가 없음"},
    },
    "note": "비슷한 대체지가 없는 상황에서 덜 비슷한 곳을 솔직하게 설명했다면 이유 점수는 높을 수 있다.",
}


def place_view(p: dict) -> dict:
    ov = (p.get("overview") or "").strip()
    return {"contentid": p["contentid"], "title": p["title"], "type": p["content_type"],
            "overview": ov[:OVERVIEW_CHARS] + ("…" if len(ov) > OVERVIEW_CHARS else "")}


def main() -> None:
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    scenarios = {s["id"]: s for s in json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))["scenarios"]}
    rng = random.Random(SEED)

    items, used_scenarios = [], set()
    for method, path in RUNS.items():
        doc = json.loads(path.read_text(encoding="utf-8"))
        pool = [(c, r) for c in doc["calls"] for r in c.get("recs", []) if r["auto"]["valid"]]
        rng.shuffle(pool)
        picked = 0
        for c, r in pool:
            if picked >= PER_METHOD or c["scenario"] in used_scenarios:
                continue
            s = scenarios[c["scenario"]]
            rain = s["stops"][s["rain"]["stop_order"]]
            items.append({
                "method": method, "scenario": s["id"], "repeat": c["repeat"],
                "route": [{"time": st["visit_at"][11:16], "title": st["title"], "type": st["content_type"],
                           "rain": st["order"] == s["rain"]["stop_order"]} for st in s["stops"]],
                "original": place_view(places[rain["contentid"]]),
                "alternative": place_view(places[r["contentid"]]),
                "answer_title": r["answer"]["title"],
                "reason": r["answer"]["reason"],
                "km": r["auto"]["km"], "detour_km": r["auto"]["detour_km"], "indoor": r["auto"]["indoor"],
            })
            used_scenarios.add(s["id"])
            picked += 1

    rng.shuffle(items)  # 방법(B0/B1)이 순서로 드러나지 않게 섞는다
    for i, it in enumerate(items, 1):
        it["item"] = f"J{i:02d}"

    JUDGE_DIR.mkdir(parents=True, exist_ok=True)
    ITEMS_FILE.write_text(json.dumps({"meta": {"seed": SEED, "runs": {k: v.name for k, v in RUNS.items()},
                                               "rubric": RUBRIC}, "items": items},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    # 채점 화면에는 방법(B0/B1)을 숨긴다: 어느 쪽 답인지 알면 점수가 끌릴 수 있다
    view = [{k: v for k, v in it.items() if k not in ("method", "repeat")} for it in items]
    PAGE_FILE.write_text(PAGE.replace("__ITEMS__", json.dumps(view, ensure_ascii=False))
                         .replace("__RUBRIC__", json.dumps(RUBRIC, ensure_ascii=False)), encoding="utf-8")
    print(f"저장: {ITEMS_FILE} ({len(items)}건)")
    print(f"채점 화면: {PAGE_FILE} → http://localhost:8765/calibration.html")


PAGE = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>심판 대조 채점</title>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:system-ui,'Malgun Gothic',sans-serif;color:#222;background:#fafafa}
 main{max-width:860px;margin:0 auto;padding:16px}
 .card{background:#fff;border:1px solid #ddd;border-radius:10px;padding:16px;margin:12px 0}
 .row{display:flex;gap:12px;flex-wrap:wrap} .col{flex:1;min-width:260px}
 .muted{color:#777;font-size:13px} .rain{color:#c00;font-weight:600}
 .reason{background:#f3f6ff;border-radius:8px;padding:10px;margin:8px 0}
 .ov{font-size:13px;color:#444;background:#f7f7f7;border-radius:6px;padding:8px;margin-top:4px}
 .score button{width:40px;height:36px;margin:2px;border:1px solid #999;border-radius:6px;background:#fff;cursor:pointer;font-size:15px}
 .score button.on{background:#333;color:#fff}
 textarea{width:100%;height:44px} .anchors{font-size:12px;color:#555;margin:2px 0 6px}
 nav{display:flex;gap:6px;flex-wrap:wrap} nav button{padding:6px 10px;border-radius:6px;border:1px solid #999;background:#fff;cursor:pointer}
 nav button.done{background:#d8f5d8} nav button.cur{outline:2px solid #333}
</style></head><body><main>
<h2>LLM 심판 대조 · 직접 채점 <span class="muted" id="prog"></span></h2>
<div class="muted">추천이 어느 방법(B0/B1)에서 나왔는지는 숨겨져 있다. 심판은 아직 실행하지 않았다. 점수는 브라우저에 저장된다.</div>
<div class="card" id="rubric"></div>
<nav id="nav"></nav>
<div id="item"></div>
<button onclick="copyOut()" style="padding:8px 16px;margin-top:8px">결과 복사</button> <span class="muted" id="copied"></span>
</main>
<script>
const ITEMS = __ITEMS__, RUBRIC = __RUBRIC__, KEY = 'tv-judge-calibration-v1';
let sc = {}; try { sc = JSON.parse(localStorage.getItem(KEY) || '{}') } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(sc)) } catch (e) {} };
let cur = 0;
document.getElementById('rubric').innerHTML = ['similarity','reason'].map(k =>
  `<b>${RUBRIC[k].name}</b>: ${RUBRIC[k].question}<div class="anchors">5 = ${RUBRIC[k].anchors['5']}<br>3 = ${RUBRIC[k].anchors['3']}<br>1 = ${RUBRIC[k].anchors['1']}</div>`).join('') +
  `<div class="muted">${RUBRIC.note}</div>`;
const done = id => sc[id] && sc[id].similarity && sc[id].reason;
function nav() {
  document.getElementById('prog').textContent = `${ITEMS.filter(it => done(it.item)).length} / ${ITEMS.length}`;
  document.getElementById('nav').innerHTML = ITEMS.map((it, i) =>
    `<button class="${done(it.item)?'done':''} ${i===cur?'cur':''}" onclick="show(${i})">${it.item}</button>`).join('');
}
function scoreRow(id, k) {
  const v = sc[id] && sc[id][k];
  return `<div class="score"><b>${RUBRIC[k].name}</b> ` + [1,2,3,4,5].map(n =>
    `<button class="${v===n?'on':''}" onclick="setScore('${k}',${n})">${n}</button>`).join('') + `</div>`;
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
   ${scoreRow(id,'similarity')}${scoreRow(id,'reason')}
   <textarea placeholder="메모 (선택)" oninput="setNote(this.value)">${s.note || ''}</textarea>
   <button onclick="show(Math.min(cur+1, ITEMS.length-1))" style="margin-top:6px;padding:6px 12px">다음 →</button>
  </div>`;
  nav();
}
function setScore(k, n) { const id = ITEMS[cur].item; sc[id] = {...(sc[id]||{}), [k]: n}; save(); show(cur); }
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
