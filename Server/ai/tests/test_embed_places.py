"""임베딩 파일 만들기 테스트. 가짜 임베더로 네트워크 없이 돈다."""
import json

import numpy as np

from ai.embed_places import embed_places, paths, place_text

NAMES = {"VE": "관광지", "VE07": "체험관광", "VE070100": "공방"}


def place(cid, role="candidate", overview="설명", title=None):
    return {"contentid": cid, "title": title or f"장소{cid}", "role": role, "overview": overview,
            "lcls1": "VE", "lcls2": "VE07", "lcls3": "VE070100"}


class FakeEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, model, texts):
        self.calls.append(len(texts))
        # 글마다 다른 길이 1 벡터 (3차원)
        vecs = [[float(len(t)), 1.0, 0.0] for t in texts]
        return [list(np.asarray(v) / np.linalg.norm(v)) for v in vecs], 10 * len(texts)


def test_글은_이름_분류_설명글():
    assert place_text(place("1", overview=" 도자기 체험 "), NAMES) == "장소1\n분류: 관광지 > 체험관광 > 공방\n도자기 체험"
    assert place_text({"contentid": "2", "title": "가게", "overview": None}, NAMES) == "가게"


def test_후보만_ids_순서대로_저장한다(tmp_path):
    places = [place("1"), place("2", role="route_only"), place("3", overview="")] + [place(str(i)) for i in range(10, 160)]
    fake = FakeEmbedder()
    meta = embed_places(places, NAMES, "m", fake, out_dir=tmp_path)
    npy, meta_path = paths("m", tmp_path)
    arr = np.load(npy)
    assert meta["ids"][:2] == ["1", "3"] and "2" not in meta["ids"]
    assert arr.shape == (152, 3) and arr.dtype == np.float32
    assert fake.calls == [100, 52]                       # 100개씩 나눠 보낸다
    assert meta["input_tokens"] == 1520 and meta["norm_min"] == 1.0
    assert json.loads(meta_path.read_text(encoding="utf-8"))["ids"] == meta["ids"]


def test_같은_글이면_다시_부르지_않고_바뀌면_다시_만든다(tmp_path):
    places = [place("1"), place("2")]
    embed_places(places, NAMES, "m", FakeEmbedder(), out_dir=tmp_path)
    again = FakeEmbedder()
    assert embed_places(places, NAMES, "m", again, out_dir=tmp_path)["skipped"] and again.calls == []
    changed = FakeEmbedder()
    places[1]["overview"] = "바뀐 설명"
    assert not embed_places(places, NAMES, "m", changed, out_dir=tmp_path)["skipped"] and changed.calls == [2]
