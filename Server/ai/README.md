# TripVision AI 서버

대체 여행지를 추천하고, 추천 결과가 실제 데이터에 있는지 검증하는 Python 서버.

## 실행

```powershell
# 1) 처음 한 번: 키 파일 준비 (.env 는 커밋하지 않는다)
Copy-Item .env.example .env

# 2) 의존성 설치 (uv 필요)
uv sync

# 3) 개발 서버 실행 (코드 변경 시 자동 재시작)
uv run uvicorn ai.main:app --reload
```

## 장소 데이터 수집 (TourAPI)

```powershell
uv run python -m ai.collect_places
```

- 부산 장소 목록(모든 관광 타입)과 대체 후보 타입의 설명글을 `data/places_busan.json`에 저장한다. `data/`는 git에 올리지 않는다.
- 설명글은 장소마다 1회 호출이라 하루 한도를 넘는다. 기본 900회까지 받고 멈추며, 다음 날 같은 명령을 다시 실행하면 이어서 받는다.

## 장소 검색 API

| API | 설명 |
|---|---|
| `GET /places?q=감천&type=12&limit=20&offset=0` | 이름으로 찾기 (공백·대소문자 무시). `q`와 `type`은 생략할 수 있다 |
| `GET /places/{content_id}` | 설명글과 실내 여부를 포함한 상세. 없으면 404 |

- 서버를 시작할 때 `data/places_busan.json`과 `data/indoor_labels.json`을 한 번 읽는다. 장소 데이터가 없으면 서버가 시작되지 않는다. 데이터를 바꾸면 서버를 다시 시작한다.

## 추천·날씨 API (앱용)

| API | 설명 |
|---|---|
| `POST /recommend` | 경로(`stops`: `stop_id`, `content_id`, `visit_at`)와 바꿀 장소(`rain_stop_id`)를 받아 실내 대체지를 추천한다. LangGraph(후보 거르기 → 선택 → 검증 → 재시도), 평가와 같은 그래프·프롬프트·조건 |
| `POST /weather/rain` | 경로 장소별 방문 시각의 비 예보(강수형태, 강수확률, 기준 이상 여부). 단기예보 범위(약 3일) 밖이면 `forecast_available: false` |

- 앱은 장소 id와 방문 시각만 보낸다. 이름·좌표·설명글·실내 여부는 서버 스냅샷에서 찾는다. 없는 장소면 422.
- `POST /recommend`는 `.env`의 **`OPENAI_API_KEY_APP`**(데이터 공유를 켜지 않은 별도 프로젝트 키)만 쓴다. 없으면 503. 사용자 경로가 들어가는 요청이라 개발·평가용 키(`OPENAI_API_KEY`)와 섞지 않는다.
- `POST /weather/rain`은 `KMA_API_KEY`가 없으면 503. 같은 격자(약 5km)의 장소는 기상청을 한 번만 부른다.

## 테스트

```powershell
uv run python -m pytest
```

## 서버 확인

- 상태 확인: http://127.0.0.1:8000/health
- API 문서(자동 생성): http://127.0.0.1:8000/docs
