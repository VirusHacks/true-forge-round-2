# Contributing

We build this the way a normal open-source project works: small changes, each reviewed in a pull request.

## The workflow

1. **Start from an up-to-date `main`.**
   ```bash
   git checkout main && git pull
   ```
2. **Create a branch** named `type/short-description`:
   ```bash
   git checkout -b feat/engine-due-dates
   ```
   Types: `feat` (new behaviour), `fix` (bug fix), `docs`, `test`, `refactor`, `chore` (tooling, config), `eval` (benchmark and scoring).
3. **Commit after each logical change.** Use [Conventional Commits](https://www.conventionalcommits.org/):
   ```
   feat(engine): compute due date with the 45-day cap
   fix(generator): render DD/MM dates on delivery notes
   docs(rubric): add the objection-window hard case
   ```
   One commit, one idea. Say what changed and why, not how.
4. **Push and open a pull request** into `main`:
   ```bash
   git push -u origin feat/engine-due-dates
   gh pr create --fill
   ```
   Fill in the template: what changed, why, how you tested it.
5. **Review.** At least one teammate approves before merge. The reviewer checks that tests pass, the change matches `docs/PROBLEM.md` and `docs/RUBRIC.md`, and no secrets or real data are included.
6. **Squash-merge**, then delete the branch.

**Never push directly to `main`.** The only exception was the initial commit, made before the repository had a branch to merge into.

## Branches or forks?

Everyone with collaborator access works on **branches in this repository**. That is the simplest setup: one remote, CI on every PR, and reviews in one place. Forks also work (forking is enabled, and forks of a private repository stay private), but use them only if you lack write access.

## Rules that matter for this project

- **The rubric is the contract.** A change to the rules goes into `docs/PROBLEM.md` and `docs/RUBRIC.md` first, then independently into `domains/msme_43bh/rules.py` **and** `domains/msme_43bh/oracle/oracle.py`.
- **`rules.py` and `oracle/oracle.py` never share code.** The oracle is the independent check on the engine (verified by `tests/test_mutation.py`).
- **Keep `harness/` domain-agnostic.** Never hardcode domain field names inside `harness/`; verify with `tests/test_domain_generality.py`.
- **No secrets.** Keys go in `.env`, which is gitignored. Update `.env.example` when you add a setting.
- **Synthetic data only.** No real company, supplier or person data.
- **Claim only what fires.** If a TrueForge feature is mentioned in docs or slides, link the session where it fired in `docs/JUDGES.md`.
- **Keep `main` runnable.** If `make test` fails on your branch, don't open the PR yet.
