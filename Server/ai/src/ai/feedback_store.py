"""추천 기록과 사용자 피드백(수락·거절) 저장. (POST /recommend, POST /feedback)

- 추천할 때 서버가 그 추천의 조건(경로, 후보 수, 고른 곳과 이유, 모델, 그래프 버전)을 먼저 저장하고
  recommendation_id를 돌려준다. 앱은 피드백 때 id + 행동 + 고른 장소만 보낸다.
  서버가 추천 조건을 모두 알고 있어 "그래프 버전별 수락률" 같은 분석을 바로 할 수 있다.
- 피드백이 오지 않은 추천은 "무응답"으로 남는다 (시트를 그냥 닫은 경우).
- 거절에는 사유를 붙일 수 있다(선택, 여러 개). 사유 코드는 평가 측정 항목과 맞춰 두어
  오프라인 수치(거리·유사도·실내 위반)를 실제 사용자 반응과 대조할 수 있게 한다 (12-06 결정).
- 익명 기록: 기기 id·계정을 받지 않는다. 경로는 장소 id와 방문 시각만 있다.
  단, 기타 사유(reason_text)는 사용자가 쓴 글을 그대로 저장한다.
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
# 거절 사유 코드. 화면 문구는 앱이 가진다(문구를 바꿔도 쌓인 데이터의 의미가 같다). 괄호는 연결되는 평가 지표
RejectReason = Literal[
    "too_far",       # 너무 멀다 (이동·우회 거리)
    "not_similar",   # 원래 장소와 성격이 다르다 (유사도, 심판 점수)
    "not_indoor",    # 비를 피하기 어렵다 (실내 조건 위반)
    "not_interested",  # 이미 가 봤거나 관심 없다 (개인 취향, 지금은 지표 없음)
    "closed",        # 문을 닫았거나 시간이 안 맞는다 (운영 시간)
    "other",         # 기타. reason_text를 함께 보낼 수 있다
]
REASON_TEXT_MAX = 200

SCHEMA = """
CREATE TABLE IF NOT EXISTS recommendations (
    id            TEXT PRIMARY KEY,           -- uuid4. 앱에 돌려주는 recommendation_id
    created_at    TEXT NOT NULL,              -- 한국 시각 ISO
    graph_version INTEGER NOT NULL,
    model         TEXT NOT NULL,
    request       TEXT NOT NULL,              -- JSON: {stops: [{stop_id, content_id, visit_at}], rain_stop_id}
    alternatives  TEXT NOT NULL,              -- JSON: [{content_id, title, km, detour_km, added_minutes(12-20부터), reason}]
    candidates    INTEGER NOT NULL,
    attempts      INTEGER NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS feedback (
    recommendation_id TEXT PRIMARY KEY REFERENCES recommendations(id),  -- 추천 하나에 피드백 하나
    action            TEXT NOT NULL CHECK (action IN ('accept', 'reject')),
    content_id        TEXT,                   -- accept면 고른 장소, reject면 NULL
    created_at        TEXT NOT NULL,
    reasons           TEXT,                   -- reject 사유 코드 JSON 배열. 건너뛰었거나 accept면 NULL
    reason_text       TEXT                    -- 기타 사유 글 (reasons에 other가 있을 때만)
);
"""
SCHEMA_VERSION = 2   # 1: 12-06 수락·거절, 2: 12-06 거절 사유

# 이미 있는 DB 파일을 버전에 맞게 고친다. PRAGMA user_version에 적용한 버전을 기록한다
MIGRATIONS = {
    2: "ALTER TABLE feedback ADD COLUMN reasons TEXT; ALTER TABLE feedback ADD COLUMN reason_text TEXT;",
}


class FeedbackError(ValueError):
    """잘못된 피드백. API에서 code에 따라 404 / 409 / 422로 돌려준다."""

    def __init__(self, code: Literal["not_found", "duplicate", "invalid"], message: str) -> None:
        super().__init__(message)
        self.code = code


class FeedbackStore(Protocol):
    def save_recommendation(self, request: dict, result: dict) -> str: ...
    def save_feedback(self, recommendation_id: str, action: Action, content_id: str | None,
                      reasons: list[RejectReason] | None = None, reason_text: str | None = None) -> None: ...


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
        self._migrate()
        self._lock = threading.Lock()

    def _migrate(self) -> None:
        version = self._conn.execute("PRAGMA user_version").fetchone()[0]
        has_tables = self._conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'feedback'").fetchone() is not None
        if not has_tables:
            self._conn.executescript(SCHEMA)          # 새 파일: 최신 스키마로 바로 만든다
        else:
            for v in range(max(version, 1) + 1, SCHEMA_VERSION + 1):
                self._conn.executescript(MIGRATIONS[v])
        self._conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def save_recommendation(self, request: dict, result: dict) -> str:
        rec_id = str(uuid.uuid4())
        meta = result["meta"]
        alternatives = [{k: a[k] for k in ("content_id", "title", "km", "detour_km", "added_minutes", "reason")}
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

    def save_feedback(self, recommendation_id: str, action: Action, content_id: str | None,
                      reasons: list[RejectReason] | None = None, reason_text: str | None = None) -> None:
        reasons = list(dict.fromkeys(reasons or [])) or None      # 중복 제거, 빈 목록은 "건너뜀"(NULL)
        reason_text = (reason_text or "").strip() or None
        if action == "accept" and (reasons or reason_text):
            raise FeedbackError("invalid", "accept에는 사유를 보내지 않는다")
        if reason_text and "other" not in (reasons or []):
            raise FeedbackError("invalid", "reason_text는 reasons에 other가 있을 때만 보낸다")
        if reason_text and len(reason_text) > REASON_TEXT_MAX:
            raise FeedbackError("invalid", f"reason_text는 {REASON_TEXT_MAX}자까지")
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
                self._conn.execute(
                    "INSERT INTO feedback VALUES (?, ?, ?, ?, ?, ?)",
                    (recommendation_id, action, content_id, _now(),
                     json.dumps(reasons) if reasons else None, reason_text))
            except sqlite3.IntegrityError:
                raise FeedbackError("duplicate", "이미 피드백을 받은 추천이다") from None
