.PHONY: setup test lint samples base case score mcp register run trueforge web up demo-check

setup:   ## install dependencies into .venv
	uv sync --all-extras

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

score:   ## score an agent result, e.g. make score RESULT=runs/x/result.json CARD=cases/samples/G2/card.yaml CASE=cases/samples/G2/case
	uv run python -m domains.msme_43bh.score $(RESULT) $(CARD) $(CASE)

mcp:      ## start the harness MCP server on :8765 (reads MCP_TOKEN from .env)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m harness.mcp.server --port 8765

register: ## register the MCP server and the msme-review agent in TrueForge (MODEL=provider/model)
	set -a; [ -f .env ] && . ./.env; set +a; uv run python -m agent.register $(if $(MODEL),--model $(MODEL),)

run:      ## run the agent headlessly on a case, e.g. make run CASE=samples/G2/case REPEAT=5
	uv run python -m harness.eval.runner --case $(CASE) --approve --repeat $(or $(REPEAT),1)

trueforge: ## start TrueForge 0.189.0 locally on :8790
	OUTBOUND_URL_ALLOWED_HOSTS='["localhost","127.0.0.1"]' MODEL_HTTP_MAX_RETRIES=6 MODEL_HTTP_BODY_TIMEOUT_MS=900000 \
	MODEL_HTTP_HEADERS_TIMEOUT_MS=900000 npx -y @truefoundry/trueforge@0.189.0

web:      ## start MSME Close Desk on :3000
	cd web && npm install && npm run dev

up:       ## everything in docker, then configure TrueForge
	docker compose up -d --build && docker compose run --rm setup

demo-check: ## go / no-go before a live demo
	uv run python -m agent.demo_check
