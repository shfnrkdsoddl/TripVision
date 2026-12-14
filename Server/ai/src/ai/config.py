from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경 변수와 .env 파일에서 설정을 읽는다. API 키는 코드에 쓰지 않는다."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # 공공데이터포털에서 발급받은 키 (TourAPI, 기상청 단기예보)
    tour_api_key: str = ""
    kma_api_key: str = ""

    # 비 예보 기준: 강수확률(%)이 이 값 이상이면 비 예보로 본다. (강수형태가 비·눈이면 확률과 관계없이 비 예보)
    rain_pop_threshold: int = 70
    # 폭염·한파 기준(°C): 방문 시각 기온이 이 값 이상 / 이하면 경고한다 (2021 원본과 같은 기준)
    heat_tmp_threshold: float = 32
    cold_tmp_threshold: float = -5

    # LLM (OpenAI). 키는 .env에만 둔다.
    # 개발·평가용: 데이터 공유를 켠 프로젝트의 키 (공개 관광 정보와 직접 만든 평가 경로만 보낸다, 무료 한도)
    openai_api_key: str = ""
    # 앱 요청용: 데이터 공유를 켜지 않은 별도 프로젝트의 키. 사용자 경로가 들어가므로 위 키와 섞지 않는다.
    # 비어 있으면 추천 API(POST /recommend)가 503으로 거절한다.
    openai_api_key_app: str = ""

    # 카카오맵 REST API 키 (대중교통 경로, 12-13 결정 2). 계정에서 처음 카카오맵 API를 켠 앱만 무료 쿼터
    # (대중교통·도보 각각 하루 1,000건)라, 이 앱의 카카오맵 활성화는 끄지 않는다.
    kakao_rest_api_key: str = ""
    # 카카오 대중교통 호출의 서버 전체 하루 상한(한국 날짜). 무료 1,000건 아래로 둔다. 넘으면 캐시(만료 포함)나 도보로 답한다
    kakao_transit_per_day: int = 800
    # 카카오 대중교통 결과 캐시 (git 제외, 배포 서버는 ai-var 볼륨). 30일 지나면 다시 받는다 (12-14 세부 2)
    transit_cache_path: Path = Path(__file__).resolve().parents[2] / "var" / "transit_cache.sqlite3"
    transit_cache_days: int = 30

    # 도보 경로 엔진(OSRM, 부산 영역, 4km/h). 로컬: docker run -p 127.0.0.1:5001:5000 tripvision-osrm, 배포: http://osrm:5000
    osrm_url: str = "http://127.0.0.1:5001"
    # 자동 수단 선택 기준: 도보가 이 시간(분) 이하면 도보, 넘으면 대중교통 (12-13 결정 5-③)
    walk_max_minutes: float = 15
    # POST /route/legs 호출 제한 (같은 IP 1분, 서버 전체 하루). 카카오 상한은 위에서 따로 센다
    route_per_minute: int = 30
    route_per_day: int = 3000

    # 앱 전용 키: 앱이 X-App-Key 헤더로 보내는 값. 비어 있으면(로컬 개발) 검사하지 않는다. 배포 서버에는 꼭 넣는다.
    app_api_key: str = ""
    # POST /recommend 호출 제한: 같은 IP에서 1분에, 서버 전체로 하루에(한국 날짜) 받는 최대 횟수
    recommend_per_minute: int = 5
    recommend_per_day: int = 100

    # 추천 기록·피드백 SQLite 파일 (git 제외). 기본: Server/ai/var/feedback.sqlite3
    feedback_db_path: Path = Path(__file__).resolve().parents[2] / "var" / "feedback.sqlite3"


settings = Settings()
