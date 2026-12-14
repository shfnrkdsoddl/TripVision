# 배포 (AWS EC2 + Docker Compose)

AI 서버를 `https://tripvision.duckdns.org`로 띄운다. 구성과 고른 이유는 `docs/devlog.md` 12-11.

```
휴대폰 앱 ──HTTPS──▶ EC2 (시드니 ap-southeast-2, t3.micro, 80·443만 열림)
                     ├─ caddy  : HTTPS 인증서(Let's Encrypt) 자동 발급·갱신, ai:8000으로 전달
                     └─ ai     : ECR 이미지, 키는 ai.env(Parameter Store에서 생성), 피드백 DB·대중교통 캐시는 볼륨
                          └─ osrm : 도보 경로 엔진(ECR 이미지, 데이터 포함), AI 서버만 부른다
```

| 파일 | 역할 |
|---|---|
| `docker-compose.yml` | ai + caddy. ai는 바깥에 직접 열지 않는다 |
| `Caddyfile` | 도메인(`SITE_DOMAIN`) → `ai:8000` |
| `server_up.sh` | EC2 안에서 실행: `.env`·`ai.env`를 만들고 `docker compose pull && up -d` |
| `deploy.py` | PC에서 실행: 위 파일들을 올리고 `server_up.sh`를 Session Manager로 실행 (SSH 없음) |
| `.env.example`, `ai.env.example` | 서버에 생기는 파일의 형식 (실제 파일은 커밋하지 않는다) |

## 미리 만들어 둔 AWS 리소스 (12-11, 콘솔)
- ECR `tripvision-ai`, `tripvision-osrm` (둘 다 태그 변경 금지, 올릴 때 검사, 태그 있는 이미지 최근 3개만 유지)
- IAM 역할 `tripvision-ec2`: `AmazonEC2ContainerRegistryReadOnly` + `AmazonSSMManagedInstanceCore`
- EC2 `tripvision-ai` (Amazon Linux 2023, 사용자 데이터로 Docker·Compose·ECR 인증 도우미 설치), 보안 그룹 80·443, 탄력적 IP
- Parameter Store SecureString `/tripvision/ai/KMA_API_KEY`, `/OPENAI_API_KEY_APP`, `/APP_API_KEY`, `/KAKAO_REST_API_KEY`
- 도메인 DuckDNS `tripvision.duckdns.org` → 탄력적 IP

## 새 버전 배포 (PC, 저장소 최상위, `aws login`이 된 상태)

```powershell
# 1) 이미지 빌드 (태그: 날짜-커밋)
docker build -t tripvision-ai Server/ai
```

```bash
# 2) ECR에 올리기 (Git Bash). Windows 자격 증명 관리자는 ECR 토큰(약 4,300자)을 저장하지 못해
#    임시 Docker 설정 폴더에 인증을 직접 넣고, 끝나면 지운다 (docs/troubleshooting.md TS-07)
REG=980610527214.dkr.ecr.ap-southeast-2.amazonaws.com; TAG=20261214-8637dba
export DOCKER_CONFIG=$(mktemp -d)
aws ecr get-login-password | python -c "import sys,base64,json;t=sys.stdin.read().strip();print(json.dumps({'credsStore':'','auths':{sys.argv[1]:{'auth':base64.b64encode(('AWS:'+t).encode()).decode()}}}))" $REG > $DOCKER_CONFIG/config.json
docker tag tripvision-ai $REG/tripvision-ai:$TAG && docker push $REG/tripvision-ai:$TAG
rm -rf $DOCKER_CONFIG
```

```powershell
# 3) 서버에 배포
python Server/deploy/deploy.py 20261214-8637dba 20261212   # AI 태그, OSRM 태그
```

- 키를 바꿀 때: Parameter Store 값을 바꾸고 3)을 다시 실행한다.
- 되돌릴 때: 이전 태그로 3)을 실행한다 (ECR에 최근 3개가 남아 있다).
- OSRM(도보 경로 데이터)을 바꿀 때만 `Server/osrm/README.md`대로 이미지를 새로 만들어 `tripvision-osrm`에 올린다. 평소에는 같은 OSRM 태그를 그대로 넘긴다.
- 대중교통 캐시 비우기(부산 노선 개편 공지 때): Session Manager로 `cd /opt/tripvision && docker compose exec -T ai python -m ai.transit_cache --clear`
- 확인: `https://tripvision.duckdns.org/health`
- 3)이 출력 없이 `AccessDenied`로 실패하면 `aws login`을 새로 하고 다시 실행한다 (하루 지난 세션, `docs/troubleshooting.md` TS-09).
