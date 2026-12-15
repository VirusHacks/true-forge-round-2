#!/bin/bash
# From your laptop: build the web app as static files, upload them to S3 and refresh CloudFront (deploy/aws/README.md).
#   bash deploy/aws/deploy-site.sh
set -euo pipefail
cd "$(dirname "$0")/../../web"
REGION=${REGION:-ap-south-1}
ACCT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-closedesk-${ACCT: -6}}
DIST=$(aws cloudfront list-distributions --query "DistributionList.Items[?Comment=='MSME Close Desk'].Id | [0]" --output text)
rm -rf out
[ -d node_modules ] || npm ci --silent
STATIC_EXPORT=1 NEXT_PUBLIC_TRUEFORGE_URL= npx next build      # TrueForge is on the same address, so the URL is ""
aws s3 sync out "s3://$BUCKET/site/" --delete --region "$REGION" --only-show-errors
aws cloudfront create-invalidation --distribution-id "$DIST" --paths "/*" --query Invalidation.Id --output text
echo "site updated: https://$(aws cloudfront get-distribution --id "$DIST" --query Distribution.DomainName --output text)"
