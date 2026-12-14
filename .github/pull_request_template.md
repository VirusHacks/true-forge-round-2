## What changed
<!-- One or two concise sentences describing the change. -->

## Why
<!-- Link the issue, failure mode in docs/FAILURE_MODES.md, or rule in docs/PROBLEM.md / docs/RUBRIC.md. -->

## Verification
- [ ] `make lint` (`uv run ruff check .`) passes with 0 errors
- [ ] `make test` (`uv run pytest -q`) passes
- [ ] Web build (`cd web && npm run build`) passes (if `web/` touched)
- [ ] Tested on a case (name & result):
- [ ] TrueForge session link (if agent behavior or TrueForge settings changed):

## Invariants checklist
- [ ] Small, focused PR (Conventional Commits)
- [ ] `harness/` remains 100% domain-agnostic (`tests/test_domain_generality.py` passes)
- [ ] `domains/msme_43bh/rules.py` and `domains/msme_43bh/oracle/oracle.py` share zero code (`tests/test_mutation.py` passes)
- [ ] Rule changes are reflected in `docs/PROBLEM.md` and `docs/RUBRIC.md`
- [ ] No `.env`, API keys, secrets, or real company/supplier data
