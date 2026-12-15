# MSME Close Desk on AWS

**Live:** <https://d1zk9miidndlvy.cloudfront.net>. The web app and TrueForge are on one address, behind the team
password. The password and the inbound-email secret are in `deploy/aws/ACCESS.local.md` on the laptop that deployed
it; that file is gitignored and never committed.

## What runs where

```
https://d1zk9miidndlvy.cloudfront.net        CloudFront: HTTPS, the team password, one address for everything
   ├── /  (pages, /_next, /clients ...)  →  S3 bucket, folder site/: the web app as static files
   ├── /api/...                          →  server :8765, the harness (client files, rules, daily check, ops & alerts)
   ├── /sessions, /agents, /settings,
   │   /schedules, /skills, /assets,
   │   /api/v1/..., /api/internal/...,
   │   /healthz                          →  server :8790, TrueForge (its UI checks approval rights on /api/internal)
   └── /api/intake/email/<secret>        →  server :8765, inbound email (CloudMailin); no password, its own secret

Server (EC2 t4g.micro, 1 GB + 2 GB swap):
   ├── trueforge (:8790) — agents (msme-review, msme-review-routed, msme-ocr, msme-due-watch), approvals, Vision OCR
   ├── router    (:8780, internal only) — Finance-Aware 4-Tier Router (SA 320 Tax-At-Risk + ±3d boundary + failover)
   └── harness   (:8765) — MCP tools, REST API, day-to-day invoice ops, Neon/local alerts, daily check loop (300s)

Only CloudFront can reach ports 8765 and 8790; router (:8780) is reachable only inside the Docker network.
Email out: Resend API (RESEND_API_KEY) or Gmail SMTP (smtp.gmail.com) + optional Slack/WhatsApp HTTPS webhooks.
Email in: CloudMailin posts to the inbound link.
```

| Piece | Why it is there | Cost per month |
|---|---|---|
| **CloudFront** distribution `MSME Close Desk` | HTTPS with AWS's certificate. The password check is a CloudFront Function (`cloudfront/site.js`, `cloudfront/auth.js`, committed without the real credentials). Routing to S3 or to the server by path | Free: always-free tier of 1 TB, 10 M requests and 2 M function runs |
| **S3** bucket `closedesk-<account suffix>` | `site/` holds the web app (CloudFront reads it with an origin access control; the bucket is private). `deploy/` holds the code bundle for the server | About $0.00 (a few MB) |
| **EC2** `t4g.micro`, ARM, Amazon Linux 2023 | TrueForge, the lightweight router (~25 MB), and the harness keep files and long sessions, so they need a server. 16 GB encrypted gp3 disk and 2 GB swap. CPU credits in standard mode, so no surprise burst charges | About $4.10 |
| **Elastic IP** | The server must reach the TrueFoundry gateway, Gemini, Neon, and email/webhook providers, which needs a public IPv4. Keeps CloudFront's origin fixed across restarts | About $3.65 |
| **Disk** | 16 GB encrypted gp3 | About $1.45 |
| **Security group** `closedesk-origin` | Allows ports 8765 and 8790 only from CloudFront's AWS-managed address list. No SSH, no 80 or 443 | Free |
| **SSM**: Parameter Store `/closedesk/env`, Systems Manager | The server's `.env`, encrypted, fetched at deploy time. Commands run through SSM, so no open SSH port | Free |
| **IAM** roles `closedesk-ec2`, `closedesk-scheduler` | The server may read only its bundle and its settings; the scheduler may only stop this server | Free |
| **EventBridge Scheduler** `closedesk-stop-after-finale` | **Stops the server on 18 Dec 2026 at 00:00 IST**, so it cannot keep billing if forgotten | Free |
| **AWS Budgets** `closedesk-mumbai-5usd` | Emails the team if the Mumbai bill passes $4, or is forecast past $5, in a month | Free |
| **Total** | | **About $9 a month** while running; about $5 while stopped (IP and disk) |

Not deployed, on purpose: no Caddy (CloudFront does HTTPS and the password), no separate watch container (the loop
runs inside the harness via `WORKSPACE_LOOP_SECONDS=300`), no stand-in Tally (upload a Tally export instead), no CloudWatch.

## Files

| File | Runs on | What it does |
|---|---|---|
| `compose.yml` | the server | TrueForge, Finance-Aware `router` (internal), and `harness`, plus one-off `setup` (`--with-watch --deferred`) |
| `server-deploy.sh` | the server | Unpack bundle (preserving `runs/ocr_cache`), fetch `.env` from SSM, build, start, wait for TrueForge/harness/router health, run `setup`, check every client & sync notifications |
| `user-data.sh` | the server, first boot | Docker, Compose, Buildx, 2 GB swap |
| `redeploy.sh` | your laptop | Package server code + `runs/ocr_cache` (excluding `web/` and heavy `runs/`), upload to S3, run `server-deploy.sh` via SSM |
| `deploy-site.sh` | your laptop | Build the web app as static files (`STATIC_EXPORT=1`), upload to S3, invalidate CloudFront |
| `cloudfront/*.js` | CloudFront | Team password check, and static clean-URL rewrite (`/clients` → `/clients/index.html`) |

## Everyday commands (from `round2/`, AWS CLI signed in via `aws login`)

```bash
bash deploy/aws/redeploy.sh          # ship harness, router, or TrueForge changes
bash deploy/aws/deploy-site.sh       # ship web app changes (S3 + CloudFront invalidation)
aws ec2 stop-instances  --region ap-south-1 --instance-ids <id>    # pause; same IP and data when started again
aws ec2 start-instances --region ap-south-1 --instance-ids <id>
```

To change a server setting, edit `/closedesk/env` in SSM Parameter Store, then run `redeploy.sh`:

- **Neon Postgres sign-in & notifications (`DATABASE_URL`):** add `DATABASE_URL='postgresql://…'` to `/closedesk/env` and run `redeploy.sh`. This enables per-firm sign-in, client/review ownership isolation (`cd_users`, `cd_sessions`, `cd_owners`), and synced operational alerts (`cd_notifications`). CloudFront forwards cookies on `/api/*` (`AllViewerExceptHostHeader`). Without `DATABASE_URL`, the app runs in local no-login mode behind the CloudFront team password with per-workspace local alert files.
- **Vision OCR (`GEMINI_API_KEYS`):** optional Google Gemini key so `msme-ocr` uses native `google-gemini/gemini-3-5-flash` (otherwise falls back inside TrueForge to `truefoundry/claude-haiku-5-5`).
- **Transactional Email (`RESEND_API_KEY` or `SMTP_*`):** set `RESEND_API_KEY` (+ optional `RESEND_FROM`) for Resend HTTP delivery, or `SMTP_HOST` / `SMTP_USER` / `SMTP_PASSWORD` for Gmail/SMTP. Per-client Slack/WhatsApp/Teams HTTPS webhooks are configured right in the client's Settings panel.

## Removing everything

In this order:
1. Delete the schedule and the budget.
2. Disable, then delete, the CloudFront distribution, then its two functions and its origin access control.
3. Terminate the instance and release the Elastic IP.
4. Delete the bucket, the parameter `/closedesk/env`, the security group `closedesk-origin`, and the IAM roles
   `closedesk-ec2` (with its instance profile) and `closedesk-scheduler`.
