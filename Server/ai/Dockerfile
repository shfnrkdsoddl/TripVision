# TripVision AI 서버 이미지
# 빌드: docker build -t tripvision-ai Server/ai
# 실행: docker run --rm -p 8000:8000 --env-file Server/ai/.env -v tripvision-var:/app/var tripvision-ai
#   - API 키는 이미지에 넣지 않고 실행할 때 --env-file로 준다 (.dockerignore가 .env를 막는다)
#   - 피드백·추천 기록 SQLite(/app/var)는 볼륨에 둬서 이미지를 바꿔도 남긴다
FROM python:3.12-slim

# uv는 공식 이미지에서 실행 파일만 가져온다 (PC와 같은 버전)
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /bin/uv
# 바이트코드를 미리 만들어 첫 요청을 빠르게, 이미지 안에서는 하드링크 대신 복사, Python은 이미지 것만 쓴다
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# 1) 의존성만 먼저 설치한다. 코드·데이터가 바뀌어도 이 층은 캐시되어 다시 빌드가 빠르다
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# 2) 코드와 데이터 (서버가 실제로 읽는 파일만, 스냅샷 2026-11-26)
#    데이터를 이미지에 넣어 이미지 버전 = 데이터 버전이 되게 한다 (평가 수치의 측정 조건과 같은 스냅샷)
COPY src ./src
COPY data/places_busan.json data/indoor_labels.json data/lcls_names.json data/origins_busan.json ./data/
COPY data/embeddings/text-embedding-3-small.npy data/embeddings/text-embedding-3-small.json ./data/embeddings/
# 프로젝트는 기본(editable)으로 설치한다. 코드가 Path(__file__).parents[2]로 /app/data, /app/var를 찾으므로
# --no-editable로 .venv 안에 복사하면 경로가 어긋난다
RUN uv sync --frozen --no-dev

# 3) root가 아닌 사용자로 실행한다. 쓰기는 피드백 DB 폴더(var)에만 한다
RUN useradd --create-home app && mkdir -p var && chown app var
USER app
ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
# 워커 1개: 데이터·임베딩을 메모리에 한 번만 올리고, SQLite 쓰기도 한 프로세스에서만 한다
CMD ["python", "-m", "uvicorn", "ai.main:app", "--host", "0.0.0.0", "--port", "8000"]
