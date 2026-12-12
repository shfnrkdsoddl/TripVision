# TripVision (가제)

여행 중 비 예보로 계획에 차질이 생기면 알려 주고, **지금 경로에 어울리는 실내 대체지를 이유와 함께 추천**하는 Android 앱.

2021년 팀 졸업작품 TripVision의 기획을 바탕으로, 개인 프로젝트로 처음부터 다시 만들었다.

> **진행 상태: MVP 완성, 데모 서버 배포 (2026-12-12 기준)**
> 경로 만들기·지도, 비 예보 경고 알림, LangGraph 대체지 추천(후보 거르기 → 선택 → 존재 검증 → 재시도), 추천 수락·거절 피드백이 동작한다.
> AI 서버는 AWS EC2에서 HTTPS로 돌고 있고, 앱은 Play 스토어 공개를 목표로 다듬는 중이다.

## 시연

https://github.com/user-attachments/assets/9b708c65-d812-4590-a447-c850079613be

| 비 예보 알림 | 경로 상세 (경고) | 대체지 추천 | 피드백 |
|---|---|---|---|
| <img src="docs/screenshots/2026-12-09/0_rain_notification.png" width="200"> | <img src="docs/screenshots/2026-12-09/2a_weather_warning_banner.png" width="200"> | <img src="docs/screenshots/2026-12-09/3_recommend_sheet.png" width="200"> | <img src="docs/screenshots/2026-12-09/4_feedback_thanks.png" width="200"> |

## 2021년과 무엇이 다른가

2021년에는 다른 사용자들의 여행 경로로 RNN을 학습해 추천하려 했다. 하지만 신규 앱이라 경로 데이터를 모을 수 없었고(콜드 스타트), 실제로는 **같은 테마의 장소로 목록을 채우는 수준**에 그쳤다.

이번에는 문제를 다시 정의했다. 다른 사용자의 데이터 대신 **장소 정보와 사용자의 현재 경로**를 근거로 추천한다.

| | 2021 원본 | 재구축 |
|---|---|---|
| 추천 근거 | 다른 사용자들의 경로 (RNN) | 장소 속성 + 사용자의 현재 경로 맥락 (LLM) |
| 필요한 데이터 | 대량의 사용자 경로 → 확보 실패 | 공공 관광 데이터만으로 가능 → 첫 사용자부터 동작 |
| 결과 | 같은 테마로 목록 채우기 | 왜 비슷한지 이유와 함께 추천 |
| 신뢰성 | 검증 없음 | 추천 장소가 실제 데이터에 있는지 검증 |

사용자 데이터는 버리지 않는다. 추천마다 수락·거절과 거절 사유를 기록해, 쌓이면 추천을 개선하는 데 쓴다.

## 결과: LLM 한 번 부르기 → 그래프 + 임베딩

같은 평가 세트(부산 경로 시나리오 20개 × 3회)로 방식을 바꿔 가며 쟀다. 추천 모델은 모두 `gpt-5.4-mini`, 경험 유사도는 LLM 심판(`gpt-5.4`, 1~5점)이 채점했다. 심판은 쓰기 전에 직접 채점한 결과와 블라인드로 대조했다.

| 지표 | B0: LLM 지식만 | B2: + 주변 후보·설명글 | **LG3: 그래프 + 임베딩** |
|---|---|---|---|
| 쓸 수 있는 추천 | 49.2% | 97.5% | **100%** |
| 데이터에 없는 장소 | 14.2% | 0% | **0%** |
| 실내 조건 위반 | 6.7% | 2.5% | **0%** |
| 경험 유사도 (심판, 5점) | 2.39 | 2.55 | **2.88** |
| 평균 입력 토큰 | 359 | 10,466 | **3,289** |
| 평균 응답 시간 | 2.20초 | 2.70초 | 2.87초 |

- LLM에 맡기기만 한 B0는 추천의 절반만 쓸 수 있었고, 14%는 데이터에 없는 장소였다.
- LG3는 B2보다 경험 유사도가 **+0.33**(부트스트랩 95% 구간 +0.13 ~ +0.58) 높으면서 입력 토큰은 B2의 **31%** 수준이다.
- 한계: 시나리오 20개라 단계 하나하나의 효과는 구간이 0에 걸치는 경우가 많다. 쌓인 효과(B2 → LG3)만 구간이 0 위로 분명하다.
- 전체 표, 중간 단계(B1, LG2), 측정 조건은 [`docs/eval-design.md`](docs/eval-design.md)에 있다.

## 추천은 이렇게 동작한다

```mermaid
flowchart LR
    A[앱: 경로 + 바꿀 장소] --> B[후보 거르기<br/>실내·5km·우회 +3km]
    B --> C[임베딩 유사도<br/>상위 15곳]
    C --> D[LLM 선택<br/>2곳 + 이유]
    D --> E{존재 검증<br/>후보 목록에 있나}
    E -- 통과 --> F[앱에 응답]
    E -- 실패, 최대 2번 더 --> D
```

- **후보 거르기(코드):** 실내 판단(분류 코드 규칙 + 애매한 곳만 LLM + 직접 검수), 거리, 경로 중복, 우회 거리처럼 미리 계산할 수 있는 조건은 LLM에 맡기지 않는다.
- **임베딩:** 장소 설명글을 미리 한 번 임베딩해 두고(`text-embedding-3-small`), 요청 때는 파일에서 비교만 한다. 거리순·분류 코드 규칙은 심판이 좋게 본 장소를 무작위보다 앞에 두지 못했고(순서 맞춤률 0.44·0.46), 임베딩은 0.78이었다.
- **검증·재시도:** LLM이 목록에 없는 장소를 고르면 문제를 알려 주고 다시 고르게 한다. 틀린 장소는 사용자에게 보이지 않는다.
- **응답 시간:** 배포 서버에서 잰 처리 시간의 99% 이상이 LLM 응답 대기다(서버 3.5초 중 LLM 3.5초, 후보 거르기 1ms, 네트워크 0.7초). 그래서 서버 리전을 옮기는 대신 모델과 진행 표시를 개선 후보로 둔다.

## 시스템 구성

```mermaid
flowchart LR
    App[Android 앱<br/>경로는 기기 Room] -- HTTPS + 앱 키 --> Caddy
    subgraph EC2 [AWS EC2 · Docker Compose]
        Caddy[Caddy<br/>HTTPS 자동 갱신] --> AI[AI 서버<br/>FastAPI + LangGraph]
        AI --- DB[(피드백 SQLite<br/>볼륨)]
    end
    AI --> OpenAI[OpenAI API]
    AI --> KMA[기상청 단기예보]
```

- **경로는 기기에만 둔다(Room).** 로그인 없이 바로 쓰고, 추천을 요청할 때 경로를 함께 보낸다.
- **앱은 TourAPI·OpenAI 키를 갖지 않는다.** 장소 검색·상세도 AI 서버를 거쳐, 경로의 장소와 추천·검증에 쓰는 데이터가 항상 같다.
- **비 예보 확인:** 앱의 WorkManager가 주기적으로 서버 `/weather/rain`을 불러 알림을 띄운다. 서버는 상태를 갖지 않는다.
- **공개 서버 보호:** 서버 키는 Parameter Store(SecureString)에서 꺼내고 이미지에 넣지 않는다. 앱 API는 앱 키 헤더를 확인하고, 추천은 IP당 분 5회·서버 하루 100회로 제한해 키가 새어도 비용 상한이 정해진다. 서버 접속은 SSH 없이 Session Manager로 한다.

## 기술 구성

| 영역 | 기술 |
|---|---|
| Android 앱 | Kotlin, Jetpack Compose, Navigation Compose, MVVM, Hilt, Retrofit + kotlinx.serialization, Room, WorkManager, DataStore, Google Maps (`maps-compose`), Coil |
| AI 서버 | Python, FastAPI, LangGraph, numpy, uv, pytest |
| LLM | OpenAI API (`gpt-5.4-mini` 추천·실내 분류, `gpt-5.4` 심판, `text-embedding-3-small`) |
| 데이터 | 한국관광공사 TourAPI (부산 장소 정보), 기상청 단기예보 API |
| 배포 | Docker, AWS (EC2, ECR, Parameter Store, Session Manager), Caddy, DuckDNS |
| API 서버 (예정) | Spring Boot (Kotlin) — 경로 동기화 같은 일반 백엔드를 나중에 분리 |

## 실행

**AI 서버** (`Server/ai/`, Python 3.12 + uv)

```powershell
cd Server/ai
Copy-Item .env.example .env      # TourAPI, 기상청, OpenAI 키를 넣는다
uv sync
uv run python -m ai.collect_places   # 처음 한 번: 부산 장소 데이터 수집 (data/, git 제외)
uv run python -m ai.embed_places     # 처음 한 번: 장소 임베딩
uv run uvicorn ai.main:app --reload  # http://127.0.0.1:8000/docs
uv run pytest
```

자세한 API와 평가 실행은 [`Server/ai/README.md`](Server/ai/README.md), 배포는 [`Server/deploy/README.md`](Server/deploy/README.md).

**Android 앱** (`App/`, Android Studio)

`App/local.properties`에 키를 넣고 실행한다(키는 커밋하지 않는다).

```properties
MAPS_API_KEY=...          # Google 지도
APP_API_KEY=...           # 서버의 APP_API_KEY와 같은 값
AI_SERVER_URL=...         # 선택. 없으면 debug는 PC 서버(adb reverse), release는 데모 서버
```

debug는 `com.shp.tripvision.debug` 패키지라 release와 한 기기에 나란히 설치된다.

## 문서

| 문서 | 내용 |
|---|---|
| [`docs/devlog.md`](docs/devlog.md) | 날짜별 한 일, 결정과 이유, 수치 |
| [`docs/eval-design.md`](docs/eval-design.md) | 평가 설계, 기준선과 단계별 수치, LLM 심판 대조 |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | 막혔다가 해결한 문제 TS-01 ~ TS-09 (TourAPI 조회 누락, Compose 중첩 스크롤, ECR 로그인, AWS 리전 등) |
| [`docs/data-notes.md`](docs/data-notes.md) | 부산 장소 데이터 분포, 실내 판단 결과 |
| [`docs/backlog.md`](docs/backlog.md) | 미뤄 둔 작업과 이유 |
