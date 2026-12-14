#!/bin/bash
# EC2 안에서 실행하는 배포 스크립트 (/opt/tripvision). PC에서 Session Manager(send-command)로 보내 실행한다.
#   사용: server_up.sh <AI 이미지 주소:태그> <도메인> <OSRM 이미지 주소:태그>
# - 키는 파일로 옮기지 않고 Parameter Store(SecureString, /tripvision/ai/*)에서 EC2 역할로 꺼내 ai.env를 만든다.
#   그래서 키가 명령 기록이나 출력에 남지 않는다.
# - docker-compose.yml, Caddyfile은 같은 폴더에 미리 올려 둔다.
set -euo pipefail
IMAGE="$1"
DOMAIN="$2"
OSRM_IMAGE="$3"
REGION="ap-southeast-2"
cd /opt/tripvision

printf 'AI_IMAGE=%s\nSITE_DOMAIN=%s\nOSRM_IMAGE=%s\n' "$IMAGE" "$DOMAIN" "$OSRM_IMAGE" > .env

umask 077
tmp=$(mktemp)
for k in KMA_API_KEY OPENAI_API_KEY_APP APP_API_KEY KAKAO_REST_API_KEY; do
  v=$(aws ssm get-parameter --region "$REGION" --name "/tripvision/ai/$k" --with-decryption \
        --query Parameter.Value --output text)
  printf '%s=%s\n' "$k" "$v" >> "$tmp"
done
mv "$tmp" ai.env
echo "ai.env: $(wc -l < ai.env) keys (values not shown)"

docker compose pull --quiet
docker compose up -d --remove-orphans
docker compose ps --format '{{.Service}} {{.State}} {{.Image}}'
