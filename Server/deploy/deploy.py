"""PC에서 EC2로 배포한다: 배포 파일을 올리고 server_up.sh를 Session Manager로 실행한다.

사용 (저장소 최상위에서, aws login이 된 상태):
    python Server/deploy/deploy.py <AI 이미지 태그> <OSRM 이미지 태그>     예) 20261214-4d3ebf1 20261212
    (OSRM 태그 = OSM 데이터 날짜. Server/osrm/README.md)

- SSH 없이 SSM send-command로만 서버에 명령을 보낸다 (EC2는 80·443만 열려 있다).
- 파일 내용은 base64로 보낸다. 키는 보내지 않는다 (서버가 Parameter Store에서 직접 꺼낸다).
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AWS = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Amazon\AWSCLIV2\aws.exe") if os.name == "nt" else "aws"
INSTANCE_ID = "i-0559e6f76d6455498"
REGISTRY = "980610527214.dkr.ecr.ap-southeast-2.amazonaws.com"
REPO = f"{REGISTRY}/tripvision-ai"
OSRM_REPO = f"{REGISTRY}/tripvision-osrm"
DOMAIN = "tripvision.duckdns.org"
HERE = Path(__file__).parent
FILES = ["docker-compose.yml", "Caddyfile", "server_up.sh"]


def aws(*args: str) -> str:
    return subprocess.run([AWS, *args, "--output", "text"], check=True, capture_output=True, text=True).stdout.strip()


def main() -> None:
    tag, osrm_tag = sys.argv[1], sys.argv[2]
    commands = ["set -e", "mkdir -p /opt/tripvision", "cd /opt/tripvision"]
    for name in FILES:
        b64 = base64.b64encode((HERE / name).read_bytes().replace(b"\r\n", b"\n")).decode()
        commands.append(f"echo {b64} | base64 -d > {name}")
    commands += ["chmod +x server_up.sh", f"./server_up.sh {REPO}:{tag} {DOMAIN} {OSRM_REPO}:{osrm_tag}"]

    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump({"commands": commands, "executionTimeout": ["600"]}, f)
        params = f.name
    try:
        cmd_id = aws("ssm", "send-command", "--instance-ids", INSTANCE_ID, "--document-name", "AWS-RunShellScript",
                     "--comment", f"deploy {tag} osrm {osrm_tag}", "--parameters", f"file://{params}", "--query", "Command.CommandId")
    finally:
        os.unlink(params)
    print("command", cmd_id)
    while True:
        time.sleep(3)
        status = aws("ssm", "get-command-invocation", "--command-id", cmd_id, "--instance-id", INSTANCE_ID,
                     "--query", "Status")
        if status not in ("Pending", "InProgress", "Delayed"):
            break
    out = aws("ssm", "get-command-invocation", "--command-id", cmd_id, "--instance-id", INSTANCE_ID,
              "--query", "[StandardOutputContent,StandardErrorContent]")
    print("status", status)
    print(out)
    sys.exit(0 if status == "Success" else 1)


if __name__ == "__main__":
    main()
