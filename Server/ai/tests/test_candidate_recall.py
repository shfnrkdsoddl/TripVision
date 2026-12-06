"""재현율 계산 테스트 (순수 함수)."""
from ai.candidate_recall import labels_from_judge, pairwise, recall_table


def test_심판_점수를_장소별로_평균한다():
    runs = {"lg": [{"scenario": "S1", "repeat": 0, "recs": [{"contentid": "a"}, {"contentid": "b"}]},
                   {"scenario": "S1", "repeat": 1, "recs": [{"contentid": "a"}, {"contentid": None}]}]}
    judge = {"lg:S1:r0:0": {"similarity": 5}, "lg:S1:r0:1": {"similarity": 2},
             "lg:S1:r1:0": {"similarity": 4}, "lg:S1:r1:1": {"similarity": 5}}   # 마지막은 id 없음 → 뺀다
    assert labels_from_judge(judge, runs) == {("S1", "a"): 4.5, ("S1", "b"): 2}


def test_재현율과_나쁜_장소_포함률():
    labels = {("S1", "g1"): 5, ("S1", "g2"): 4, ("S1", "b1"): 1, ("S1", "mid"): 3, ("S2", "g3"): 4}
    rankings = {
        "x": {"S1": ["g1", "b1", "mid", "g2"], "S2": ["g3"]},
        "y": {"S1": ["g1", "g2", "mid", "b1"], "S2": ["g3"]},
    }
    t = recall_table(rankings, labels, ks=(2,))
    assert t["all"]["2"]["x"] == {"recall": 0.667, "good": 3, "bad_kept": 1.0, "bad": 1}
    assert t["all"]["2"]["y"] == {"recall": 1.0, "good": 3, "bad_kept": 0.0, "bad": 1}
    # S2는 후보가 1곳뿐이라 K=2에서 잘리지 않는다 → 잘린 시나리오만 보면 S1만
    assert t["cut_only"]["2"]["scenarios"] == 1 and t["cut_only"]["2"]["x"]["good"] == 2


def test_순서_맞춤률():
    labels = {("S1", "g"): 4, ("S1", "m"): 3, ("S1", "b"): 1, ("S2", "g"): 3, ("S2", "b"): 2}
    rankings = {"good": {"S1": ["g", "m", "b"], "S2": ["g", "b"]},
                "bad": {"S1": ["b", "g", "m"], "S2": ["g", "b"]}}
    r = pairwise(rankings, labels, n_boot=50)
    assert r["good"]["rate"] == 1.0 and r["good"]["pairs"] == 3       # S1: g·m이 b보다 앞 (2쌍), S2: 1쌍
    assert r["bad"]["rate"] == 0.333
    assert r["good"]["ci95"] == [1.0, 1.0]
