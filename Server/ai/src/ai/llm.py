"""LLM 호출부. 제공자를 바꿔 끼울 수 있게 이 파일 하나에 모은다. (CLAUDE.md "제공자 교체 가능하게")

지금은 OpenAI Responses API를 httpx로 직접 부른다. 응답은 JSON 스키마(strict)로 받고,
호출마다 토큰·응답 시간을 Usage로 돌려준다. (CLAUDE.md "호출마다 토큰·비용을 기록한다")
"""
import json
import time
from dataclasses import asdict, dataclass
from typing import Any, Protocol

import httpx


@dataclass
class Usage:
    model: str
    input_tokens: int
    cached_tokens: int
    output_tokens: int
    reasoning_tokens: int
    seconds: float

    def to_dict(self) -> dict:
        return asdict(self)


class LlmError(Exception):
    pass


class StructuredLlm(Protocol):
    def structured(
        self, model: str, system: str, user: str, schema_name: str, schema: dict[str, Any],
    ) -> tuple[dict, Usage]: ...


class OpenAIResponses:
    URL = "https://api.openai.com/v1/responses"

    def __init__(self, api_key: str, client: httpx.Client | None = None) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY가 비어 있다. Server/ai/.env를 확인한다.")
        self._key = api_key
        self._client = client or httpx.Client(timeout=60)

    def structured(
        self, model: str, system: str, user: str, schema_name: str, schema: dict[str, Any],
    ) -> tuple[dict, Usage]:
        body = {
            "model": model,
            # 시스템 프롬프트를 앞에 고정해 두면 반복 호출에서 프롬프트 캐시가 적용된다.
            "input": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "text": {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}},
        }
        start = time.perf_counter()
        resp = self._client.post(self.URL, headers={"Authorization": f"Bearer {self._key}"}, json=body)
        seconds = time.perf_counter() - start
        data = resp.json()
        if resp.status_code != 200:
            raise LlmError(f"HTTP {resp.status_code}: {data.get('error', {}).get('message')}")

        text = "".join(
            c.get("text", "")
            for item in data.get("output", [])
            if item.get("type") == "message"
            for c in item.get("content", [])
        )
        try:
            result = json.loads(text)
        except json.JSONDecodeError as e:
            raise LlmError(f"JSON 파싱 실패: {text[:200]!r}") from e

        u = data.get("usage", {})
        usage = Usage(
            model=data.get("model", model),
            input_tokens=u.get("input_tokens", 0),
            cached_tokens=(u.get("input_tokens_details") or {}).get("cached_tokens", 0),
            output_tokens=u.get("output_tokens", 0),
            reasoning_tokens=(u.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
            seconds=round(seconds, 2),
        )
        return result, usage


# ---- 임베딩 ----

class Embedder(Protocol):
    def embed(self, model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        """texts와 같은 순서의 벡터 목록과 입력 토큰 수."""
        ...


class OpenAIEmbeddings:
    URL = "https://api.openai.com/v1/embeddings"
    RETRY_STATUS = {429, 500, 502, 503}

    def __init__(self, api_key: str, client: httpx.Client | None = None, retries: int = 3) -> None:
        if not api_key:
            raise ValueError("OPENAI_API_KEY가 비어 있다. Server/ai/.env를 확인한다.")
        self._key = api_key
        self._client = client or httpx.Client(timeout=120)
        self._retries = retries

    def embed(self, model: str, texts: list[str]) -> tuple[list[list[float]], int]:
        for attempt in range(self._retries + 1):
            resp = self._client.post(self.URL, headers={"Authorization": f"Bearer {self._key}"},
                                     json={"model": model, "input": texts})
            if resp.status_code in self.RETRY_STATUS and attempt < self._retries:
                time.sleep(2 ** attempt * 2)   # 2, 4, 8초 기다렸다 다시
                continue
            data = resp.json()
            if resp.status_code != 200:
                raise LlmError(f"HTTP {resp.status_code}: {data.get('error', {}).get('message')}")
            # 응답 순서가 입력 순서와 같다는 보장 대신 index로 맞춘다
            vectors = [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]
            return vectors, data.get("usage", {}).get("prompt_tokens", 0)
        raise AssertionError("unreachable")
