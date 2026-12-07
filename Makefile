PY ?= .venv/bin/python

.PHONY: venv test lint
venv:
	uv venv -p 3.14 .venv
	uv pip install -p .venv -e backend/ms-core -e backend/ms-cli pytest==9.2.0 ruff==0.17.6

test:
	$(PY) -m pytest backend/ms-core
	$(PY) -m pytest backend/ms-cli || [ $$? -eq 5 ]

lint:
	.venv/bin/ruff check backend
	.venv/bin/ruff format --check backend
