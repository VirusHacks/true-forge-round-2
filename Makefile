.PHONY: setup test lint

setup:   ## install dependencies into .venv
	uv sync --all-extras

test:    ## run the unit tests
	uv run pytest

lint:    ## check style
	uv run ruff check .
