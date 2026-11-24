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

- 상태 확인: http://127.0.0.1:8000/health
- API 문서(자동 생성): http://127.0.0.1:8000/docs
