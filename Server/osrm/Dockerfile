# 부산 도보 경로 엔진 (OSRM). 전처리한 데이터를 이미지에 넣는다 (12-13 결정 7: 데이터 버전 = 이미지 태그).
# 빌드: Server/osrm 에서  docker build -t tripvision-osrm .   (data/busan.osm.pbf 필요, README 참고)
FROM ghcr.io/project-osrm/osrm-backend:v26.6.1-amd64-alpine

# 걷는 속도 5 → 4km/h. 네이버 지도 도보 시간과 8개 구간 비교에서 평균 오차 22% → 11% (docs/devlog.md 12-13)
RUN sed -i 's/local walking_speed = 5$/local walking_speed = 4/' /opt/foot.lua \
 && grep -q 'local walking_speed = 4$' /opt/foot.lua

COPY data/busan.osm.pbf /data/busan.osm.pbf
RUN osrm-extract -p /opt/foot.lua /data/busan.osm.pbf \
 && osrm-partition /data/busan.osrm \
 && osrm-customize /data/busan.osrm \
 && rm /data/busan.osm.pbf

EXPOSE 5000
CMD ["osrm-routed", "--algorithm", "mld", "/data/busan.osrm"]
