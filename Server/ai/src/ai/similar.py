"""비 오는 장소와 비슷한 순으로 후보를 정렬한다. (4주차 임베딩 2단계, 12-06 결정)

방식 (모두 같은 후보 목록을 받아 순서만 바꾼다. 몇 곳을 남길지(K)는 부르는 쪽이 정한다)
- distance: 거리순. 지금 그래프 2판이 LLM에 주는 순서 (비교 기준)
- lcls: 분류 코드가 비 오는 장소와 같은 수준(소 > 중 > 대분류) 순, 같으면 거리순 (규칙 방식)
- emb-small, emb-large: 설명글 임베딩의 코사인 유사도 순, 같으면 거리순

분류 규칙이 약한 이유 (12-06 조사): 평가 세트 20개 중 소분류가 같은 후보가 있는 시나리오는 1개, 중분류는 4개뿐이다.
비 오는 장소는 실외(고분·해변), 후보는 실내(박물관·전시관)라 분류 코드가 "실외 A 대신 실내 B" 관계를 담지 못한다.
그래서 lcls는 대부분 거리순과 같아진다.

임베딩은 embed_places가 미리 만든 파일만 읽고 API를 부르지 않는다. 벡터가 길이 1이라 코사인 유사도 = 내적.
비 오는 장소에 임베딩이 없으면(식당·숙박 등 대체 후보가 아닌 타입) 거리순으로 돌려준다.
"""
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from ai.embed_places import EMBED_DIR, paths

METHODS = ("distance", "lcls", "emb-small", "emb-large")
EMB_MODELS = {"emb-small": "text-embedding-3-small", "emb-large": "text-embedding-3-large"}


class EmbeddingIndex:
    """장소 id → 임베딩 벡터. 1,523곳 × 3,072차원(float32)도 약 18MB라 통째로 메모리에 올린다."""

    def __init__(self, ids: list[str], vectors: np.ndarray) -> None:
        if len(ids) != len(vectors):
            raise ValueError(f"id {len(ids)}개, 벡터 {len(vectors)}개")
        self._row = {cid: i for i, cid in enumerate(ids)}
        self._vectors = vectors

    @classmethod
    def load(cls, model: str, out_dir: Path = EMBED_DIR) -> "EmbeddingIndex":
        npy, meta_path = paths(model, out_dir)
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return cls(meta["ids"], np.load(npy))

    def __contains__(self, cid: str) -> bool:
        return cid in self._row

    def similarities(self, query_id: str, cand_ids: list[str]) -> dict[str, float]:
        """query와 각 후보의 코사인 유사도. 임베딩이 없는 후보는 빠진다."""
        have = [c for c in cand_ids if c in self._row]
        if query_id not in self._row or not have:
            return {}
        sims = self._vectors[[self._row[c] for c in have]] @ self._vectors[self._row[query_id]]
        return {c: float(s) for c, s in zip(have, sims)}


@dataclass(frozen=True)
class Ranked:
    id: str
    score: float   # 방식마다 뜻이 다르다: distance = -km, lcls = 같은 분류 수준(0~3), emb = 코사인 유사도


def lcls_level(a: dict, b: dict) -> int:
    """소분류까지 같으면 3, 중분류 2, 대분류 1, 다르면 0."""
    for level, key in ((3, "lcls3"), (2, "lcls2"), (1, "lcls1")):
        if a.get(key) and a.get(key) == b.get(key):
            return level
    return 0


def rank(rain_id: str, cands: list[dict], places: dict[str, dict], method: str,
         index: EmbeddingIndex | None = None) -> list[Ranked]:
    """cands(recommend_graph.lg_candidates 결과, 거리순)를 method 순으로 다시 정렬한다.

    정렬은 안정 정렬이라 점수가 같으면 원래 순서(거리순, 같은 거리면 id순)를 지킨다. 그래서 결과가 항상 같다.
    """
    if method not in METHODS:
        raise ValueError(f"method는 {METHODS} 중 하나")
    if method == "distance":
        return [Ranked(c["id"], -c["km"]) for c in cands]
    if method == "lcls":
        rain = places[rain_id]
        scored = [Ranked(c["id"], float(lcls_level(rain, places[c["id"]]))) for c in cands]
        return sorted(scored, key=lambda r: -r.score)
    if index is None:
        raise ValueError(f"{method}에는 EmbeddingIndex가 필요하다")
    sims = index.similarities(rain_id, [c["id"] for c in cands])
    if not sims:
        return rank(rain_id, cands, places, "distance")
    # 임베딩이 없는 후보는 맨 뒤(거리순)로
    scored = [Ranked(c["id"], sims.get(c["id"], float("-inf"))) for c in cands]
    return sorted(scored, key=lambda r: -r.score)
