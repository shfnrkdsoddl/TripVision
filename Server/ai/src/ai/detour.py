"""우회 시간: 비 오는 장소를 대체지로 바꿀 때 늘어나는 이동 시간. (결정: docs/devlog.md 2026-12-20)

- 후보 거르기는 **도보 시간**(OSRM, 4km/h)으로 한다. 무료이고 항상 같은 값이라 평가를 재현할 수 있다.
  직선거리는 바다·산을 보지 못한다. 3판 추천 117건 중 20건이 실제로는 30분 넘게 더 걸었고,
  영도의 한 곳은 직선 +1.6km인데 걸어서 +221분이었다.
- 상한 +45분은 2·3판의 직선 +3km를 4km/h로 바꾼 값이다. 기준의 세기는 그대로 두고 "직선 → 실제 길"만 바꾼다.
- 앞뒤 장소가 없으면(하루의 첫·마지막 장소) 그날 출발지·도착지를 쓴다. 둘 다 없으면 그쪽 이동은 세지 않는다.
"""
import json
import math
from pathlib import Path
from typing import Protocol

from ai.make_scenarios import EVAL_DIR

MAX_DETOUR_MIN = 45.0
WALK_MINUTES_FILE = EVAL_DIR / "walk_minutes.json"


class WalkTimes(Protocol):
    def table(self, sources: list[dict], destinations: list[dict]) -> list[list[float]]:
        """sources × destinations 도보 시간(분). 길이 없으면 math.inf. 지점은 {contentid, lat, lon}."""
        ...


class FileWalkTimes:
    """평가용: 저장해 둔 값만 쓴다(eval/walk_minutes.json, 만들기: ai.eval_walk_times). 없는 쌍은 KeyError로 드러낸다."""

    def __init__(self, minutes: dict[str, float]) -> None:
        self._minutes = minutes

    @classmethod
    def load(cls, path: Path = WALK_MINUTES_FILE) -> "FileWalkTimes":
        return cls(json.loads(path.read_text(encoding="utf-8"))["minutes"])

    def table(self, sources: list[dict], destinations: list[dict]) -> list[list[float]]:
        return [[self._minutes[pair_key(a, b)] for b in destinations] for a in sources]


def pair_key(a: dict, b: dict) -> str:
    return f"{a['contentid']}>{b['contentid']}"


def neighbors(scenario: dict) -> tuple[dict | None, dict | None]:
    """비 오는 장소의 (앞 지점, 다음 지점). 첫·마지막 장소면 출발지·도착지(있을 때만)."""
    stops, i = scenario["stops"], scenario["rain"]["stop_order"]
    prev = stops[i - 1] if i > 0 else scenario.get("start")
    nxt = stops[i + 1] if i + 1 < len(stops) else scenario.get("end")
    return prev, nxt


def walk_detours(scenario: dict, alts: list[dict], walk: WalkTimes) -> list[float]:
    """대체지마다 늘어나는 도보 시간(분, 줄면 음수). (앞 → 대체지 → 다음) − (앞 → 비 오는 장소 → 다음)"""
    if not alts:
        return []
    rain = scenario["stops"][scenario["rain"]["stop_order"]]
    prev, nxt = neighbors(scenario)
    points = [rain, *alts]
    total = [0.0] * len(points)
    if prev is not None:
        total = [t + m for t, m in zip(total, walk.table([prev], points)[0])]
    if nxt is not None:
        total = [t + row[0] for t, row in zip(total, walk.table(points, [nxt]))]
    if math.isinf(total[0]):      # 원래 장소까지 걸어갈 길이 없으면 비교할 기준이 없다
        return [0.0 if math.isinf(t) else -math.inf for t in total[1:]]
    return [t - total[0] for t in total[1:]]
