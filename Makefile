.PHONY: setup run fetch test lint frontend-setup frontend-dev frontend-build dev docker-build docker-run clean-db-cache

setup:
	python3 -m venv .venv
	.venv/bin/pip install --upgrade pip
	.venv/bin/pip install -e ".[dev]"

run:
	.venv/bin/uvicorn backend.api:app --reload --port 8000

fetch:
	.venv/bin/python -m backend.cli fetch --input examples/sample_entities.csv

test:
	.venv/bin/pytest -v

lint:
	.venv/bin/ruff check backend/ tests/

frontend-setup:
	cd frontend && npm install

frontend-dev:
	cd frontend && npm run dev

frontend-build:
	cd frontend && npm run build

dev:
	@echo "Starting backend and frontend..."
	@make run &
	@sleep 2
	@make frontend-dev

docker-build:
	docker build -t compliance-screening-agent .

docker-run:
	docker compose up

clean-db-cache:
	rm -f data/cache.db
	@echo "Cache cleared. Next run will start fresh."
