#!/bin/bash
# From your laptop: package this folder (not the web app: that is static files, see deploy-site.sh), upload it and
# rebuild TrueForge, the Finance-Aware Router, and the harness on the server (deploy/aws/README.md).
#   bash deploy/aws/redeploy.sh            (needs the AWS CLI signed in to the account)
set -euo pipefail
cd "$(dirname "$0")/../.."
REGION=${REGION:-ap-south-1}
ACCT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-closedesk-${ACCT: -6}}
IID=$(aws ec2 describe-instances --region "$REGION" --filters Name=tag:Name,Values=closedesk \
  Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].InstanceId' --output text)
[ "$IID" != "None" ] || { echo "no running server tagged closedesk in $REGION"; exit 1; }
TMPDIR_B=$(mktemp -d)
trap 'rm -rf "$TMPDIR_B"' EXIT
TAR="$TMPDIR_B/closedesk.tar"
# Exclude heavy local runs/ while keeping runs/ocr_cache (required by deploy/harness.Dockerfile).
TAR_FLAGS=()
[ "$(uname)" = "Darwin" ] && TAR_FLAGS+=(--no-mac-metadata)
COPYFILE_DISABLE=1 tar cf "$TAR" "${TAR_FLAGS[@]}" --exclude=./.venv --exclude=./.git --exclude=./web \
  --exclude=./scripts/demo/node_modules --exclude=./runs --exclude=./cases/uploads --exclude=./.env --exclude='*/__pycache__' --exclude=./.pytest_cache \
  --exclude=./.ruff_cache --exclude=./docs --exclude=./pitch.txt --exclude='./deploy/aws/*.local*' \
  --exclude=./web/tsconfig.tsbuildinfo .
if [ -d ./runs/ocr_cache ]; then
  COPYFILE_DISABLE=1 tar rf "$TAR" "${TAR_FLAGS[@]}" ./runs/ocr_cache
fi
gzip -f "$TAR"
B="${TAR}.gz"
aws s3 cp "$B" "s3://$BUCKET/deploy/closedesk.tgz" --region "$REGION" --only-show-errors
aws s3 cp deploy/aws/server-deploy.sh "s3://$BUCKET/deploy/server-deploy.sh" --region "$REGION" --only-show-errors
CMD=$(aws ssm send-command --region "$REGION" --instance-ids "$IID" --document-name AWS-RunShellScript \
  --timeout-seconds 3600 --comment "closedesk redeploy" --parameters "commands=[\"aws s3 cp s3://$BUCKET/deploy/server-deploy.sh /opt/server-deploy.sh --region $REGION --only-show-errors\",\"BUCKET=$BUCKET REGION=$REGION bash /opt/server-deploy.sh\"],executionTimeout=[\"3600\"]" \
  --query Command.CommandId --output text)
echo "deploying ($CMD); this takes a few minutes"
until S=$(aws ssm get-command-invocation --region "$REGION" --command-id "$CMD" --instance-id "$IID" --query Status \
  --output text 2>/dev/null) && [[ "$S" =~ ^(Success|Failed|Cancelled|TimedOut)$ ]]; do sleep 20; done
aws ssm get-command-invocation --region "$REGION" --command-id "$CMD" --instance-id "$IID" \
  --query StandardOutputContent --output text | tail -30
echo "result: $S"
[ "$S" = "Success" ]
