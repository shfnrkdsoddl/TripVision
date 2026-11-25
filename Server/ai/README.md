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

## 서버 확인

- 상태 확인: http://127.0.0.1:8000/health
- API 문서(자동 생성): http://127.0.0.1:8000/docs
