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

- 자동 재시작이 끝나지 않고 예전 코드가 계속 응답할 때가 있다. 시작 때 동작(데이터 읽기, DB 스키마)을 바꿨다면 로그에 `Application startup complete`가 다시 찍혔는지 확인하고, 안 찍혔으면 서버를 끄고 다시 켠다.

## 장소 데이터 수집 (TourAPI)

```powershell
uv run python -m ai.collect_places
```

- 부산 장소 목록(모든 관광 타입)과 대체 후보 타입의 설명글을 `data/places_busan.json`에 저장한다. `data/`는 git에 올리지 않는다.
- 설명글은 장소마다 1회 호출이라 하루 한도를 넘는다. 기본 900회까지 받고 멈추며, 다음 날 같은 명령을 다시 실행하면 이어서 받는다.

## 장소 임베딩 (유사 장소 검색용)

```powershell
uv run python -m ai.embed_places          # text-embedding-3-small, -large 둘 다
```

- 대체 후보 장소(1,523곳)의 "이름 + 분류 이름 + 설명글"을 한 번 임베딩해 `data/embeddings/<모델>.npy`(벡터)와 `.json`(장소 id 순서·메타)으로 저장한다. 추천 요청 때는 API를 부르지 않고 이 파일만 읽는다.
- 같은 글로 이미 만든 파일이 있으면 건너뛴다(`--force`로 다시 만든다). 키는 `OPENAI_API_KEY`(개발·평가용).

## 숙소 데이터 수집 (경로의 출발지·도착지 후보)

```powershell
uv run --group collect python -m ai.collect_lodgings
```

- 행정안전부 숙박업·관광숙박업 인허가 API(공공데이터포털, 키는 `TOUR_API_KEY`와 같음)에서 부산 16개 구·군의 숙소를 받아 `data/origins_busan.json`에 저장한다. 영업 중이고 좌표가 있는 곳만, 좌표는 EPSG:5174 → 위도·경도로 바꾼다.
- 두 데이터에 같은 숙소가 겹친다. 150m 안에서 이름(공백·기호·법인 표기·로마 숫자 정리)이 같거나 한쪽에 들어 있으면 하나로 합친다.
- 좌표 변환 라이브러리 `pyproj`는 `collect` 그룹에만 있어 서버 이미지에는 들어가지 않는다. 수집 뒤 `uv sync`를 하면 다시 빠진다.

## 장소 검색 API

| API | 설명 |
|---|---|
| `GET /places?q=감천&type=12&limit=20&offset=0` | 이름으로 찾기 (공백·대소문자 무시). `q`와 `type`은 생략할 수 있다 |
| `GET /places/{content_id}` | 설명글과 실내 여부를 포함한 상세. 없으면 404 |

| `GET /origins?q=부산역&limit=20&offset=0` | 하루의 출발지·도착지 후보 찾기: 교통 거점 8곳(역·터미널·공항, 고정 목록) + 숙소. 거점이 앞에 온다. `q`를 비우면 거점만 |

- 서버를 시작할 때 `data/places_busan.json`과 `data/indoor_labels.json`을 한 번 읽는다. 장소 데이터가 없으면 서버가 시작되지 않는다. 데이터를 바꾸면 서버를 다시 시작한다.
- `data/origins_busan.json`이 없으면 `/origins`는 교통 거점만 찾는다(서버는 시작된다).

## 추천·날씨 API (앱용)

| API | 설명 |
|---|---|
| `POST /recommend` | 경로(`stops`: `stop_id`, `content_id`, `visit_at`)와 바꿀 장소(`rain_stop_id`)를 받아 실내 대체지를 추천한다. LangGraph(후보 거르기 → 선택 → 검증 → 재시도), 평가와 같은 그래프·프롬프트·조건. 응답의 `recommendation_id`는 피드백 때 보낸다 |
| `POST /feedback` | 추천에 대한 반응. `action`: `accept`(대체지로 바꿈, `content_id` 필수) / `reject`(마음에 드는 곳이 없음, `reasons`·`reason_text` 선택). 성공 204, 없는 추천 404, 이미 받은 추천 409, 규칙 위반 422 |
| `POST /weather/rain` | 경로 장소별 방문 시각의 비 예보(강수형태, 강수확률, 기준 이상 여부). 단기예보 범위(약 3일) 밖이면 `forecast_available: false` |

| `POST /route/legs` | 구간(`from_id`, `to_id`, 선택 `mode`)마다 이동 수단·시간·거리·경로 좌표. 자동이면 도보 15분 이하는 도보, 넘으면 대중교통(대중교통이 더 느리면 도보). 도보 시간은 항상 함께 준다. 도착 시각 계산은 앱이 한다. id는 장소 `content_id` 또는 `/origins`의 id |

- 앱은 장소 id와 방문 시각만 보낸다. 이름·좌표·설명글·실내 여부는 서버 스냅샷에서 찾는다. 없는 장소면 422.
- `POST /recommend`는 `.env`의 **`OPENAI_API_KEY_APP`**(데이터 공유를 켜지 않은 별도 프로젝트 키)만 쓴다. 없으면 503. 사용자 경로가 들어가는 요청이라 개발·평가용 키(`OPENAI_API_KEY`)와 섞지 않는다.
- `POST /weather/rain`은 `KMA_API_KEY`가 없으면 503. 같은 격자(약 5km)의 장소는 기상청을 한 번만 부른다.

## 구간 이동 계산 (`POST /route/legs`)

- **도보:** OSRM(부산, 4km/h) 컨테이너가 필요하다. 로컬은 `Server/osrm/README.md`대로 `127.0.0.1:5001`에 띄운다(`OSRM_URL`). OSRM을 부르지 못하면 502.
- **대중교통:** 카카오맵 대중교통 경로 API(`KAKAO_REST_API_KEY`). 키가 없으면 도보만 계산한다. 응답의 `transit_status`로 이유를 알린다.
  - 정류장까지 걷는 구간은 카카오 응답에 좌표가 없어 OSRM으로 채워 `path`를 잇는다.
  - 서버 전체 하루 상한 `KAKAO_TRANSIT_PER_DAY`(기본 800, 무료 1,000건 아래). 넘으면 캐시나 도보로 답한다.
- **캐시:** 카카오 결과를 SQLite(`var/transit_cache.sqlite3`)에 장소 id 쌍으로 30일 둔다. 30일이 지나면 다음 요청 때 새로 받고, 받지 못하면 만료된 값을 `transit_stale: true`로 쓴다. 대중교통 경로가 없다는 결과도 저장한다.
  - **부산 버스·지하철 노선 개편 공지가 나오면 캐시를 비운다:** `uv run python -m ai.transit_cache --clear` (배포 서버: `docker compose exec ai python -m ai.transit_cache --clear`). `--stats`로 건수·크기를 본다.
- 호출 제한: 같은 IP 1분 30회, 서버 전체 하루 3,000회(`ROUTE_PER_MINUTE`, `ROUTE_PER_DAY`).

## 앱 키와 호출 제한 (공개 서버용)

공개 주소에 올렸을 때 주소만 알아낸 사람이 API를 부르거나, 내 OpenAI 키로 과금되는 추천을 반복해서 부르지 못하게 한다 (`ai/guard.py`).

| 장치 | 내용 | 설정 (`.env`) |
|---|---|---|
| 앱 키 | `/health`를 뺀 앱용 API(`/places`, `/recommend`, `/feedback`, `/weather/rain`)는 `X-App-Key` 헤더가 맞아야 한다. 없거나 틀리면 401 | `APP_API_KEY` (비우면 검사하지 않음: 로컬 개발용) |
| 추천 호출 제한 | `POST /recommend`만. 같은 IP에서 1분에 5번, 서버 전체로 하루(한국 날짜) 100번까지. 넘으면 429와 `Retry-After` | `RECOMMEND_PER_MINUTE`, `RECOMMEND_PER_DAY` |

- 앱 키는 APK를 뜯으면 꺼낼 수 있는 값이라 완전한 보안이 아니다. 그래서 비용이 드는 추천에는 하루 한도를 함께 건다. 키가 새어 나가도 하루 비용의 상한이 정해지고, OpenAI 대시보드의 월 사용 한도($10)가 두 번째 상한이다.
- 카운터는 메모리에 있다(서버 하나, 워커 1개). 서버를 다시 시작하면 처음부터 센다.
- 키를 만들 때: `python -c "import secrets; print(secrets.token_urlsafe(32))"`

## 추천 피드백 저장

추천과 사용자 반응을 SQLite 파일 하나(`var/feedback.sqlite3`, git 제외)에 남긴다. 위치는 `.env`의 `FEEDBACK_DB_PATH`로 바꿀 수 있다.

| 저장하는 것 | 내용 |
|---|---|
| 추천 기록 (`/recommend`마다) | 받은 경로(장소 id, 방문 시각), 바꿀 장소, 추천한 장소와 이유·거리, 후보 수, 시도 횟수, 모델, 그래프 버전, 토큰 수, 시각 |
| 피드백 (추천 하나에 한 번) | 수락/거절, 수락한 장소, 거절 사유 코드, 기타 사유 글, 시각 |

- **익명 기록이다.** 기기 id·계정·위치는 받지 않는다. 단 **기타 사유 글은 사용자가 쓴 그대로 저장**된다.
- 피드백이 없는 추천은 "무응답"이다(시트를 그냥 닫음). 거절 사유 화면에서 닫으면 사유 없는 거절로 저장된다.
- 거절 사유 코드는 평가 측정 항목에 맞춰 두었다: `too_far`(거리), `not_similar`(유사도), `not_indoor`(실내 조건), `not_interested`(취향), `closed`(운영 시간), `other`(기타 글, 200자까지).
- 스키마가 바뀌면 서버 시작 때 기존 파일에 열을 추가한다(`PRAGMA user_version`). 저장부는 `FeedbackStore` 인터페이스라 배포 환경에 맞게 다른 DB로 바꿀 수 있다.

## 테스트

```powershell
uv run python -m pytest
```

## 서버 확인

- 상태 확인: http://127.0.0.1:8000/health
- API 문서(자동 생성): http://127.0.0.1:8000/docs
