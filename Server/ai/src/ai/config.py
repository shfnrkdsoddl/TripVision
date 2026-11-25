from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경 변수와 .env 파일에서 설정을 읽는다. API 키는 코드에 쓰지 않는다."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # 공공데이터포털에서 발급받은 키 (TourAPI, 기상청 단기예보)
    tour_api_key: str = ""
    kma_api_key: str = ""

    # LLM (OpenAI). 키는 .env에만 둔다.
    openai_api_key: str = ""


settings = Settings()
