.PHONY: install run-api run-cli test eval lint format docker-up docker-down clean

install:
	pip install -r requirements-dev.txt

run-api:
	python main.py --mode api

run-cli:
	python main.py --mode cli --query "$(Q)"

test:
	python -m pytest tests -q

eval:
	python -m pytest evals -q

lint:
	ruff check .

format:
	ruff format .
	ruff check --fix .

docker-up:
	docker compose up --build

docker-down:
	docker compose down

clean:
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache
