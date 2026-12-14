# 도보 경로 엔진 (OSRM, 부산)

AI 서버의 `POST /route/legs`가 도보 시간·거리·경로 좌표를 계산할 때 부르는 엔진이다. 결정과 비교 수치는 `docs/devlog.md` 2026-12-13.

- 엔진: [OSRM](https://project-osrm.org/) `v26.6.1`, 도보 프로필, 걷는 속도 **4km/h**(기본 5km/h. 네이버 도보와 비교해 평균 오차 22% → 11%)
- 데이터: OpenStreetMap 한국 데이터(Geofabrik)에서 부산 둘레만 잘라 쓴다. **© OpenStreetMap contributors** (ODbL, 앱 지도에 표기)
- 전처리한 데이터를 이미지 안에 넣는다. 데이터 버전 = 이미지 태그(OSM 데이터 날짜). 갱신은 필요할 때 수동으로 한다.

## 데이터 만들기 (PC, 처음 또는 갱신할 때)

```powershell
# 1) 한국 OSM 데이터 (약 300MB, 저장소 밖에 둔다)
curl.exe -L -o D:\osrm\data\south-korea-latest.osm.pbf https://download.geofabrik.de/asia/south-korea-latest.osm.pbf

# 2) 부산 둘레만 잘라 이 폴더의 data/에 (pyosmium, 약 6분)
uv run --no-project --with osmium python clip_busan.py D:\osrm\data\south-korea-latest.osm.pbf data\busan.osm.pbf
```

- `data/`는 git에 올리지 않는다.
- `clip_busan.py`는 길(way)에 속한 지점만 남긴다. 역·상점 같은 단독 지점은 빠지지만 경로 계산에는 필요 없다.

## 이미지 만들기와 로컬 실행

```powershell
docker build -t tripvision-osrm:<OSM 데이터 날짜, 예: 20261212> .
docker run -d --rm --name osrm-foot -p 127.0.0.1:5001:5000 tripvision-osrm:20261212
```

- AI 서버 기본 설정(`OSRM_URL=http://127.0.0.1:5001`)이 이 주소를 부른다.
- 측정(2026-12-14, PC): 빌드 13초, 이미지 298MB, 실행 메모리 약 73MiB, 경로 응답 수 ms.

## 배포

AI 서버와 같은 흐름이다(PC 빌드 → ECR → EC2 Compose). 배포 구성은 `Server/deploy/`에 함께 둔다.
