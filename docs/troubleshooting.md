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

---

## TS-03. 끌어서 순서 바꾸기가 전혀 반응하지 않음 (`LazyColumn` 상태 연결 누락)

- **날짜:** 2026-12-03
- **영역:** App, 경로 편집 화면, `sh.calvin.reorderable` 3.1.0

### 증상
경로 편집 화면에서 장소 줄의 손잡이(≡)를 끌어도 칸이 전혀 움직이지 않았다. 앱이 멈추거나 오류가 나지는 않았고, 빌드 경고도 없었다. 삭제(×)와 날짜·시각 변경은 정상이었다.

### 원인
`rememberLazyListState()`로 만든 `listState`를 라이브러리(`rememberReorderableLazyListState(listState)`)에는 넘겼지만, 화면의 `LazyColumn`에는 넘기지 않았다. `LazyColumn`은 `state`를 받지 않으면 자기 상태를 따로 만든다. 그래서 라이브러리가 보는 `listState`는 화면에 붙지 않은 빈 상태였다. 끌기를 시작하면 라이브러리는 `listState.layoutInfo`에서 끌고 있는 줄을 찾는데, 화면 배치 정보가 없어 찾지 못하고 `onMove`도 부르지 않았다.

### 확인 방법
- 안내 코드(앱 사본에서 빌드)와 실제 파일을 비교했다. `LazyColumn(...)` 인자에 `state = listState`가 없었다.
- 라이브러리 소스(`ReorderableLazyCollection.kt`)에서 끌 대상을 `state.layoutInfo.visibleItemsInfo`로 찾는 것을 확인했다.

### 해결
`LazyColumn(state = listState, ...)`로 같은 상태를 넘겼다. 휴대폰에서 같은 날 안 순서 바꾸기가 동작했다.

### 배운 점
- 상태를 바깥에서 만들어 라이브러리에 넘길 때는, 그 상태가 **실제 화면 컴포넌트에도 연결됐는지** 확인한다. 둘 다 문법상 맞아서 컴파일로는 잡히지 않는다.
- 같은 종류의 실수가 이전에도 있었다(`modifier` 대신 새 `Modifier`를 써서 탑바에 가려짐, `joinToString { }`). "받은 값을 실제로 썼는가"를 검수 항목으로 둔다.

---

## TS-04. `maps-compose` 최신 버전을 넣자 앱 전체가 컴파일되지 않음 (Kotlin 메타데이터 버전)

- **날짜:** 2026-12-04
- **영역:** App, Gradle 의존성, Google 지도

### 증상
`com.google.maps.android:maps-compose:9.0.1`을 추가하자, 지도와 관계없는 파일(`MainActivity.kt`, `PlaceType.kt` 등)까지 수십 개의 컴파일 오류가 났다. `listOf`, `find` 같은 표준 함수까지 "Unresolved reference"였다.

```
Module was compiled with an incompatible version of Kotlin.
The binary version of its metadata is 2.4.0, expected version is 2.2.0.
Class 'kotlin.Unit' was compiled with an incompatible version of Kotlin.
The actual metadata version is 2.4.0, but the compiler version 2.2.0 can read versions up to 2.3.0.
```

### 원인
`maps-compose` 9.x는 Kotlin 2.4로 빌드되었고, 의존성으로 `kotlin-stdlib` 2.4.20을 끌어온다. 이 프로젝트의 Kotlin 컴파일러는 2.2.10이고, Kotlin 컴파일러는 **자기보다 한 단계 높은 메타데이터(2.2 → 2.3)까지만** 읽는다. 표준 라이브러리까지 2.4로 올라가서, 지도 코드뿐 아니라 모든 Kotlin 파일이 표준 클래스를 읽지 못했다.

### 확인 방법
- 오류의 "can read versions up to 2.3.0"으로 읽을 수 있는 한계를 확인했다.
- Maven Central에서 버전별 POM의 `kotlin-stdlib` 의존성을 비교했다.

| maps-compose | kotlin-stdlib | Compose BOM |
|---|---|---|
| 8.3.1 | 2.3.21 | 2026.03.00 |
| 8.4.0 ~ 9.0.0 | 2.4.10 | 2026.06.01 ~ 2026.09.00 |
| 9.0.1 | 2.4.20 | 2026.09.00 |

- 실제 프로젝트를 건드리기 전에 **앱 사본**에서 9.0.1(실패)과 8.3.1(성공)을 빌드해 비교했다.

### 해결
Kotlin 2.3으로 빌드된 마지막 버전 **8.3.1**을 썼다. 버전 카탈로그에 9.x를 쓰지 않는 이유를 주석으로 남겼다. 8.3.1은 `kotlin-stdlib`를 2.3.21, Compose를 1.10.5로 함께 올리므로, 지도 외의 기존 화면(경로 목록·편집·검색)도 휴대폰에서 다시 확인했다. Kotlin 2.4 업그레이드는 `docs/backlog.md`로 미뤘다(KSP·Hilt·Compose 플러그인을 함께 맞춰야 한다).

### 배운 점
- 라이브러리의 "최신 버전"은 **내 프로젝트의 Kotlin 버전과 맞는지**를 먼저 본다. POM의 `kotlin-stdlib` 버전이 빠른 기준이다.
- 의존성 하나가 표준 라이브러리 버전을 올리면 오류는 **관계없는 파일**에서 먼저 보인다. 오류가 난 파일이 아니라 새로 추가한 의존성을 의심한다.
- 의존성을 바꿀 때는 사본에서 먼저 빌드하면, 실패한 시도가 실제 프로젝트에 남지 않는다.

---

## TS-05. 다른 날짜로 장소를 끌면 날짜 경계에서 칸이 튐 (화면과 ViewModel의 이동 규칙 불일치)

- **날짜:** 2026-12-06
- **영역:** App, 경로 편집 화면, `sh.calvin.reorderable` 3.1.0

### 증상
경로 편집에서 1일차 마지막 장소를 2일차 쪽으로 끌면, 날짜 경계를 넘는 순간 칸이 튀었다. 놓으면 원래 자리로 돌아가 데이터는 맞았지만, 끄는 동안 화면이 어긋났다. 12-03 검수 때 소스를 읽고 추정만 해 두었던 문제를 휴대폰에서 재현했다.

### 원인
이동 규칙("다른 날짜로는 옮기지 않는다")이 ViewModel(`moveStop`)에만 있고 화면에는 없었다. 라이브러리는 다른 날짜 칸 위로 끌면 자리를 바꿀 대상으로 보고 `onMove`를 부르고, 바뀌었다고 가정해 화면을 움직인다. ViewModel은 이를 무시하므로 목록이 그대로라 칸이 되돌아가며 튄다. 라이브러리는 이동 후 목록 변경을 최대 1초 기다리기도 한다(`MoveItemsLayoutInfoUpdateMaxWaitDuration`).

### 확인 방법
- 라이브러리 소스에서 `ReorderableItem(enabled = false)`인 칸은 `reorderableKeys`에서 빠지고, 자리 바꿀 후보를 고를 때 `item.key in reorderableKeys`인 칸만 본다는 것을 확인했다(`ReorderableLazyCollection.kt`).
- 앱 사본에서 고쳐 빌드한 뒤 휴대폰에서 위·아래 방향 모두 확인했다.

### 해결
끌기를 시작할 때 그 장소의 날짜를 기억하고(`draggableHandle(onDragStarted, onDragStopped)`), 끄는 동안 다른 날짜의 칸은 `ReorderableItem(enabled = false)`로 끌기 대상에서 뺐다. `onMove` 자체가 불리지 않아 튀지 않는다. ViewModel의 날짜 검사는 마지막 안전장치로 남겼다.

### 배운 점
- 라이브러리가 "옮겨졌다"고 가정하는 UI에서는, **안 되는 이동을 콜백에서 무시하지 말고 처음부터 대상이 되지 않게** 해야 화면과 데이터가 어긋나지 않는다.
- 소스를 읽고 추정한 문제는 백로그에 "재현하지 않음"으로 남겨 두고 실제로 재현해 본 뒤 고쳤다. 재현 전에 고쳤다면 효과를 확인할 수 없었다.


---

## TS-06. 경로 상세에서 지도를 세로로 끌면 지도가 아니라 페이지가 움직임 (Android View와 Compose 중첩 스크롤)

- **날짜:** 2026-12-11
- **영역:** App, 경로 상세 화면, Google 지도(`maps-compose` 8.3.1)

### 증상
경로 상세 화면의 지도를 위아래로 끌면 지도가 움직이지 않고 페이지가 스크롤됐다. 가로로 끌면 지도가 정상적으로 움직였다. 오류나 경고는 없었다. 12-09에 지도를 목록(`LazyColumn`)의 첫 항목으로 옮긴 뒤 생긴 문제다.

### 원인
`GoogleMap`은 Compose 안에 들어간 **Android View**(`AndroidView`)다. Compose의 스크롤 부품끼리는 중첩 스크롤로 몸짓을 나눠 쓰지만, Android View인 지도는 여기에 참여하지 못한다. 그래서 세로 몸짓은 바깥의 `LazyColumn`이 먼저 가져간다. `LazyColumn`은 세로 스크롤만 하므로 가로 몸짓은 가져가지 않고, 가로는 지도로 간다.

### 확인 방법
- adb로 지도 위에서 같은 거리를 끌고, 끌기 전후 스크린샷과 화면 구성(지도의 화면 위치)을 비교했다.

| 시험 ("부산 1박 2일" 1일차) | 지도 | 페이지 |
|---|---|---|
| 가로 500px | 움직임 | 그대로 |
| 세로 300px, 2초 | **그대로** | 44px 스크롤 |

- 이 날은 내용이 짧아 페이지가 최대 44px만 스크롤된다. 그런데도 남은 끌기가 지도로 가지 않았다. 목록이 몸짓을 통째로 가져갔다는 뜻이다.
- 지도 코드(`RouteMap.kt`)와 상세 화면에는 터치를 따로 처리하는 코드가 없었다.

### 해결
지도를 만지는 동안 목록 스크롤을 끈다.

```kotlin
var touchingMap by remember { mutableStateOf(false) }
LazyColumn(userScrollEnabled = !touchingMap) {
    item(key = "map") {
        RouteMap(
            stops = stops,
            modifier = Modifier
                // ...
                .pointerInput(Unit) {
                    awaitEachGesture {
                        awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                        touchingMap = true
                        try {
                            do {
                                val event = awaitPointerEvent(PointerEventPass.Initial)
                            } while (event.changes.any { it.pressed })
                        } finally {
                            touchingMap = false
                        }
                    }
                }
        )
    }
}
```

- `PointerEventPass.Initial`은 부모가 자식보다 먼저 이벤트를 보는 단계다. 여기서 **보기만 하고 소비하지 않으므로** 지도도 같은 터치를 그대로 받는다.
- `try/finally`로 감싸서 몸짓이 취소돼도 목록 스크롤이 꺼진 채 남지 않는다.
- 실험 단계 API인 `pointerInteropFilter` 대신 Compose 기본 몸짓 API를 썼다.

수정 후 지도 위에서 세로로 끌면(느리게·빠르게 모두) 지도가 움직이고 페이지는 그대로였다. 지도 밖에서 끌면 페이지가 스크롤됐다. 대신 지도 위에서 시작한 세로 끌기로는 페이지를 내릴 수 없다(지도 밖을 끌어야 한다).

### 배운 점
- Compose 안의 Android View(지도, 웹뷰 등)는 **Compose 중첩 스크롤에 참여하지 못한다.** 스크롤 목록 안에 넣을 때는 몸짓을 누가 가져갈지 직접 정해야 한다.
- 레이아웃을 바꿀 때(12-09: 지도를 목록 안으로) 몸짓 동작도 확인 항목에 넣는다. 화면만 보고는 드러나지 않는다.
- "지도가 안 움직인다"를 감으로 보지 않고, 같은 거리를 끈 뒤 위치를 숫자(44px)로 비교하니 어느 쪽이 몸짓을 가져갔는지 바로 보였다.

---

## TS-07. Windows에서 ECR에 이미지를 올리지 못함 (PowerShell 파이프, 자격 증명 관리자 길이 제한)

- **날짜:** 2026-12-11
- **영역:** 배포, Docker Desktop(Windows), AWS CLI 2.43.7(`aws login`), Amazon ECR

### 증상
`aws ecr get-login-password | docker login --username AWS --password-stdin <ECR 주소>`가 두 단계에서 실패했다. `docker push`는 "no basic auth credentials"로 거부됐다.

| 실행한 곳 | 결과 |
|---|---|
| Windows PowerShell 5.1 | `login attempt ... failed with status: 400 Bad Request` |
| Git Bash | `error storing credentials ... The stub received bad data.` |

### 원인
1. **PowerShell 5.1 파이프:** 문자열을 외부 프로그램으로 넘길 때 줄바꿈이나 인코딩을 바꿔서, Docker가 받은 비밀번호가 원래 토큰과 달라졌다(Git Bash에서는 이 단계를 통과).
2. **Windows 자격 증명 관리자 길이 제한:** Docker Desktop은 로그인 정보를 Windows 자격 증명 관리자(`credsStore`)에 저장한다. 새 `aws login` 방식(콘솔 로그인으로 받는 임시 자격 증명)의 ECR 토큰은 **4,288자**였다. 자격 증명 관리자는 비밀 값 길이에 제한이 있어 저장에 실패한 것으로 보인다. 로그인 자체는 성공했지만 저장하지 못해 push 때 인증 정보가 없었다.

### 확인 방법
- 두 셸의 오류를 비교했다. PowerShell은 서버가 400을 돌려줬고(값이 틀림), Git Bash는 서버 인증은 지나고 **저장 단계**에서 실패했다.
- 토큰 길이를 출력해(값은 출력하지 않음) 4,288자인 것을 확인했다.
- 임시 Docker 설정 폴더(`DOCKER_CONFIG`)에 `credsStore`를 비우고 인증을 `auths`에 직접 넣자 push가 성공했다.

### 해결
push할 때만 임시 설정 폴더를 만들어 인증을 넣고, push가 끝나면 지운다(`Server/deploy/README.md` "새 버전 배포" 2단계). 이미지 약 152MB(압축), 264초.

EC2 쪽은 이 문제가 없다. `amazon-ecr-credential-helper`(`credsStore: ecr-login`)가 EC2 역할로 매번 인증을 받아서 토큰을 저장하지 않는다.

### 배운 점
- "로그인 성공 메시지"와 "로그인 정보를 저장했다"는 다른 단계다. 오류 문구가 어느 단계인지(서버 응답 400 vs 로컬 저장 실패) 먼저 나눈다.
- Windows PowerShell 5.1에서 비밀 값을 외부 프로그램으로 파이프하지 않는다. 바이트를 그대로 넘기는 셸(Git Bash)을 쓴다.
- 임시 파일에 인증을 둘 때는 쓰고 바로 지운다. 서버에서는 키를 파일로 두지 않는 방식(역할, 자격 증명 도우미)을 쓴다.

---

## TS-08. 새 AWS 가입 방식 계정에서 서울 리전을 고를 수 없음

- **날짜:** 2026-12-11
- **영역:** 배포, AWS 계정("Sign up for AWS (new)", 카드 없이 가입)

### 증상
새로 만든 AWS 계정의 콘솔 오른쪽 위에 리전 선택 메뉴가 없었다. EC2 "글로벌 뷰"는 접근이 거부됐다. 처음에는 로그인하자마자 "아직 프로젝트가 없습니다" 화면이 나와, 일반 AWS 계정 안내(루트 MFA, IAM 사용자)와 화면이 맞지 않았다.

### 원인
2026년의 새 가입 방식은 **프로젝트** 단위로 리소스와 비용 제한을 묶는다. AWS 공식 문서(Account Management, "project regions")에 따르면, 프로젝트를 만들 때 **연락처 주소의 국가로 리전이 정해지고**(미주 → 오하이오, 유럽 등 → 스톡홀름, 아시아 태평양 → **시드니 `ap-southeast-2`**), 연락처를 바꿔도 리전은 바뀌지 않는다. 서울은 선택지에 없다.

### 확인 방법
- 공식 문서 세 쪽을 읽었다: 지원 서비스(EC2·ECR·IAM·Systems Manager 지원), 프로젝트 리전, 고급 기능 켜기.
- 서울을 쓰는 길은 **유료 전환 + 고급 기능 켜기**뿐이다. 문서상 둘 다 되돌릴 수 없고, 켜면 **프로젝트 지출 한도가 사라진다**.
- 시드니에서 가장 걱정한 위험은 기상청 API가 해외 IP를 막는 것이었다. EC2에서 가짜 키로 불러 한국 PC와 같은 응답("등록되지 않은 서비스키")을 받았다. 막히지 않는다(응답 0.72초, 한국 PC 0.20초). 배포 뒤 실제 키로도 200.

### 해결
**시드니 리전 그대로 배포했다.** 추천 응답은 LLM 호출이 대부분이라 한국↔시드니 왕복(약 0.15초)은 체감이 작고, 지출 한도 보호를 유지할 수 있다. 서울이 꼭 필요해지면 고급 기능을 켜거나 예전 방식("고급 가입")으로 계정을 새로 만든다(`docs/backlog.md`).

### 배운 점
- 클라우드 가입 절차와 콘솔은 자주 바뀐다. 블로그 안내보다 **지금 화면과 공식 문서**를 먼저 맞춰 본다(TS-01 "최신 문서와 실제 응답 먼저"와 같은 원칙).
- 리전을 정할 때는 지연 시간만 보지 않고, 서버가 부르는 **외부 API의 지역 제한**을 먼저 확인한다. 이 프로젝트에서는 기상청 API가 그 항목이었다.


## TS-09. 하루 지난 `aws login` 세션으로 보낸 Session Manager 명령이 AccessDenied

- **날짜:** 2026-12-12
- **영역:** 배포, AWS Systems Manager Run Command

### 증상
`python Server/deploy/deploy.py <태그>`가 `status Failed`로 끝나고 출력이 비어 있었다. `get-command-invocation`을 보면 `Status: Failed`, `StatusDetails: AccessDenied`, `ResponseCode: -1`이었다. 배포 명령이 아닌 `echo hi` 한 줄도 같았다. 전날(12-11)에는 같은 방식으로 배포와 로그 확인이 모두 됐다.

### 원인 (추정, 다시 로그인해서 해결됨)
Run Command는 두 번 확인한다. `send-command` 호출을 받을 때 한 번(이건 성공해 `Pending`이 됐다), 명령을 서버에 실제로 보낼 때 보낸 사람의 권한으로 한 번 더. CloudTrail에서 성공한 날과 실패한 날의 `SendCommand`를 비교하니 둘 다 같은 세션(`creationDate` 2026-12-11 12:49 UTC)이었고, 실패 때는 세션이 만들어진 지 약 23시간이 지나 있었다. 오래된 로그인 세션이 두 번째 확인을 통과하지 못한 것으로 본다. AWS 공식 문서에서 이 경우를 설명한 쪽은 찾지 못했다.

### 확인 방법
- 서버 쪽은 정상: 인스턴스 `running`, Session Manager `Online`, `/health` 200, 인스턴스 역할(`AmazonSSMManagedInstanceCore` + ECR 읽기)도 그대로였다.
- 보내는 쪽 권한도 그대로: `AccountFullAccessRole`은 `AdministratorAccess`, 권한 경계 없음.
- CloudTrail에는 오류 코드가 남지 않았다(`SendCommand` 자체는 성공으로 기록).

### 해결
`aws login`으로 세션을 새로 만든 뒤 같은 배포를 다시 실행하자 `Success`.

### 배운 점
- 호출이 성공(`Pending`)했다고 명령이 서버에 간 것은 아니다. 비동기로 도는 AWS 기능은 나중에 권한을 다시 확인할 수 있다.
- 배포 전에는 `aws login`을 새로 한다. 출력 없이 `AccessDenied`가 나오면 서버보다 보내는 쪽 세션부터 본다.


## TS-10. 마이그레이션 계측 테스트를 돌렸더니 휴대폰의 debug 앱과 데이터가 지워짐

- **날짜:** 2026-12-14
- **영역:** Android 계측 테스트(`connectedDebugAndroidTest`), Room 마이그레이션

### 증상
Room `Migration(2, 3)` 테스트(`MigrationTest`)를 휴대폰에서 `./gradlew connectedDebugAndroidTest -Pandroid.testInstrumentationRunnerArguments.class=…`로 실행했다. 테스트는 통과했는데, 끝난 뒤 휴대폰에서 `com.shp.tripvision.debug`가 사라졌다. 그 안의 경로 데이터(12-12에 복원한 5개)도 함께 지워졌다. release 앱(`com.shp.tripvision`)은 남아 있었다.

### 원인
Gradle의 `connected…AndroidTest` 작업은 테스트할 앱 APK와 테스트 APK를 설치해 실행한 뒤 **둘 다 제거한다.** 이미 설치돼 있던 같은 패키지의 앱도 덮어 설치한 다음 지우므로, 앱 데이터까지 사라진다. 테스트 코드 자체(`MigrationTestHelper`는 별도 DB 파일 `migration-test.db`를 쓴다)는 앱 데이터를 건드리지 않았다.

### 확인 방법
- 테스트 결과 XML(`app/build/outputs/androidTest-results/connected/…`)에는 통과로 나왔다.
- `adb shell pm list packages | grep tripvision`에서 `.debug` 패키지가 없었다.

### 해결
- 12-12에 D 드라이브에 백업한 DB(버전 2)로 복구했다. 새 코드(버전 3)로 debug 앱을 설치하고, **처음 실행하기 전에** DB를 넣었다. 설치 직후 백그라운드 작업이 먼저 DB를 열어 빈 `-shm`·`-wal` 파일이 생겨 있었으므로, 앱을 멈추고 그 둘을 지운 뒤 실행했다. 앱이 열리면서 마이그레이션이 돌아 실제 데이터(경로 5개, 장소 22개)로도 확인됐다. 12-12 이후 debug 앱에서 바꾼 내용은 되돌리지 못했다.
- `App/gradle.properties`에 `android.injected.androidTest.leaveApksInstalledAfterRun=true`를 넣어, 테스트가 끝나도 앱을 지우지 않게 했다(다음 테스트 실행 때 동작 확인 예정).

### 배운 점
- 휴대폰에서 도는 테스트를 실행하기 전에, 빌드 도구가 그 기기에 무엇을 설치·삭제하는지 먼저 확인한다. "테스트 코드가 앱 데이터를 안 건드린다"와 "테스트 실행이 앱을 안 건드린다"는 다르다.
- 기기의 중요한 데이터는 작업 전에 백업한다. 이번에는 12-12 백업이 있어 대부분 복구할 수 있었다.

## TS-11. 가상기기에서 상세 화면을 열면 앱이 강제 종료됨 (옛 Google Play 서비스의 지도 엔진과 `org.apache.http`)

- **날짜:** 2026-12-20
- **영역:** Android 지도(`maps-compose` 8.3.1), 매니페스트
- **환경:** 가상기기 Pixel 3a API 34(Android 14), Google Play 서비스 23.18.18(2023년판), 앱 `targetSdk` 37

### 증상
실제 휴대폰에서는 문제가 없던 앱이, 가상기기에서는 지도가 있는 경로 상세 화면을 열고 몇 초 안에 강제 종료됐다. 열 때마다 똑같이 났다.

처음에는 다른 문제로 보였다. 앱이 죽자 뒤에 있던 예전 개발판(`com.shp.tripvision`, 12-11 설치, 이름·아이콘이 같음)이 앞으로 나와 "새 화면이 반영되지 않은 것"처럼 보였다.

### 원인
지도 SDK는 실제 지도 엔진을 기기의 Google Play 서비스에서 불러와 쓴다. 가상기기의 옛 Play 서비스에 든 지도 엔진은 `org.apache.http` 클래스를 쓰는데, `targetSdk` 28 이상인 앱에서는 이 라이브러리가 기본으로 빠진다. 엔진의 배경 스레드에서 `NoClassDefFoundError`가 나고, 앱 코드가 잡을 수 없어 앱 전체가 종료된다.

```
FATAL EXCEPTION: Thread-11   Process: com.shp.tripvision.debug
java.lang.NoClassDefFoundError: Failed resolution of: Lorg/apache/http/ProtocolVersion;
    at ...com.google.android.gms.dynamite_mapsdynamite@231818047@23.18.18
```

### 확인 방법
- 앞에 있는 앱: `adb shell dumpsys activity activities | grep topResumedActivity` → 예전 패키지였다.
- 강제 종료 기록: `adb logcat -b crash -d` → 위 스택. 앱 코드는 한 줄도 없고 전부 Play 서비스 쪽이다.
- Play 서비스 버전: `adb shell dumpsys package com.google.android.gms | grep versionName`

### 해결
`AndroidManifest.xml`의 `<application>` 안에 선택 라이브러리로 선언한다.

```xml
<uses-library android:name="org.apache.http.legacy" android:required="false" />
```

`required="false"`라서 이 라이브러리가 없는 기기에도 설치된다. 이 선언만 넣고 같은 화면을 다시 열자 강제 종료가 없어지고 지도·핀·경로 선이 정상으로 나왔다(바꾼 것은 이 선언 하나).

### 배운 점
- 지도처럼 Play 서비스에 기대는 기능은 같은 APK라도 기기의 Play 서비스 버전에 따라 다르게 동작한다. 최신 휴대폰 한 대로는 이런 문제가 보이지 않는다.
- 화면이 예상과 다르면 코드부터 의심하기 전에 앞에 떠 있는 앱의 패키지와 강제 종료 기록을 먼저 본다.
