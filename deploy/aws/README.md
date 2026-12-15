# MSME Close Desk on AWS

**Live:** <https://d1zk9miidndlvy.cloudfront.net>. The web app and TrueForge are on one address, behind the team
password. The password and the inbound-email secret are in `deploy/aws/ACCESS.local.md` on the laptop that deployed
it; that file is gitignored and never committed.

## What runs where

```
https://d1zk9miidndlvy.cloudfront.net        CloudFront: HTTPS, the team password, one address for everything
   ├── /  (pages, /_next, /clients ...)  →  S3 bucket, folder site/: the web app as static files
   ├── /api/...                          →  server :8765, the harness (client files, rules, the daily check)
   ├── /sessions, /agents, /settings,
   │   /schedules, /skills, /assets,
   │   /api/v1/..., /api/internal/...,
   │   /healthz                          →  server :8790, TrueForge (its UI checks approval rights on /api/internal)
   └── /api/intake/email/<secret>        →  server :8765, inbound email (CloudMailin); no password, its own secret

Server (EC2 t4g.micro, 1 GB): TrueForge + the harness, nothing else. The daily client check and the alert and
weekly emails run inside the harness (WORKSPACE_LOOP_SECONDS=300). Only CloudFront can reach its two ports.
Email out: Gmail (smtp.gmail.com with an app password). Email in: CloudMailin posts to the inbound link.
```

| Piece | Why it is there | Cost per month |
|---|---|---|
| **CloudFront** distribution `MSME Close Desk` | HTTPS with AWS's certificate. The password check is a CloudFront Function (`cloudfront/site.js`, `cloudfront/auth.js`, committed without the real credentials). Routing to S3 or to the server by path | Free: always-free tier of 1 TB, 10 M requests and 2 M function runs |
| **S3** bucket `closedesk-<account suffix>` | `site/` holds the web app (CloudFront reads it with an origin access control; the bucket is private). `deploy/` holds the code bundle for the server | About $0.00 (a few MB) |
| **EC2** `t4g.micro`, ARM, Amazon Linux 2023 | TrueForge and the harness keep files and long sessions, so they need a server. 16 GB encrypted gp3 disk and 2 GB swap. CPU credits in standard mode, so no surprise burst charges | About $4.10 |
| **Elastic IP** | The server must reach the TrueFoundry gateway and Gmail, which needs a public IPv4. It also keeps the address CloudFront uses fixed across restarts | About $3.65 |
| **Disk** | | About $1.45 |
| **Security group** `closedesk-origin` | Allows ports 8765 to 8790 only from CloudFront's AWS-managed address list. No SSH, no 80 or 443 | Free |
| **SSM**: Parameter Store `/closedesk/env`, Systems Manager | The server's `.env`, encrypted, fetched at deploy time. Commands run through SSM, so no open SSH port | Free |
| **IAM** roles `closedesk-ec2`, `closedesk-scheduler` | The server may read only its bundle and its settings; the scheduler may only stop this server | Free |
| **EventBridge Scheduler** `closedesk-stop-after-finale` | **Stops the server on 18 Dec 2026 at 00:00 IST**, so it cannot keep billing if forgotten | Free |
| **AWS Budgets** `closedesk-mumbai-5usd` | Emails the team if the Mumbai bill passes $4, or is forecast past $5, in a month | Free |
| **Total** | | **About $9 a month** while running; about $5 while stopped (IP and disk) |

Not deployed, on purpose: no Caddy (CloudFront does HTTPS and the password), no separate watch container (the loop
runs inside the harness), no stand-in Tally (upload a Tally export instead), no CloudWatch.

## Files

| File | Runs on | What it does |
|---|---|---|
| `compose.yml` | the server | TrueForge and the harness only, plus the one-off `setup` that configures TrueForge |
| `server-deploy.sh` | the server | Unpack the bundle, fetch `.env` from SSM, build, start, run `setup`, check every client |
| `user-data.sh` | the server, first boot | Docker, Compose, Buildx, swap |
| `redeploy.sh` | your laptop | Package the code (not the web app), upload it, run `server-deploy.sh`, wait and show the result |
| `deploy-site.sh` | your laptop | Build the web app as static files, upload them to S3, refresh CloudFront |
| `cloudfront/*.js` | CloudFront | The password check, and the page-path rewrite for static files |

## Everyday commands (from `round2/`, AWS CLI signed in)

```bash
bash deploy/aws/redeploy.sh          # ship harness or TrueForge changes
bash deploy/aws/deploy-site.sh       # ship web app changes
aws ec2 stop-instances  --region ap-south-1 --instance-ids <id>    # pause; same IP and data when started again
aws ec2 start-instances --region ap-south-1 --instance-ids <id>
```

To change a server setting (an SMTP value, the inbound-email address), edit the parameter `/closedesk/env` in SSM
Parameter Store, then run `redeploy.sh`.

Sign-in: add `DATABASE_URL='postgresql://…'` (a Neon URL) to `/closedesk/env` and run `redeploy.sh`. CloudFront
already forwards cookies to the harness on `/api/*` (origin request policy AllViewerExceptHostHeader), so the session
cookie works as is. Leave it out and the app runs without sign-in, behind the CloudFront password only.

## Removing everything

In this order:
1. Delete the schedule and the budget.
2. Disable, then delete, the CloudFront distribution, then its two functions and its origin access control.
3. Terminate the instance and release the Elastic IP.
4. Delete the bucket, the parameter `/closedesk/env`, the security group `closedesk-origin`, and the IAM roles
   `closedesk-ec2` (with its instance profile) and `closedesk-scheduler`.
