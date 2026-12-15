#!/bin/bash
# Runs ON the server (through AWS Systems Manager): unpack the uploaded bundle, fetch .env from SSM Parameter Store,
# build and start TrueForge, the Finance-Aware Router, and the harness, configure TrueForge, and check every client.
#   BUCKET=closedesk-xxxxxx REGION=ap-south-1 bash server-deploy.sh
set -euo pipefail
: "${BUCKET:?}" "${REGION:?}"
until [ -f /opt/closedesk/.bootstrapped ]; do echo "waiting for first boot to finish"; sleep 10; done
cd /opt/closedesk
aws s3 cp "s3://$BUCKET/deploy/closedesk.tgz" bundle.tgz --region "$REGION" --only-show-errors
rm -rf src.new && mkdir src.new && tar xzf bundle.tgz -C src.new
mkdir -p src.new/runs/ocr_cache
aws ssm get-parameter --region "$REGION" --name /closedesk/env --with-decryption --query Parameter.Value \
  --output text > src.new/.env
chmod 600 src.new/.env
rm -rf src.old && { [ -d src ] && mv src src.old || true; } && mv src.new src
cd src
C="docker compose -f deploy/aws/compose.yml"
# The first deploy (14 Dec) ran a bigger stack under the project name "src"; stop it but keep its data volumes.
docker compose -p src down --remove-orphans 2>/dev/null || true
$C build --progress plain 2>&1 | tail -n 25
$C up -d --remove-orphans
for i in $(seq 1 60); do $C exec -T trueforge node -e "fetch('http://127.0.0.1:8790/healthz').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))" && break; sleep 3; done
for i in $(seq 1 30); do $C exec -T harness python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/health', timeout=3)" && break; sleep 2; done
for i in $(seq 1 30); do $C exec -T router python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8780/', timeout=3)" && break; sleep 2; done
$C run --rm setup
$C exec -T harness python - <<'PY'
from harness.workspace import check, ops, store
wss = store.all_workspaces()
for w in wss:
    if w.settings["tally"].get("enabled") and ("127.0.0.1" in w.settings["tally"]["url"] or "fake-tally" in
                                                w.settings["tally"]["url"]):
        w.save_settings({"tally": {"enabled": False}})   # the demo's stand-in Tally is not deployed: upload exports
    print(w.id, check.run_check(w)["headline"])
feed = ops.list_notifications(wss)
print(f"notifications ({feed['storage']}): {feed['unread']} unread / {feed['total']} active")
PY
$C ps --format '{{.Service}}\t{{.State}}'
