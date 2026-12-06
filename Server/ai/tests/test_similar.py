"""후보 정렬(similar.rank) 테스트. 작은 가짜 임베딩으로 돈다."""
import numpy as np
import pytest

from ai.similar import EmbeddingIndex, lcls_level, rank

PLACES = {
    "rain": {"lcls1": "HS", "lcls2": "HS01", "lcls3": "HS010100"},   # 고분
    "near": {"lcls1": "VE", "lcls2": "VE01", "lcls3": "VE010100"},   # 가깝지만 다른 분류
    "mus":  {"lcls1": "HS", "lcls2": "HS02", "lcls3": "HS020100"},   # 대분류만 같음 (박물관)
    "same": {"lcls1": "HS", "lcls2": "HS01", "lcls3": "HS010100"},   # 소분류까지 같음
    "food": {"lcls1": "FD", "lcls2": "FD01", "lcls3": "FD010100"},   # 임베딩 없음
}
CANDS = [{"id": "near", "km": 0.5}, {"id": "mus", "km": 1.0}, {"id": "same", "km": 2.0}]


def unit(*v):
    a = np.asarray(v, dtype=np.float32)
    return a / np.linalg.norm(a)


INDEX = EmbeddingIndex(["rain", "near", "mus", "same"],
                       np.stack([unit(1, 0), unit(0, 1), unit(1, 0.2), unit(1, 1)]))


def ids(ranked):
    return [r.id for r in ranked]


def test_거리순은_입력_순서_그대로():
    assert ids(rank("rain", CANDS, PLACES, "distance")) == ["near", "mus", "same"]


def test_분류_수준():
    assert [lcls_level(PLACES["rain"], PLACES[c]) for c in ("same", "mus", "near")] == [3, 1, 0]
    assert ids(rank("rain", CANDS, PLACES, "lcls")) == ["same", "mus", "near"]


def test_임베딩은_유사도순():
    ranked = rank("rain", CANDS, PLACES, "emb-small", INDEX)
    assert ids(ranked) == ["mus", "same", "near"]
    assert ranked[0].score == pytest.approx(float(unit(1, 0.2)[0]))


def test_점수가_같으면_거리순():
    flat = EmbeddingIndex(["rain", "near", "mus", "same"], np.stack([unit(1, 0)] * 4))
    assert ids(rank("rain", CANDS, PLACES, "emb-large", flat)) == ["near", "mus", "same"]


def test_임베딩이_없으면():
    # 후보에 없으면 맨 뒤
    cands = [{"id": "food", "km": 0.1}] + CANDS
    assert ids(rank("rain", cands, PLACES, "emb-small", INDEX))[-1] == "food"
    # 비 오는 장소에 없으면 거리순
    assert ids(rank("food", CANDS, PLACES, "emb-small", INDEX)) == ["near", "mus", "same"]


def test_잘못된_방식():
    with pytest.raises(ValueError):
        rank("rain", CANDS, PLACES, "random")
    with pytest.raises(ValueError):
        rank("rain", CANDS, PLACES, "emb-small")   # index 없음
