from fastapi import FastAPI

app = FastAPI(title="TripVision AI Server")


@app.get("/health")
def health() -> dict[str, str]:
    """서버가 살아 있는지 확인한다."""
    return {"status": "ok"}
