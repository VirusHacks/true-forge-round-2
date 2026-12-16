.PHONY: setup test lint samples base case score mcp register run trueforge web web-prod up demo-check demo-zips demo-run demo-run-aws bench-smoke bench-regression bench-release bench-models report testset configure rehearse router calibrate watch demo-client fake-tally

setup:   ## install dependencies (Python into .venv, the web app's node_modules)
	uv sync --all-extras && cd web && npm install --silent

test:    ## run the unit tests
	uv run pytest

lint:    ## check style
	uv run ruff check .

GEN = uv run python -m domains.msme_43bh.generator

samples: ## render the golden sample cases and their answers
	$(GEN) samples

base:    ## build the base case (about 50 vendors) and its answer sheet
	$(GEN) base

case:    ## judges: apply an overlay to the base case, e.g. make case OVERLAY=my.yaml OUT=cases/mine
	$(GEN) overlay $(OVERLAY) $(OUT)

score:   ## the test set offline: replay every saved live run through the rules and score it (no model calls, about 12 s)
	## or one result: make score RESULT=runs/x/result.json CARD=cases/samples/G2/card.yaml CASE=cases/samples/G2/case
	$(if $(RESULT),uv run python -m domains.msme_43bh.score $(RESULT) $(CARD) $(CASE),uv run python -m harness.eval.score_offline)

mcp:      ## start the harness MCP server on :8765 (reads MCP_TOKEN from .env)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m harness.mcp.server --port 8765

router:   ## our model router on :8780 (TrueForge model harness/harness-router); reads config/router.yaml
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m harness.router.server

calibrate: ## rebuild the router's calibration (config/router.calibration.json) from our live runs
	uv run python -m harness.router.calibrate

register: ## register the MCP server and the msme-review agent in TrueForge (MODEL=provider/model)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m agent.register $(if $(MODEL),--model $(MODEL),) $(if $(AGENT),--agent $(AGENT),)

run:      ## run the agent headlessly on a case, e.g. make run CASE=samples/G2/case REPEAT=5
	uv run python -m harness.eval.runner --case $(CASE) --approve --repeat $(or $(REPEAT),1)

trueforge: ## start TrueForge 0.189.0 locally on :8790
	OUTBOUND_URL_ALLOWED_HOSTS='["localhost","127.0.0.1"]' MODEL_HTTP_MAX_RETRIES=6 MODEL_HTTP_BODY_TIMEOUT_MS=900000 \
	MODEL_HTTP_HEADERS_TIMEOUT_MS=900000 npx -y @truefoundry/trueforge@0.189.0

watch:    ## the year-round loop: intake mailbox, Tally sync, daily check, alert and weekly emails (reads .env)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m harness.workspace.daemon

demo-client: ## a demo client dated around today, its Tally export and three emails (FILL=1 takes them all in)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m domains.msme_43bh.generator.client_demo --reset $(if $(FILL),--fill,)

fake-tally: ## a stand-in TallyPrime on :9000 serving the demo client's books (Export requests only)
	uv run python -m harness.workspace.fake_tally --dir examples/client-demo/tally --port 9000

web:      ## start MSME Close Desk on :3000 (development server; installs packages only the first time)
	cd web && ([ -d node_modules ] || npm install) && npm run dev

web-prod: ## the demo build of MSME Close Desk on :3000: standalone production server, no dev overlay
	cd web && ([ -d node_modules ] || npm install) && npm run build && cp -r .next/static .next/standalone/.next/ && ([ ! -d public ] || cp -r public .next/standalone/) && PORT=3000 HOSTNAME=127.0.0.1 node .next/standalone/server.js

up:       ## everything in docker, then configure TrueForge
	docker compose up -d --build && docker compose run --rm setup

demo-check: ## go / no-go before a live demo
	uv run python -m agent.demo_check

demo-zips: ## build ready-to-drop practice ZIPs in runs/demo-zips/ (G2, S1 scanned, G1, hard-2)
	bash scripts/demo/make_practice_zips.sh

demo-run: ## Playwright presenter-paced stage demo against local :3000 (optional ZIP=path MODE=full|review-only AUTO=1)
	cd scripts/demo && ([ -d node_modules ] || npm install --no-fund --no-audit) && node demo_runner.mjs $(if $(ZIP),--zip $(ZIP),) $(if $(ZIP2),--zip2 $(ZIP2),) $(if $(MODE),--mode $(MODE),) $(if $(AUTO),--auto,)

demo-run-aws: ## Playwright presenter-paced stage demo against AWS CloudFront (set DEMO_BASIC_AUTH=u:p if needed)
	cd scripts/demo && ([ -d node_modules ] || npm install --no-fund --no-audit) && node demo_runner.mjs --aws $(if $(ZIP),--zip $(ZIP),) $(if $(ZIP2),--zip2 $(ZIP2),) $(if $(MODE),--mode $(MODE),) $(if $(AUTO),--auto,)

verify-case: ## terminal X-ray + citation/hash/idempotency/CSV audit (CASE=cases/hard-2/case [RUN=runs/...])
	uv run python scripts/demo/verify_demo.py --case $(CASE) $(if $(RUN),--run $(RUN),)

BENCH = set -a; [ -f .env ] && . ./.env; set +a; uv run python -m harness.eval.bench
SMALL = samples/G1 samples/G2 samples/G3 judge/J01 judge/J02 judge/J03 judge/J04 judge/J05 judge/J06 judge/J07 judge/J08 judge/J09 judge/J10 judge/J11 judge/J12
STAMP := $(shell date +%Y%m%d-%H%M)

bench-smoke:      ## tier 1: G2, J05, J10 once (about $0.02)
	$(BENCH) samples/G2:1 judge/J05:1 judge/J10:1 --out runs/smoke-$(STAMP).jsonl && uv run python -m harness.eval.report runs/smoke-$(STAMP).jsonl

bench-regression: ## tier 2: all 17 cases once (about $0.40)
	$(BENCH) $(addsuffix :1,$(SMALL)) base:1 hard:1 --out runs/regression-$(STAMP).jsonl && uv run python -m harness.eval.report runs/regression-$(STAMP).jsonl

bench-release:    ## tier 3: samples and judge x3, base x3, hard x3 (about $1.50)
	$(BENCH) $(addsuffix :3,$(SMALL)) base:3 hard:3 --out runs/release-$(STAMP).jsonl && uv run python -m harness.eval.report runs/release-$(STAMP).jsonl

bench-models:     ## tier 4: the same small cases and base on Haiku 5.5 and GLM 5.3 Flash (about $1.00)
	for m in claude-haiku-5-5 glm-5-3-flash; do \
	  uv run python -m agent.register --agent msme-review-$$m --model truefoundry/$$m && \
	  $(BENCH) $(addsuffix :1,$(SMALL)) base:1 --agent msme-review-$$m --out runs/models-$(STAMP).jsonl; done; \
	uv run python -m harness.eval.report runs/models-$(STAMP).jsonl

report:           ## tables for EVALUATION.md, e.g. make report FILES="runs/release-*.jsonl"
	uv run python -m harness.eval.report $(FILES)

testset:          ## the test set: 10 diverse cases (G1-G3 + J01/J03/J05-J09), auto-starts TrueForge/MCP/router if down, runs live (<5 min, ~$0.05)
	uv run python -m harness.eval.run_testset $(if $(AGENT),--agent $(AGENT),) $(if $(CASES),--cases $(CASES),) $(if $(KEEP_ALIVE),--keep-alive,) --out runs/testset-$(STAMP).jsonl

configure:        ## once TrueForge and the harness are running: model providers, MCP server, all agents (review, routed, ocr, watch)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m agent.setup_trueforge --with-watch --deferred

rehearse:         ## judge simulator: a random normal + hard input (SEED=n), run live and scored, e.g. make rehearse SEED=7
	uv run python -m domains.msme_43bh.generator rehearse --seed $(SEED) && \
	$(BENCH) rehearse/s$(SEED)/S$(SEED)N:1 rehearse/s$(SEED)/S$(SEED)H:1 --out runs/rehearse-$(STAMP).jsonl && \
	uv run python -m harness.eval.report runs/rehearse-$(STAMP).jsonl
