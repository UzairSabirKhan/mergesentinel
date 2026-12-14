PY ?= .venv/bin/python

.PHONY: venv test lint dashboard atc
venv:
	uv venv -p 3.14 .venv
	uv pip install -p .venv -e backend/ms-core -e backend/ms-cli -e backend/ms-hosted pytest==9.2.0 ruff==0.17.6 \
		-r evaluation/requirements.txt

test:
	$(PY) -m pytest backend/ms-core
	$(PY) -m pytest backend/ms-cli
	$(PY) -m pytest backend/ms-hosted
	$(PY) -m pytest -q evaluation/test_metrics.py

lint:
	.venv/bin/ruff check backend
	.venv/bin/ruff check --config backend/ms-core/pyproject.toml evaluation scripts
	.venv/bin/ruff format --check backend
	.venv/bin/ruff format --check --config backend/ms-core/pyproject.toml evaluation scripts

dashboard:
	cd frontend/ms-dashboard && npm ci --no-audit --no-fund && npm run typecheck && npm run build

# Automated test cases of the report (ATC-01..ATC-60), with a JUnit report per package.
atc:
	mkdir -p reports
	cd backend/ms-core && ../../$(PY) -m pytest -m atc -o addopts="" -v -p no:cacheprovider --junitxml=../../reports/atc-core.xml
	cd backend/ms-cli && ../../$(PY) -m pytest -m atc -o addopts="" -v -p no:cacheprovider --junitxml=../../reports/atc-cli.xml
	cd backend/ms-hosted && ../../$(PY) -m pytest -m atc -o addopts="" -v -p no:cacheprovider --junitxml=../../reports/atc-hosted.xml
