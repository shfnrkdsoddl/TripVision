"""카카오 대중교통 결과 캐시 (SQLite, 30일). 결정: docs/devlog.md 2026-12-14 세부 2

- 키는 장소 id 쌍("출발 id>도착 id"). 좌표는 1m만 달라도 다른 키가 된다.
- 30일이 지나면 "만료"다. 다음 요청 때 새로 받고, 받지 못하면(쿼터 소진 등) 만료된 값을 오래된 정보로 쓴다.
- 대중교통 경로가 없다는 결과도 저장한다(같은 구간을 매번 다시 묻지 않게).
- 카카오 운영정책: 캐시는 사용자 환경 개선 목적으로만, 최신 데이터로 유지. → 30일 상한 + 노선 개편 공지 때 비운다:
      uv run python -m ai.transit_cache --clear        (배포 서버: docker compose exec ai python -m ai.transit_cache --clear)
      uv run python -m ai.transit_cache --stats
"""
import argparse
import json
import sqlite3
import threading
from dataclasses import asdict
from datetime import datetime, timedelta

from ai.collect_places import KST
from ai.config import settings
from ai.routing import TransitRoute, TransitStep


class CachedTransit:
    def __init__(self, route: TransitRoute | None, fetched_at: datetime, fresh: bool) -> None:
        self.route = route              # None이면 "대중교통 경로 없음"을 저장한 것
        self.fetched_at = fetched_at
        self.fresh = fresh


class TransitCache:
    def __init__(self, path, ttl_days: int = 30) -> None:
        if str(path) != ":memory:":
            path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), check_same_thread=False)
        self._lock = threading.Lock()
        self._ttl = timedelta(days=ttl_days)
        with self._lock, self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS transit_cache (key TEXT PRIMARY KEY, fetched_at TEXT NOT NULL, route TEXT)"
            )

    @staticmethod
    def key(from_id: str, to_id: str) -> str:
        return f"{from_id}>{to_id}"

    def get(self, key: str, now: datetime | None = None) -> CachedTransit | None:
        with self._lock:
            row = self._conn.execute("SELECT fetched_at, route FROM transit_cache WHERE key = ?", (key,)).fetchone()
        if row is None:
            return None
        fetched_at = datetime.fromisoformat(row[0])
        now = now or datetime.now(KST)
        return CachedTransit(_load(row[1]), fetched_at, now - fetched_at < self._ttl)

    def put(self, key: str, route: TransitRoute | None, now: datetime | None = None) -> datetime:
        fetched_at = now or datetime.now(KST)
        payload = json.dumps(asdict(route), ensure_ascii=False) if route else None
        with self._lock, self._conn:
            self._conn.execute("INSERT OR REPLACE INTO transit_cache VALUES (?, ?, ?)",
                               (key, fetched_at.isoformat(timespec="seconds"), payload))
        return fetched_at

    def clear(self) -> int:
        with self._lock, self._conn:
            return self._conn.execute("DELETE FROM transit_cache").rowcount

    def stats(self, now: datetime | None = None) -> dict:
        now = now or datetime.now(KST)
        with self._lock:
            rows = self._conn.execute("SELECT fetched_at, length(route) FROM transit_cache").fetchall()
        fresh = sum(1 for at, _ in rows if now - datetime.fromisoformat(at) < self._ttl)
        return {"total": len(rows), "fresh": fresh, "expired": len(rows) - fresh,
                "no_route": sum(1 for _, n in rows if n is None), "bytes": sum(n or 0 for _, n in rows)}


def _load(payload: str | None) -> TransitRoute | None:
    if payload is None:
        return None
    d = json.loads(payload)
    d["steps"] = [TransitStep(**{**s, "path": [tuple(p) for p in s["path"]]}) for s in d["steps"]]
    return TransitRoute(**d)


def main() -> None:
    parser = argparse.ArgumentParser(description="카카오 대중교통 캐시 관리")
    parser.add_argument("--clear", action="store_true", help="모두 지운다 (부산 버스·지하철 노선 개편 공지 때)")
    parser.add_argument("--stats", action="store_true", help="건수와 크기")
    args = parser.parse_args()
    cache = TransitCache(settings.transit_cache_path, settings.transit_cache_days)
    if args.clear:
        print(f"지웠다: {cache.clear()}건")
    print(cache.stats())


if __name__ == "__main__":
    main()
