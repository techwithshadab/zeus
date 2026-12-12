# Zeus developer commands. All configuration lives in .env (see .env.example).
SHELL := /bin/bash
COMPOSE := docker compose

.PHONY: help env check-env test test-cov lint scan sonar snyk up-quality up up-app up-data up-obs up-all down logs ps clean-volumes pipelines-validate ingest dbt-build

help: ## Show targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-14s\033[0m %s\n",$$1,$$2}'

env: ## Create .env from .env.example with generated internal secrets (never overwrites)
	@./scripts/init-env.sh

check-env: ## Show which keys are set (masked) and validate config
	@set -a; source .env; set +a; uv run --package zeus-core zeus-check-env

test: ## Run Python unit tests
	uv run pytest -q

lint: ## Lint Python
	uv run ruff check .

test-cov: ## Tests with coverage report (coverage.xml)
	uv run pytest -q --cov --cov-report=term --cov-report=xml:coverage.xml

scan: ## Run every ENABLED scanner (SonarQube, Snyk); disabled ones are skipped
	@./scripts/scan.sh all

sonar: ## SonarQube scan (needs SONARQUBE_ENABLED=true + SONAR_TOKEN)
	@./scripts/scan.sh sonar

snyk: ## Snyk scan (needs SNYK_ENABLED=true + SNYK_TOKEN)
	@./scripts/scan.sh snyk

pipelines-validate: ## Validate the Dagster code location (no database needed)
	cd data/pipelines && DAGSTER_HOME=$$(mktemp -d) uv run --package zeus-pipelines dagster definitions validate -m zeus_pipelines.definitions

ingest: ## Ingest one dataset outside Dagster (make ingest d=chi_scofflaw [p=2026-01-01]); needs DATABASE_URL + SOCRATA_APP_TOKEN
	uv run --package zeus-pipelines python -m zeus_pipelines.ingest run $(d) $(if $(p),--partition $(p),)

dbt-build: ## dbt build against the warehouse (DATABASE_URL or ZEUS_DB_* env vars)
	uv run --package zeus-pipelines python -m zeus_pipelines.dbt_cli build

up-quality: ## Start self-hosted SonarQube (http://localhost:9000)
	$(COMPOSE) --profile quality up -d

up: ## Start db + redis only
	$(COMPOSE) up -d --build db redis

up-app: ## Start the application (frontend, api, agent-worker, mcp, mailpit)
	$(COMPOSE) --profile app up -d --build

up-data: ## Start Dagster (webserver + daemon)
	$(COMPOSE) --profile data up -d --build

up-obs: ## Start self-hosted Langfuse
	$(COMPOSE) --profile observability up -d

up-all: ## Start everything
	$(COMPOSE) --profile app --profile data --profile observability up -d --build

down: ## Stop everything (keeps data volumes)
	$(COMPOSE) --profile app --profile data --profile observability --profile dev --profile quality down

ps: ## Service status
	$(COMPOSE) --profile app --profile data --profile observability --profile dev ps

logs: ## Follow logs (make logs s=api)
	$(COMPOSE) --profile app --profile data --profile observability --profile dev logs -f $(s)

clean-volumes: ## DANGER: stop and delete ALL data volumes
	@read -p "Delete all Zeus data volumes? [y/N] " a && [[ $$a == y ]] && \
	$(COMPOSE) --profile app --profile data --profile observability --profile dev down -v
