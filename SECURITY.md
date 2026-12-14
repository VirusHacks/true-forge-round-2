# Security Policy

## Scope and data policy

- **Synthetic data only:** All cases, vendor records, Udyam numbers, GSTINs, PDFs, and emails in this repository are synthetic. Never commit real company, supplier, or taxpayer data.
- **No committed secrets:** Model provider keys (`TFY_API_KEY`), Daytona keys, and `MCP_TOKEN` live in `.env` (gitignored) or TrueForge's settings store. Never commit `.env` or credential files.
- **Mock action ledger:** Payment batch releases, Clause 22 schedules, and Form MSME-1 filings write only to local `runs/*/actions.jsonl` files. No bank API or government portal is touched.

## Built-in security controls

| Control | Implementation |
|---|---|
| MCP authentication | `Authorization: Bearer $MCP_TOKEN` required on `/mcp` (`harness/mcp/server.py`); Docker Compose keeps the harness unexposed outside the internal network |
| Human approval gate | TrueForge `require_approval_for_tools: [release_payment_batch, file_return]` + SHA-256 `findings_hash` verification |
| Prompt-injection quarantine | `domains/msme_43bh/extract.py` + `plugin.py` detect and quarantine injected instructions; models cannot compute totals or bypass deterministic rules |
| Citation & ownership grounding | Strict verbatim quote verification (`harness/verify/grounding.py`), per-entity PDF & email ownership, buyer-sender domain validation |
| Upload & path safety | ZIP bomb limits (50 MB compressed, 200 MB unpacked, 2,000 files) and strict path-traversal containment (`harness/app_api.py`) |

## Reporting a vulnerability

If you discover a security bug (such as a grounding bypass, path traversal, auth bypass, or prompt-injection escape), please open a private security advisory on GitHub rather than a public issue, with reproduction steps.
