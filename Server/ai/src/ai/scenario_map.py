"""평가 시나리오 검수용 지도(HTML)를 만든다.

실행 (Server/ai 에서):
    uv run python -m ai.scenario_map     # data/scenarios_map.html (git에 올리지 않음)

- 시나리오마다 경로 번호, 비 오는 장소, 대체지 거리 조건 원, 조건을 만족하는 대체 후보를 지도에 표시한다.
- keep/drop과 메모는 브라우저에 저장되고, "결정 복사"로 JSON을 복사해 scenarios.json에 반영한다.
"""
import json

from ai.collect_places import DATA_DIR, PLACES_FILE, _read_json
from ai.make_scenarios import LABELS_FILE, SCENARIOS_FILE, detour_km, km

MAP_FILE = DATA_DIR / "scenarios_map.html"


def main() -> None:
    doc = json.loads(SCENARIOS_FILE.read_text(encoding="utf-8"))
    places = {p["contentid"]: p for p in _read_json(PLACES_FILE, {})["places"]}
    labels = _read_json(LABELS_FILE, {})["labels"]

    out = []
    for s in doc["scenarios"]:
        rain = s["stops"][s["rain"]["stop_order"]]
        c = s["constraints"]
        cands = []
        for cid, v in labels.items():
            p = places.get(cid)
            if not p or v["indoor"] not in c["allowed_indoor"] or cid in c["exclude_contentids"]:
                continue
            d = km(p, rain)
            if d <= c["max_distance_km"]:
                cands.append({"t": p["title"], "lat": p["lat"], "lon": p["lon"], "in": v["indoor"],
                              "weak": bool(v.get("weak")), "d": round(d, 1),
                              "det": round(detour_km(s["stops"], s["rain"]["stop_order"], p), 1)})
        legs = [round(km(a, b), 1) for a, b in zip(s["stops"], s["stops"][1:])]
        out.append({
            "id": s["id"], "split": s["split"], "review": s["review"], "note": s["review_note"],
            "rain": s["rain"]["stop_order"], "maxKm": c["max_distance_km"], "legs": legs,
            "stops": [{"t": st["title"], "type": st["content_type"], "in": st["indoor"],
                       "time": st["visit_at"][11:16], "lat": st["lat"], "lon": st["lon"]} for st in s["stops"]],
            "cands": sorted(cands, key=lambda x: x["d"]),
        })

    html = HTML.replace("__DATA__", json.dumps(out, ensure_ascii=False))
    # 생성 규칙 버전마다 저장 키를 달리해, 예전 시나리오의 keep/drop이 새 시나리오에 섞이지 않게 한다
    html = html.replace("__KEY__", f"tv-scenario-review-v{doc['meta'].get('version', 1)}")
    MAP_FILE.write_text(html, encoding="utf-8")
    print(f"저장: {MAP_FILE}")


HTML = r"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>시나리오 검수 지도</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js"></script>
<style>
 *{box-sizing:border-box} body{margin:0;font-family:system-ui,'Malgun Gothic',sans-serif;display:flex;height:100vh;color:#222}
 #side{width:380px;overflow:auto;border-right:1px solid #ddd;padding:12px}
 #map{flex:1}
 .item{padding:6px 8px;border-radius:6px;cursor:pointer;display:flex;justify-content:space-between;font-size:14px}
 .item:hover{background:#f2f2f2} .item.sel{background:#e3ecff}
 .tag{font-size:11px;padding:1px 6px;border-radius:8px;background:#eee;margin-left:4px}
 .keep{background:#d8f5d8} .drop{background:#ffd9d9}
 h3{margin:12px 0 6px} .stop{font-size:13px;margin:3px 0} .rain{color:#c00;font-weight:600}
 button{padding:6px 12px;margin:4px 4px 0 0;border-radius:6px;border:1px solid #999;background:#fff;cursor:pointer}
 button.on{background:#333;color:#fff} textarea{width:100%;height:50px;margin-top:6px}
 .num{background:#333;color:#fff;border-radius:50%;width:24px;height:24px;line-height:24px;text-align:center;font-weight:700;font-size:13px;border:2px solid #fff}
 .num.r{background:#d22} .muted{color:#777;font-size:12px}
 @media (max-width:800px){ body{flex-direction:column-reverse} #side{width:100%;height:50vh;border-right:0;border-top:1px solid #ddd} #map{flex:none;height:50vh} }
</style></head><body>
<div id="side">
 <div><b>시나리오 검수</b> <span class="muted" id="prog"></span></div>
 <div class="muted">현실적인 하루 경로인지 판단 → keep / drop. 결정은 브라우저에 저장된다.</div>
 <button onclick="copyOut()">결정 복사</button><span class="muted" id="copied"></span>
 <div id="detail"></div>
 <h3>목록</h3><div id="list"></div>
</div>
<div id="map"></div>
<script>
const DATA = __DATA__;
const KEY = '__KEY__';
let dec = {}; try { dec = JSON.parse(localStorage.getItem(KEY) || '{}') } catch (e) {}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(dec)) } catch (e) {} };
const map = L.map('map').setView([35.15, 129.06], 11);
L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {maxZoom: 19, attribution: '&copy; OpenStreetMap'}).addTo(map);
let layer = L.layerGroup().addTo(map), cur = 0;
const status = s => (dec[s.id] && dec[s.id].review) || s.review;
function list() {
  const done = DATA.filter(s => status(s) !== 'pending').length;
  document.getElementById('prog').textContent = `${done} / ${DATA.length}`;
  document.getElementById('list').innerHTML = DATA.map((s, i) =>
    `<div class="item ${i===cur?'sel':''} ${status(s)==='keep'?'keep':status(s)==='drop'?'drop':''}" onclick="show(${i})">
     <span>${s.id}<span class="tag">${s.split}</span></span><span class="muted">후보 ${s.cands.length} · ${status(s)}</span></div>`).join('');
}
function show(i) {
  cur = i; const s = DATA[i]; layer.clearLayers();
  const r = s.stops[s.rain];
  L.circle([r.lat, r.lon], {radius: s.maxKm * 1000, color: '#d22', weight: 1, fillOpacity: 0.04}).addTo(layer);
  s.cands.forEach(c => L.circleMarker([c.lat, c.lon], {radius: 5, color: c.in==='indoor'?'#1565c0':'#ef8f00', weight: 1, fillOpacity: c.weak?0.2:0.8})
    .bindTooltip(`${c.t} (${c.in}${c.weak?', weak':''}) ${c.d}km · 우회 ${c.det>=0?'+':''}${c.det}km`).addTo(layer));
  L.polyline(s.stops.map(p => [p.lat, p.lon]), {color: '#333', weight: 3, dashArray: '6 6'}).addTo(layer);
  s.stops.forEach((p, k) => L.marker([p.lat, p.lon], {icon: L.divIcon({className: '', html: `<div class="num ${k===s.rain?'r':''}">${k+1}</div>`, iconSize: [24, 24], iconAnchor: [12, 12]})})
    .bindTooltip(`${k+1}. ${p.time} ${p.t}`).addTo(layer));
  map.fitBounds(L.featureGroup(layer.getLayers()).getBounds(), {padding: [30, 30]});
  const d = dec[s.id] || {};
  document.getElementById('detail').innerHTML = `<h3>${s.id} · ${s.split}</h3>` +
    s.stops.map((p, k) => `<div class="stop ${k===s.rain?'rain':''}">${k+1}. ${p.time} ${p.t} · ${p.type} (${p.in||'-'})${k===s.rain?' ☔':''}</div>` +
      (k < s.legs.length ? `<div class="muted">　↓ ${s.legs[k]}km</div>` : '')).join('') +
    `<div class="muted">대체 후보 ${s.cands.length}곳 (파랑 실내 / 주황 혼합, 흐림 = weak) · 우회가 가장 적은: ${[...s.cands].sort((a,b)=>a.det-b.det).slice(0,3).map(c=>c.t+' '+(c.det>=0?'+':'')+c.det+'km').join(', ')}</div>` +
    `<button class="${status(s)==='keep'?'on':''}" onclick="mark('keep')">keep</button>` +
    `<button class="${status(s)==='drop'?'on':''}" onclick="mark('drop')">drop</button>` +
    `<button onclick="show(Math.min(cur+1, DATA.length-1))">다음 →</button>` +
    `<textarea id="note" placeholder="메모 (drop 이유 등)" oninput="note(this.value)">${d.note ?? s.note ?? ''}</textarea>`;
  list();
}
function mark(v) { const s = DATA[cur]; dec[s.id] = {...(dec[s.id]||{}), review: v}; save(); show(cur); }
function note(v) { const s = DATA[cur]; dec[s.id] = {...(dec[s.id]||{}), note: v}; save(); }
function copyOut() {
  const out = {}; DATA.forEach(s => { if (dec[s.id]) out[s.id] = dec[s.id] });
  const text = JSON.stringify(out);
  navigator.clipboard.writeText(text).then(() => document.getElementById('copied').textContent = ' 복사됨',
    () => prompt('아래 내용을 복사하세요', text));
}
show(0);
</script></body></html>
"""

if __name__ == "__main__":
    main()
