#!/bin/bash
# From your laptop: package this folder (not the web app: that is static files, see deploy-site.sh), upload it and
# rebuild TrueForge and the harness on the server (deploy/aws/README.md).
#   bash deploy/aws/redeploy.sh            (needs the AWS CLI signed in to the account)
set -euo pipefail
cd "$(dirname "$0")/../.."
REGION=${REGION:-ap-south-1}
ACCT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-closedesk-${ACCT: -6}}
IID=$(aws ec2 describe-instances --region "$REGION" --filters Name=tag:Name,Values=closedesk \
  Name=instance-state-name,Values=running --query 'Reservations[0].Instances[0].InstanceId' --output text)
[ "$IID" != "None" ] || { echo "no running server tagged closedesk in $REGION"; exit 1; }
B=$(mktemp -d)/closedesk.tgz
COPYFILE_DISABLE=1 tar czf "$B" --no-mac-metadata --exclude=./.venv --exclude=./.git --exclude=./web \
  --exclude=./runs --exclude=./cases/uploads --exclude=./.env --exclude='*/__pycache__' --exclude=./.pytest_cache \
  --exclude=./.ruff_cache --exclude=./docs --exclude=./pitch.txt --exclude='./deploy/aws/*.local*' \
  --exclude=./web/tsconfig.tsbuildinfo .
aws s3 cp "$B" "s3://$BUCKET/deploy/closedesk.tgz" --region "$REGION" --only-show-errors
aws s3 cp deploy/aws/server-deploy.sh "s3://$BUCKET/deploy/server-deploy.sh" --region "$REGION" --only-show-errors
CMD=$(aws ssm send-command --region "$REGION" --instance-ids "$IID" --document-name AWS-RunShellScript \
  --timeout-seconds 3600 --comment "closedesk redeploy" --parameters "commands=[\"aws s3 cp s3://$BUCKET/deploy/server-deploy.sh /opt/server-deploy.sh --region $REGION --only-show-errors\",\"BUCKET=$BUCKET REGION=$REGION bash /opt/server-deploy.sh\"],executionTimeout=[\"3600\"]" \
  --query Command.CommandId --output text)
echo "deploying ($CMD); this takes a few minutes"
until S=$(aws ssm get-command-invocation --region "$REGION" --command-id "$CMD" --instance-id "$IID" --query Status \
  --output text 2>/dev/null) && [[ "$S" =~ ^(Success|Failed|Cancelled|TimedOut)$ ]]; do sleep 20; done
aws ssm get-command-invocation --region "$REGION" --command-id "$CMD" --instance-id "$IID" \
  --query StandardOutputContent --output text | tail -20
echo "result: $S"
