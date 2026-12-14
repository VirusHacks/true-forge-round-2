#!/bin/bash
# Runs ON the server (through AWS Systems Manager): unpack the uploaded bundle, fetch .env from SSM Parameter Store,
# build and start everything, configure TrueForge, and point the demo client at the stand-in Tally.
#   BUCKET=closedesk-deploy-xxxxxx REGION=ap-south-1 bash server-deploy.sh
set -euo pipefail
: "${BUCKET:?}" "${REGION:?}"
until [ -f /opt/closedesk/.bootstrapped ]; do echo "waiting for first boot to finish"; sleep 10; done
cd /opt/closedesk
aws s3 cp "s3://$BUCKET/closedesk.tgz" bundle.tgz --region "$REGION" --only-show-errors
rm -rf src.new && mkdir src.new && tar xzf bundle.tgz -C src.new
aws ssm get-parameter --region "$REGION" --name /closedesk/env --with-decryption --query Parameter.Value \
  --output text > src.new/.env
chmod 600 src.new/.env
rm -rf src.old && { [ -d src ] && mv src src.old || true; } && mv src.new src
cd src
C="docker compose -f docker-compose.yml -f deploy/aws/compose.aws.yml"
$C build --progress plain 2>&1 | tail -n 25
$C up -d --remove-orphans
for i in $(seq 1 60); do $C exec -T trueforge node -e "fetch('http://127.0.0.1:8790/healthz').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))" && break; sleep 3; done
$C run --rm setup
$C exec -T harness python - <<'PY'
from harness.workspace import check, store
for w in store.all_workspaces():
    if w.settings["tally"].get("enabled") and "127.0.0.1" in w.settings["tally"]["url"]:
        w.save_settings({"tally": {"url": "http://fake-tally:9000"}})
    print(w.id, check.run_check(w)["headline"])
PY
$C ps --format '{{.Service}}\t{{.State}}'
