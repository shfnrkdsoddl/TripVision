# 트러블슈팅 기록

문제마다 증상 → 원인 → 확인 방법 → 해결 → 배운 점 순서로 남긴다.
수치는 측정 조건과 함께 적는다.

---

## TS-01. TourAPI 부산 관광지가 오류 없이 5%만 조회됨

- **날짜:** 2026-11-25
- **영역:** Server/ai, TourAPI(한국관광공사 국문 관광정보 서비스)

### 증상
`areaBasedList2`에 부산 지역코드 `areaCode=6`을 넣어 조회하자 응답은 정상(`resultCode 0000 OK`)이었지만, `totalCount`가 **109건**뿐이었다. 부산 전체 관광 정보라고 보기에는 너무 적었다.

### 원인
TourAPI가 `KorService2`로 바뀌면서 지역 기준이 **법정동 코드**(`lDongRegnCd`, `lDongSignguCd`)로 바뀌었다. 예전 `areaCode`는 일부 데이터에만 남아 있어서, 이 값으로 조회하면 일부만 걸러진다. 오류가 나지 않기 때문에 결과 수를 따로 확인하지 않으면 알아채기 어렵다.

### 확인 방법
같은 API에서 조회 조건만 바꿔 `totalCount`를 비교했다.

| 조회 조건 | totalCount |
|---|---|
| `areaCode=6` (예전 지역코드) | 109 |
| `lDongRegnCd=26` (법정동 부산) | 2,239 |
| `lDongRegnCd=26`, `contentTypeId=12` (관광지) | 348 |
| `lDongRegnCd=26`, `contentTypeId=14` (문화시설) | 129 |

- 측정 조건: 2026-11-25, `KorService2/areaBasedList2`, `numOfRows=1`, 같은 인증키, 다른 조건 없음
- 응답 항목에 `lDongRegnCd`, `lDongSignguCd`, `lclsSystm1~3` 필드가 새로 생긴 것도 확인했다.

### 해결
부산 데이터를 조회할 때는 `areaCode=6` 대신 **`lDongRegnCd=26`**을 쓴다. 조회 결과가 109건에서 2,239건으로 늘었다(약 20배).

### 배운 점
- 외부 API는 "오류 없음"이 "데이터가 맞음"을 뜻하지 않는다. 수집 단계에서 **결과 건수를 기대치와 비교하는 확인**을 둔다.
- 이 데이터는 추천 후보이자 **LLM 추천을 검증하는 기준**이다. 기준 데이터가 빠지면 실제로 있는 장소도 "존재하지 않음"으로 잘못 판정된다.
- 공공 API를 쓸 때는 블로그 예제보다 **최신 버전 문서와 실제 응답**을 먼저 확인한다.

---

## TS-02. 다른 장치에서 uv 설치는 되는데 AI 서버가 실행되지 않음

- **날짜:** 2026-11-25
- **영역:** Server/ai, 개발 환경(Windows 11, uv)

### 증상
보조 장치(Windows 11)에서 저장소를 받고 `uv sync`를 실행하자 패키지 설치까지는 성공했다. 하지만 실행 단계에서 아래처럼 실패했다.

| 실행한 것 | 결과 |
|---|---|
| `uv run python --version` (가상환경 `python.exe`) | `애플리케이션 제어 정책에서 이 파일을 차단했습니다. (os error 4551)` |
| uv Python으로 `python -m uvicorn ...` | `_multiprocessing` 모듈의 DLL 로드가 같은 이유로 차단 |
| `uv run uvicorn ...` (`uvicorn.exe`) | `Failed to spawn: uvicorn`, 같은 이유로 차단 |

`pydantic_core`, `httptools`, `_ssl` 같은 다른 모듈은 정상적으로 불러와졌다. 일부만 막혀서 처음에는 원인을 짐작하기 어려웠다.

### 원인
이 장치는 **Windows 11 스마트 앱 컨트롤**이 켜져 있다. 스마트 앱 컨트롤은 디지털 서명이 없고 평판도 낮은 실행 파일과 DLL을 실행 전에 막는다.
- uv가 기본으로 내려받는 Python 빌드(python-build-standalone)는 **서명이 없다.**
- `uvicorn.exe`처럼 uv가 패키지마다 만드는 작은 실행 파일도 **서명이 없다.**

주 장치는 스마트 앱 컨트롤이 꺼져 있어서 같은 명령이 문제없이 동작했다. 따라서 코드나 프로젝트 설정의 문제가 아니라 **장치 설정의 차이**였다.

### 확인 방법
- 오류 메시지의 `os error 4551`이 Windows 애플리케이션 제어 정책에 의한 차단을 뜻한다.
- 레지스트리 `HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy`의 `VerifiedAndReputablePolicyState` 값이 `1`이었다. 스마트 앱 컨트롤이 켜져(적용) 있다는 뜻이다.
- PowerShell `Get-AuthenticodeSignature`로 서명을 비교했다.

| 파일 | 서명 | 실행 |
|---|---|---|
| uv가 받은 Python 3.12.16 `python.exe` | 없음 | 일부 DLL 차단 |
| python.org Python 3.12.10 `python.exe` | Python Software Foundation | 정상 |
| `.venv\Scripts\uvicorn.exe` | 없음 | 차단 |

### 해결
1. python.org 공식 Python 3.12(서명됨)를 설치했다: `winget install --id Python.Python.3.12 -e --scope user`
2. uv가 직접 Python을 받지 않고 설치된 Python만 쓰도록 사용자 환경 변수 `UV_PYTHON_PREFERENCE=only-system`을 설정했다. 그다음 `.venv`를 지우고 `uv sync`로 다시 만들었다.
3. 서명 없는 `uvicorn.exe`를 거치지 않게 모듈로 실행했다: `uv run python -m uvicorn ai.main:app --reload`

결과적으로 `/health`가 `{"status":"ok"}`로 응답했다. 코드 변경 시 자동 재시작(`--reload`)도 동작했다. 이 방법은 CLAUDE.md에 "스마트 앱 컨트롤이 켜진 장치용"으로 기록했다. README의 기본 명령은 그대로 두었다.

스마트 앱 컨트롤을 끄는 방법도 있지만 쓰지 않았다. 보안 기능을 낮추는 일이고, 한 번 끄면 Windows를 다시 설치해야 다시 켤 수 있을 수 있기 때문이다.

### 배운 점
- `uv.lock`은 **패키지 버전**을 고정해 주지만, 실행 환경(OS 보안 정책, Python 배포본)까지 같게 만들지는 않는다. "다른 장치에서도 같은 환경"에는 장치 쪽 조건도 포함된다.
- 같은 오류가 일부 파일에서만 나면, 파일마다 무엇이 다른지(서명, 출처)를 비교하면 원인을 좁히기 쉽다.
- 장치마다 다른 우회 방법은 프로젝트 기본값(README)을 바꾸지 말고, 조건을 붙여 따로 기록한다.
