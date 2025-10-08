# DOME Interchain Event Distributor - Makefile

.PHONY: help install install-dev test test-unit test-integration lint format type-check security-check clean build run docker-build docker-run docker-compose-up docker-compose-down

# Default target
help:
	@echo "DOME Interchain Event Distributor - Available commands:"
	@echo ""
	@echo "Development:"
	@echo "  install           Install production dependencies"
	@echo "  install-dev       Install development dependencies"
	@echo "  run               Run the application locally"
	@echo ""
	@echo "Testing:"
	@echo "  test              Run all tests"
	@echo "  test-unit         Run unit tests only"
	@echo "  test-integration  Run integration tests only"
	@echo "  test-performance  Run performance tests"
	@echo ""
	@echo "Code Quality:"
	@echo "  lint              Run all linting checks"
	@echo "  format            Format code with black and isort"
	@echo "  type-check        Run type checking with mypy"
	@echo "  security-check    Run security scans"
	@echo ""
	@echo "Docker:"
	@echo "  docker-build      Build Docker image"
	@echo "  docker-run        Run Docker container"
	@echo "  docker-compose-up Start all services with docker-compose"
	@echo "  docker-compose-down Stop all services"
	@echo ""
	@echo "Utilities:"
	@echo "  clean             Clean up build artifacts"
	@echo "  docs              Generate documentation"

# Installation
install:
	pip install -e .

install-dev:
	pip install -e ".[dev,performance]"
	pre-commit install

# Testing
test: test-unit test-integration

test-unit:
	pytest tests/unit -v --cov=src --cov-report=term-missing --cov-report=html

test-integration:
	pytest tests/integration -v -m integration

test-performance:
	pytest tests/performance -v -m performance

test-watch:
	pytest-watch tests/unit

# Code Quality
lint: lint-flake8 lint-black lint-isort lint-mypy

lint-flake8:
	flake8 src tests

lint-black:
	black --check src tests

lint-isort:
	isort --check-only src tests

lint-mypy:
	mypy src

format:
	black src tests
	isort src tests

type-check:
	mypy src

security-check:
	bandit -r src/
	safety check

# Development
run:
	uvicorn dome_ied.api.main:app --host 0.0.0.0 --port 8000 --reload

run-prod:
	uvicorn dome_ied.api.main:app --host 0.0.0.0 --port 8000 --workers 4

# Docker
docker-build:
	docker build -t dome-ied:latest .

docker-build-dev:
	docker build --target development -t dome-ied:dev .

docker-run:
	docker run -p 8000:8000 dome-ied:latest

docker-run-dev:
	docker run -p 8000:8000 -v $(PWD)/src:/app/src dome-ied:dev

docker-compose-up:
	docker-compose up -d

docker-compose-down:
	docker-compose down -v

docker-compose-logs:
	docker-compose logs -f

# Database/Cache management
redis-cli:
	docker-compose exec redis-1 redis-cli -a dome_redis_password

redis-flush:
	docker-compose exec redis-1 redis-cli -a dome_redis_password FLUSHALL

# Monitoring
logs:
	docker-compose logs -f dome-ied

metrics:
	curl http://localhost:9090/metrics

health:
	curl http://localhost:8000/api/v1/health

# Utilities
clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	rm -rf build/
	rm -rf dist/
	rm -rf htmlcov/
	rm -rf .coverage
	rm -rf .pytest_cache/
	rm -rf .mypy_cache/

docs:
	mkdocs build

docs-serve:
	mkdocs serve

# Development utilities
shell:
	python -c "from dome_ied.config.settings import get_settings; import IPython; IPython.embed()"

db-shell:
	docker-compose exec redis-1 redis-cli -a dome_redis_password

# Performance testing
load-test:
	locust --headless --users 100 --spawn-rate 10 --host http://localhost:8000 --run-time 300s

# Release management
version:
	@echo "Current version: $(shell python -c 'import dome_ied; print(dome_ied.__version__)')"

# CI/CD helpers
ci-install:
	pip install -e ".[dev]"

ci-test:
	pytest tests/ -v --cov=src --cov-report=xml

ci-build:
	docker build --target production -t dome-ied:ci .

# Environment setup
setup-dev: install-dev
	cp .env.example .env
	@echo "Development environment setup complete!"
	@echo "Please edit .env file with your configuration."

setup-prod:
	@echo "Production setup requires manual configuration."
	@echo "Please refer to deployment documentation."