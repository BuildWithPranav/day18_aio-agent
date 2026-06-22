.PHONY: install dev lint test format run api scheduler docker

install:
	pip install -e ".[dev]"

lint:
	ruff check src
	mypy src/aio_agent

test:
	pytest src/tests -v

format:
	ruff check src --fix
	ruff format src

api:
	uvicorn aio_agent.api:app --reload --host 0.0.0.0 --port 8000

scheduler:
	python -m aio_agent.scheduler

audit:
	python -m aio_agent.cli --brand $(BRAND) --competitors $(COMPETITORS)

docker:
	docker compose up --build
