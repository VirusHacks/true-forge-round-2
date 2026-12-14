.PHONY: setup test lint samples base case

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
