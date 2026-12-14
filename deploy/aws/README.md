# MSME Close Desk on AWS

**Live (from 14 Dec 2026):**

| What | URL |
|---|---|
| The app (Clients, the review desk, the audit pack) | <https://3-109-6-55.sslip.io> |
| TrueForge (the agent sessions) | <https://tf.3-109-6-55.sslip.io> |
| Inbound-email link for CloudMailin | `https://3-109-6-55.sslip.io/api/intake/email/<secret>` |

Both sites ask for a user name and password; the team has them (and the inbound-email secret) in
`deploy/aws/ACCESS.local.md`, which is never committed. The server **stops itself on 18 Dec 2026 at 00:00 IST**
(an EventBridge Scheduler one-off, `closedesk-stop-after-finale`), and an AWS budget (`closedesk-mumbai-5usd`) emails
the team if the Mumbai bill passes $4 or is forecast past $5 in a month.

One small server runs everything: TrueForge, the harness (MCP tools and the app API), the web app, the year-round loop
(`watch`), a stand-in Tally for the demo client, and Caddy in front for HTTPS and the password.

| | |
|---|---|
| Region | Mumbai, `ap-south-1` |
| Server | EC2 `t4g.small` (2 vCPU, 2 GB, ARM), Amazon Linux 2023, 20 GB encrypted gp3 disk, 2 GB swap, CPU credits in *standard* mode (no surprise burst charges) |
| Address | Elastic IP, with a free hostname from sslip.io: `https://<ip-with-dashes>.sslip.io` (the app) and `https://tf.<ip-with-dashes>.sslip.io` (TrueForge) |
| HTTPS | Caddy, with free Let's Encrypt certificates |
| Access | One user and password (basic auth) for both hosts; signing in to the app sets a cookie that also lets TrueForge's panel inside the app load. The inbound-email link is the only path without the password: it carries its own secret |
| Ports open | 80 and 443 only. No SSH: the server is managed through AWS Systems Manager |
| Secrets | `.env` for the server lives in SSM Parameter Store (`/closedesk/env`, encrypted) and is fetched at deploy time; never in git or in the bundle |
| Cost | about **$14 a month** while it runs: t4g.small $0.0112/h (~$8.2), public IPv4 $0.005/h (~$3.6), disk ~$1.8. Stopping the instance stops the compute charge; the IP and disk still cost ~$5/month |

The URLs, the password and the inbound-email link are in `deploy/aws/ACCESS.local.md` on the laptop that deployed it
(gitignored).

## Files

| File | Runs on | What it does |
|---|---|---|
| `compose.aws.yml` | the server | Overrides `docker-compose.yml`: only Caddy is published; adds `caddy` and `fake-tally`; restarts on failure |
| `Caddyfile` | the server | The two hosts, the password, the cookie, the password-free inbound-email path |
| `user-data.sh` | the server, first boot | Docker, Compose, Buildx, swap |
| `server-deploy.sh` | the server | Unpack the bundle, fetch `.env`, build, start, configure TrueForge (`setup`), point the demo client at the stand-in Tally, check every client |
| `redeploy.sh` | your laptop | Package this folder, upload it, run `server-deploy.sh`, wait and show the result |

## Everyday commands (from `round2/`, AWS CLI signed in)

```bash
bash deploy/aws/redeploy.sh                                                  # ship the current code
aws ec2 stop-instances  --region ap-south-1 --instance-ids <id>               # pause (stops compute charges)
aws ec2 start-instances --region ap-south-1 --instance-ids <id>               # resume; same IP, same data
aws ssm start-session   --region ap-south-1 --target <id>                     # a shell on the server (needs the
                                                                              # Session Manager plugin)
```

To change a server setting (an SMTP value, the inbound-email address), edit the parameter `/closedesk/env` in SSM
Parameter Store, then run `redeploy.sh`.

## Removing everything

Delete the schedule `closedesk-stop-after-finale` and the budget `closedesk-mumbai-5usd`, terminate the instance, release the Elastic IP, delete the bucket `closedesk-deploy-*`, the parameter `/closedesk/env`,
the security group `closedesk-web`, the IAM roles `closedesk-ec2` (and its instance profile) and
`closedesk-scheduler`.
