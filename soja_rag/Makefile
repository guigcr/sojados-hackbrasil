export UV_CACHE_DIR := $(CURDIR)/.cache/uv
PYTHON ?= python3
UV := .venv/bin/uv
RUN := $(UV) run --locked

.PHONY: setup test lint typecheck migrate doctor test-integration
setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install uv==0.13.9
	$(UV) sync --locked --group dev
test:
	$(RUN) pytest -m "not postgres"
lint:
	$(RUN) ruff check .
	$(RUN) ruff format --check .
typecheck:
	$(RUN) mypy sojarag
migrate:
	$(RUN) sojarag migrate
doctor:
	$(RUN) sojarag doctor
test-integration:
	$(RUN) pytest -m postgres --no-cov
