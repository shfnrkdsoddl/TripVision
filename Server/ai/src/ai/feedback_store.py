"""추천 기록과 사용자 피드백(수락·거절) 저장. (POST /recommend, POST /feedback)

- 추천할 때 서버가 그 추천의 조건(경로, 후보 수, 고른 곳과 이유, 모델, 그래프 버전)을 먼저 저장하고
  recommendation_id를 돌려준다. 앱은 피드백 때 id + 행동 + 고른 장소만 보낸다.
  서버가 추천 조건을 모두 알고 있어 "그래프 버전별 수락률" 같은 분석을 바로 할 수 있다.
- 피드백이 오지 않은 추천은 "무응답"으로 남는다 (시트를 그냥 닫은 경우).
- 익명 기록: 기기 id·계정을 받지 않는다. 경로는 장소 id와 방문 시각만 있다.
- 저장부는 FeedbackStore 인터페이스로 감싼다. 지금은 SQLite 파일 하나(파이썬 기본 sqlite3, 의존성 없음).
  배포 환경이 파일을 유지하지 못하거나(컨테이너 PaaS) Spring 서버가 생기면 다른 구현으로 바꾼다 (12-06 결정).
"""
import json
import sqlite3
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal, Protocol

from ai.collect_places import KST

Action = Literal["accept", "reject"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS recommendations (
    id            TEXT PRIMARY KEY,           -- uuid4. 앱에 돌려주는 recommendation_id
    created_at    TEXT NOT NULL,              -- 한국 시각 ISO
    graph_version INTEGER NOT NULL,
    model         TEXT NOT NULL,
    request       TEXT NOT NULL,              -- JSON: {stops: [{stop_id, content_id, visit_at}], rain_stop_id}
    alternatives  TEXT NOT NULL,              -- JSON: [{content_id, title, km, detour_km, reason}]
    candidates    INTEGER NOT NULL,
    attempts      INTEGER NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    recommendation_id TEXT PRIMARY KEY REFERENCES recommendations(id),  -- 추천 하나에 피드백 하나
    action            TEXT NOT NULL CHECK (action IN ('accept', 'reject')),
    content_id        TEXT,                   -- accept면 고른 장소, reject면 NULL
    created_at        TEXT NOT NULL
);
"""


class FeedbackError(ValueError):
    """잘못된 피드백. API에서 code에 따라 404 / 409 / 422로 돌려준다."""

    def __init__(self, code: Literal["not_found", "duplicate", "invalid"], message: str) -> None:
        super().__init__(message)
        self.code = code


class FeedbackStore(Protocol):
    def save_recommendation(self, request: dict, result: dict) -> str: ...
    def save_feedback(self, recommendation_id: str, action: Action, content_id: str | None) -> None: ...


def _now() -> str:
    return datetime.now(KST).replace(tzinfo=None).isoformat(timespec="seconds")


class SqliteFeedbackStore:
    """SQLite 파일 하나. 연결 하나를 잠금으로 나눠 쓴다.

    FastAPI는 동기 엔드포인트를 여러 스레드에서 돌린다. sqlite3 연결은 기본적으로 만든 스레드에서만 쓸 수 있어
    check_same_thread=False로 열고, 동시에 쓰지 않도록 Lock을 건다. 요청이 적은 MVP에는 이걸로 충분하다.
    path=":memory:"면 테스트용 메모리 DB.
    """

    def __init__(self, path: str | Path) -> None:
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(SCHEMA)
        self._lock = threading.Lock()

    def save_recommendation(self, request: dict, result: dict) -> str:
        rec_id = str(uuid.uuid4())
        meta = result["meta"]
        alternatives = [{k: a[k] for k in ("content_id", "title", "km", "detour_km", "reason")}
                        for a in result["alternatives"]]
        with self._lock, self._conn:   # with conn: 끝나면 commit, 예외면 rollback
            self._conn.execute(
                "INSERT INTO recommendations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (rec_id, _now(), meta["graph_version"], meta["model"],
                 json.dumps(request, ensure_ascii=False, default=str),
                 json.dumps(alternatives, ensure_ascii=False),
                 meta["candidates"], meta["attempts"], meta["input_tokens"], meta["output_tokens"]),
            )
        return rec_id

    def save_feedback(self, recommendation_id: str, action: Action, content_id: str | None) -> None:
        with self._lock, self._conn:
            row = self._conn.execute(
                "SELECT alternatives FROM recommendations WHERE id = ?", (recommendation_id,)).fetchone()
            if row is None:
                raise FeedbackError("not_found", f"recommendation_id={recommendation_id}가 없다")
            if action == "accept":
                offered = {a["content_id"] for a in json.loads(row[0])}
                if content_id not in offered:
                    raise FeedbackError("invalid", f"content_id={content_id}는 이 추천에서 제안한 장소가 아니다")
            elif content_id is not None:
                raise FeedbackError("invalid", "reject에는 content_id를 보내지 않는다")
            try:
                self._conn.execute("INSERT INTO feedback VALUES (?, ?, ?, ?)",
                                   (recommendation_id, action, content_id, _now()))
            except sqlite3.IntegrityError:
                raise FeedbackError("duplicate", "이미 피드백을 받은 추천이다") from None
