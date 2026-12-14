"""한국 OSM 데이터에서 부산 영역(bbox)만 잘라 낸다. 길(way)은 일부만 걸쳐도 통째로 넣는다(complete ways).
1차: bbox 안 노드 → 그 노드를 쓰는 길 → 그 길의 모든 노드 id, 2차: 해당 노드·길과 관련 관계 기록."""
import sys
import osmium

SRC, DST = sys.argv[1], sys.argv[2]
W, S, E, N = 128.75, 34.95, 129.35, 35.40   # 부산광역시(기장 포함) 둘레

inside = set()
for n in osmium.FileProcessor(SRC, osmium.osm.NODE):
    if W <= n.location.lon <= E and S <= n.location.lat <= N:
        inside.add(n.id)
ways, nodes = set(), set()
for w in osmium.FileProcessor(SRC, osmium.osm.WAY):
    refs = [r.ref for r in w.nodes]
    if any(r in inside for r in refs):
        ways.add(w.id); nodes.update(refs)
print(f"bbox 노드 {len(inside):,}, 길 {len(ways):,}, 길의 노드 {len(nodes):,}")

writer = osmium.SimpleWriter(DST, overwrite=True)
cnt = [0, 0, 0]
for o in osmium.FileProcessor(SRC):
    if o.is_node() and o.id in nodes:
        writer.add_node(o); cnt[0] += 1
    elif o.is_way() and o.id in ways:
        writer.add_way(o); cnt[1] += 1
    elif o.is_relation() and any((m.type == 'w' and m.ref in ways) for m in o.members):
        writer.add_relation(o); cnt[2] += 1
writer.close()
print(f"기록: 노드 {cnt[0]:,}, 길 {cnt[1]:,}, 관계 {cnt[2]:,}")
