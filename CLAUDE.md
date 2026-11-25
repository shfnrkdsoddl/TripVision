# 프로젝트 컨텍스트: 여행 대체지 추천 앱 (TripVision 재구축)

> 이 파일은 Claude Code가 프로젝트 배경을 이해하도록 저장소 최상위에 두는 문서다.
> 프로젝트 이름은 아직 미정이며, 정해지면 이 줄을 바꾼다.

## 1. 한 줄 요약

여행 중 날씨나 일정 문제로 계획에 차질이 생기면 알려 주고, **비슷한 대체 여행지를 이유와 함께 추천**하는 Android 앱.
2021년 팀 졸업작품(TripVision)의 기획을 바탕으로 **개인 프로젝트로 처음부터 다시 만든다.**

## 2. 원본 프로젝트: TripVision (2021, 보관용)

- 저장소: https://github.com/shfnrkdsoddl/RouteTest (Archive 처리됨, 코드는 재사용하지 않음)
- 형태: 종합설계(졸업작품) 팀 프로젝트, 5인 (앱 3, 서버 2), 2021.10 ~ 2021.11, 스크럼
- 대상 지역: 부산 관광지
- 기술: Android(Java), AWS EC2·RDS, JSP(Tomcat), Python, Firebase(FCM, Realtime DB), Room
- 외부 데이터: 한국관광공사 TourAPI(관광지 정보·테마), 기상청 단기예보 API, Google Distance Matrix API

### 원본의 핵심 기능
1. **경고 알림:** WorkManager로 주기적으로 날씨와 이동 시간을 확인해 아래 조건이면 알림
   - 비·눈이 오는 중 / 강수확률 70% 이상 / 기온 32°C 이상 또는 -5°C 이하 / 다음 장소 출발 30분 전
2. **대체지 추천:** 다른 사용자들의 여행 경로 데이터로 RNN을 학습해 취향이 비슷한 사용자에게 같은 여행지를 추천하는 기획
3. 부가 기능: 경로 작성·편집, 동행 모집 게시판, 회원가입·로그인, 사용자·여행지 평가

### 원본이 실패한 지점 (재구축의 출발점)
- **콜드 스타트:** RNN 추천에는 대량의 사용자 경로 데이터가 필요했지만, 신규 앱이라 확보할 수 없었다.
- 실제로는 서버가 추천 목록이 20개 미만이면 **같은 테마의 여행지로 채워서** 반환하는 수준에 그쳤다.
- 서버 종료로 현재는 동작하지 않는다.

### 나(저장소 주인)의 원본 기여
- 앱 파트 3인 중 1인, 앱 저장소 커밋 84건 중 61건
- 담당: 경로 작성·편집, 대체지 추천 화면, 홈, 게시판, 검색, 로그인·회원가입
- 경고 알림 기능과 서버는 다른 팀원 담당

## 3. 재구축 목표

### 핵심 아이디어: 문제를 다시 정의한다
| | 2021 원본 | 재구축 |
|---|---|---|
| 추천 근거 | 다른 사용자들의 경로 (RNN) | 장소 속성 + 사용자의 현재 경로 맥락 (LLM) |
| 필요한 데이터 | 대량의 사용자 경로 → 확보 실패 | TourAPI 장소 정보만으로 가능 → 첫 사용자부터 작동 |
| 결과 | 같은 테마로 목록 채우기 | 왜 비슷한지 이유와 함께 추천 |
| 신뢰성 | 검증 없음 | 추천 장소가 실제 데이터에 있는지 검증하는 단계 |

### 포트폴리오 목적
- 취업용 포트폴리오의 **대표 프로젝트(P1)**. 지원 직무는 Android 개발자(AI 연동).
- 보여 주고 싶은 것: "앱 화면부터 AI 응답 검증까지 직접 만드는 개발자"
- 포트폴리오에 쓸 것: 문제 정의, 대안 비교와 선택 이유, 전후 비교 수치, 트러블슈팅, 회고

## 4. 기술 구성 (결정된 것)

- **Android:** Kotlin (IDE: Android Studio)
- **AI 서버:** Python + LangGraph, 우선 FastAPI 하나로 MVP (IDE: VS Code)
- **API 서버 (나중에):** Spring Boot를 **Kotlin**으로. 교육 과정에서 Java로 Spring Boot를 배운 뒤 추가할 예정
- **데이터:** TourAPI(부산 관광지), 기상청 단기예보 API
- **저장소:** 모노레포

```
TripVision/         # 저장소 최상위 (로컬 경로: D:\dev\TripVision)
├── CLAUDE.md
├── README.md
├── App/            # Android Studio 프로젝트 (Kotlin)
└── Server/
    ├── ai/         # MVP: Python AI 서버 (FastAPI, 이후 LangGraph)
    └── api/        # (나중에) Spring Boot (Kotlin)
```
- Python 환경 관리는 **uv**를 쓴다 (`pyproject.toml` + `uv.lock`을 커밋). AI 서버를 처음부터 `Server/ai/`에 두는 이유는 나중에 `Server/api/`를 추가할 때 코드를 옮기지 않기 위해서다.
- **스마트 앱 컨트롤이 켜진 Windows 장치**에서는 uv가 받는 Python 빌드와 `uvicorn.exe` 같은 실행 파일이 서명이 없어 차단된다(os error 4551). 이런 장치에서는 아래처럼 실행한다. 다른 장치에서는 README의 기본 명령(`uv run uvicorn ...`)을 그대로 쓴다.
  1. python.org 공식 Python 3.12(서명됨)를 설치한다: `winget install --id Python.Python.3.12 -e --scope user`
  2. uv가 직접 Python을 받지 않게 사용자 환경 변수 `UV_PYTHON_PREFERENCE=only-system`을 설정한다.
  3. 실행 파일 대신 모듈로 서버를 실행한다: `uv run python -m uvicorn ai.main:app --reload`
- Git은 최상위(`TripVision/`)에서만 관리한다. `App/`, `Server/` 등 하위 폴더에서 `git init` 하지 않는다.

### 서버 구성 결정: Python AI 서버 먼저, Spring은 나중에
서버는 역할에 따라 둘로 나눈다.

| 서버 | 역할 | 시기 |
|---|---|---|
| `Server/ai/` Python (FastAPI → LangGraph) | 대체지 후보 추리기, LLM 선택, 존재 검증 | MVP에서 먼저 |
| `Server/api/` Spring Boot (Kotlin) | 경로 저장 등 일반 백엔드 | 교육 과정에서 Spring을 배운 뒤 |

- 검토한 대안: (B) 처음부터 Spring과 Python을 함께 두고 Spring이 AI 서버를 호출, (C) Spring 하나로 구성하고 JVM 라이브러리(Spring AI 등)로 LLM 호출.
- 고른 이유: MVP의 핵심인 AI 추천과 검증 결과물이 가장 빨리 나온다. LLM 도구(LangGraph 등)는 Python 생태계가 가장 앞서 있다. Spring은 배운 뒤 붙여서 "역할에 따라 서버를 나눴다"는 구조로 확장한다.

## 5. MVP 범위

1. Kotlin 앱: 부산 관광지 몇 곳으로 경로를 만들고 보여 주기
2. 이상 감지 **한 가지만:** 비 예보 (기상청 API)
3. AI 서버: 같은 경로 맥락에서 실내 대체지를 LLM이 고르고 이유를 설명
4. 검증: 추천 장소가 TourAPI 데이터에 실제로 있는지 확인
5. 앱에서 "대체지로 바꾸기", 시연 영상 촬영

### AI 서버 개발 순서 (전후 비교를 위해)
1. FastAPI 뼈대 + `/health` (완료)
2. TourAPI로 부산 관광지 데이터를 받아 로컬 파일로 저장 (검증의 기준 데이터)
3. **기준선:** LangGraph 없이 LLM 한 번 호출로 대체지 추천
4. LangGraph로 나누기: 후보 추리기 → LLM 선택 → 존재 검증 → 실패하면 재시도
5. 3과 4를 같은 조건에서 측정해 비교 (존재하지 않는 장소 추천 비율, 응답 시간)

- 3을 일부러 거치는 이유: 포트폴리오의 "전" 수치를 만들고, LangGraph를 도입해야 하는 근거(검증·재시도 흐름)를 직접 확인하기 위해서다.

### MVP에서 하지 않는 것
게시판·동행 모집, 회원 평가, 로그인, 날씨 외의 이상 상황, 원본 Java 코드 이식

## 6. 작업 규칙

- **API 키는 코드에 넣지 않는다.** Android는 `local.properties`, 서버는 `.env`. 둘 다 `.gitignore`에 포함하고, 예시는 `.env.example`로 남긴다. (원본 프로젝트는 키를 코드에 넣어 공개 저장소에 노출된 적이 있다.)
- 커밋은 "한 문장으로 설명되는 작업" 단위로, 메시지에 영역 접두어를 붙인다.
  - 예: `[feat/android] 대체지 추천 결과 화면`, `[feat/server] 장소 유사도 판단 노드`, `[fix]`, `[refactor]`, `[docs]`, `[chore]`
- 수치를 남길 수 있는 작업(응답 시간, 추천 정확도 등)은 측정 조건과 함께 기록해 둔다. 포트폴리오의 전후 비교에 쓴다.
