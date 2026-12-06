"""대체 후보 장소를 미리 임베딩해 파일로 저장한다. (4주차 임베딩 1단계, 12-05·12-06 결정)

    uv run python -m ai.embed_places                       # small, large 둘 다
    uv run python -m ai.embed_places --model text-embedding-3-small

- 대상: 스냅샷의 대체 후보(role=candidate) 전체. 평가 시나리오의 비 오는 장소도 모두 여기에 있다.
- 임베딩할 글: 이름 + 분류 이름(대 > 중 > 소) + 설명글 전체 (place_text).
- 결과: data/embeddings/<모델>.npy (float32, 행 = ids 순서) + <모델>.json (메타·ids).
  요청 때는 API를 부르지 않고 이 파일만 읽어 코사인 유사도를 잰다. data/는 git에 올리지 않는다.
- 같은 모델·같은 글로 이미 만든 파일이 있으면 건너뛴다(--force로 다시 만든다).
  글이 바뀌었는지는 모든 글을 이어 붙인 해시(text_sha256)로 확인한다.
- 키는 개발·평가용 OPENAI_API_KEY. 공개 관광 정보만 보낸다.
"""
import argparse
import hashlib
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from ai.collect_places import DATA_DIR, KST, PLACES_FILE
from ai.config import settings
from ai.llm import Embedder, OpenAIEmbeddings

EMBED_DIR = DATA_DIR / "embeddings"
LCLS_NAMES_FILE = DATA_DIR / "lcls_names.json"
MODELS = ("text-embedding-3-small", "text-embedding-3-large")
BATCH = 100            # 한 요청에 보내는 글 수 (API 한도 2,048개보다 훨씬 작게)
TEXT_FORMAT = 1        # place_text 형식을 바꾸면 올린다


def place_text(p: dict, names: dict[str, str]) -> str:
    cats = [names.get(p.get(k) or "", "") for k in ("lcls1", "lcls2", "lcls3")]
    lines = [p["title"]]
    if any(cats):
        lines.append("분류: " + " > ".join(c for c in cats if c))
    if p.get("overview"):
        lines.append(p["overview"].strip())
    return "\n".join(lines)


def paths(model: str, out_dir: Path) -> tuple[Path, Path]:
    return out_dir / f"{model}.npy", out_dir / f"{model}.json"


def embed_places(places: list[dict], names: dict[str, str], model: str, embedder: Embedder,
                 out_dir: Path = EMBED_DIR, snapshot: str = "", force: bool = False) -> dict:
    """임베딩 파일을 만들고 메타를 돌려준다. 이미 같은 것이 있으면 그 메타를 돌려준다(skipped=True)."""
    cands = [p for p in places if p.get("role") == "candidate"]
    ids = [p["contentid"] for p in cands]
    texts = [place_text(p, names) for p in cands]
    text_hash = hashlib.sha256("\x00".join(texts).encode("utf-8")).hexdigest()

    npy, meta_path = paths(model, out_dir)
    if not force and npy.exists() and meta_path.exists():
        old = json.loads(meta_path.read_text(encoding="utf-8"))
        if old.get("text_sha256") == text_hash and old.get("ids") == ids:
            return {**old, "skipped": True}

    vectors: list[list[float]] = []
    tokens = 0
    start = time.perf_counter()
    for i in range(0, len(texts), BATCH):
        vecs, t = embedder.embed(model, texts[i:i + BATCH])
        if len(vecs) != len(texts[i:i + BATCH]):
            raise ValueError(f"벡터 수가 다르다: 보낸 {len(texts[i:i + BATCH])}, 받은 {len(vecs)}")
        vectors.extend(vecs)
        tokens += t
        print(f"  {model}: {min(i + BATCH, len(texts))}/{len(texts)}")
    seconds = round(time.perf_counter() - start, 1)

    arr = np.asarray(vectors, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=1)
    meta = {
        "model": model,
        "created_at": datetime.now(KST).isoformat(timespec="seconds"),
        "snapshot_collected_at": snapshot,
        "text_format": TEXT_FORMAT,
        "count": len(ids),
        "dims": int(arr.shape[1]),
        "input_tokens": tokens,
        "seconds": seconds,
        # OpenAI 임베딩은 길이 1로 정규화되어 나온다. 그러면 코사인 유사도 = 내적이라 확인해 둔다
        "norm_min": round(float(norms.min()), 4),
        "norm_max": round(float(norms.max()), 4),
        "text_sha256": text_hash,
        "ids": ids,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    np.save(npy, arr)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return {**meta, "skipped": False}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=MODELS, action="append", help="생략하면 둘 다")
    ap.add_argument("--force", action="store_true", help="이미 있어도 다시 만든다")
    args = ap.parse_args()

    snap = json.loads(PLACES_FILE.read_text(encoding="utf-8"))
    names = json.loads(LCLS_NAMES_FILE.read_text(encoding="utf-8"))
    embedder = OpenAIEmbeddings(settings.openai_api_key)
    for model in args.model or MODELS:
        m = embed_places(snap["places"], names, model, embedder,
                         snapshot=snap["meta"]["collected_at"], force=args.force)
        state = "이미 있음, 건너뜀" if m["skipped"] else f"{m['seconds']}초"
        print(f"{model}: {m['count']}곳 × {m['dims']}차원, 입력 {m['input_tokens']:,}토큰 ({state}), "
              f"벡터 길이 {m['norm_min']}~{m['norm_max']}")


if __name__ == "__main__":
    main()
