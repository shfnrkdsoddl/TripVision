"""기준선 후보 목록 테스트."""
from ai import baseline


def test_b1_후보는_거리_다음_id순이라_set_순서와_상관없다():
    rain = {"order": 0, "contentid": "rain", "title": "비", "lat": 35.10, "lon": 129.00}
    scenario = {"stops": [rain], "rain": {"stop_order": 0},
                "constraints": {"exclude_contentids": ["rain"], "max_distance_km": 5.0}}
    same = {"lat": 35.11, "lon": 129.00, "content_type": "관광지", "lcls3": ""}   # 좌표가 같은 두 곳
    places = {"b": {"contentid": "b", "title": "B", **same}, "a": {"contentid": "a", "title": "A", **same},
              "far": {"contentid": "far", "title": "먼 곳", "lat": 35.12, "lon": 129.00, "content_type": "관광지", "lcls3": ""}}
    for ids in (["b", "a", "far"], ["far", "a", "b"]):
        got = [c["id"] for c in baseline.b1_candidates(scenario, places, set(ids), {})]
        assert got == ["a", "b", "far"]
