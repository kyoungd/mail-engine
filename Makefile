.DEFAULT_GOAL := help

# DB=<name> points migrate/run/console/seed-contacts at another database on the same
# server (one checkout and one .env serve every branch). Unset: .env's own.
DBSWITCH = $(if $(DB),export OWNER_DATABASE_URL="$${OWNER_DATABASE_URL%/*}/$(DB)" READONLY_DATABASE_URL="$${READONLY_DATABASE_URL%/*}/$(DB)" && ,)
.PHONY: help up down migrate run run-public console test e2e e2e-mail integration seed-contacts lint fmt nuke

help: ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

up: ## Start Postgres and wait until healthy
	docker compose up -d --wait

down: ## Stop Postgres (keeps data volume)
	docker compose down

migrate: ## Apply migrations as the owner role, then the grain swap (ground rule 4)
	@set -a && . ./.env && set +a && $(DBSWITCH)\
		uv run yoyo apply --batch --database "$$OWNER_DATABASE_URL" db/migrations && \
		uv run python -m jobs.migrate_grain --ensure-swapped

run: ## Start the web window (sources .env)
	@set -a && . ./.env && set +a && $(DBSWITCH)\
		uv run uvicorn web.api:app --host 127.0.0.1 --port $${WEB_PORT:?WEB_PORT not set in .env}

run-public: ## Start the public landing pages (sources .env)
	@set -a && . ./.env && set +a && $(DBSWITCH)\
		uv run uvicorn web.public:app --host 127.0.0.1 --port $${PUBLIC_PORT:?PUBLIC_PORT not set in .env}

console: ## Operator menu over the partner/DNC CLIs (sources .env)
	@set -a && . ./.env && set +a && $(DBSWITCH)PYTHONPATH=. uv run python -m jobs.console

test: ## Run the test suite (fast, offline; e2e+integration deselected; truncates mailengine_test, never dev)
	@set -a && . ./.env && set +a && \
		uv run python scripts/ensure-test-db.py && \
		export OWNER_DATABASE_URL="$${OWNER_DATABASE_URL%/*}/mailengine_test" \
		       READONLY_DATABASE_URL="$${READONLY_DATABASE_URL%/*}/mailengine_test" && \
		uv run pytest

e2e: ## The partner journey and the three first-campaign journeys (truncates mailengine_test, never dev)
	@set -a && . ./.env && set +a && \
		uv run python scripts/ensure-test-db.py && \
		export OWNER_DATABASE_URL="$${OWNER_DATABASE_URL%/*}/mailengine_test" \
		       READONLY_DATABASE_URL="$${READONLY_DATABASE_URL%/*}/mailengine_test" && \
		uv run pytest -m e2e tests/e2e/test_partner_journey.py tests/e2e/test_campaign_journey.py -v

e2e-mail: ## Mail funnel vs the REAL Lob test env (un-parked 2026-12-11; part of the gate before any mailing)
	@set -a && . ./.env && set +a && \
		uv run python scripts/ensure-test-db.py && \
		export OWNER_DATABASE_URL="$${OWNER_DATABASE_URL%/*}/mailengine_test" \
		       READONLY_DATABASE_URL="$${READONLY_DATABASE_URL%/*}/mailengine_test" && \
		uv run pytest -m e2e tests/e2e/test_journey.py -v

integration: ## Read-only pins vs live cross-repo seams (skips what isn't running; STRICT=1 fails on skips)
	@set -a && . ./.env && set +a && \
		uv run pytest -m integration tests/integration -v $${STRICT:+--integration-strict}

guide-check: ## The guide vs the real model (spends a little; skips if unconfigured; STRICT=1 fails on skips)
	@set -a && . ./.env && set +a && \
		export OWNER_DATABASE_URL="$${OWNER_DATABASE_URL%/*}/mailengine_test" \
		       READONLY_DATABASE_URL="$${READONLY_DATABASE_URL%/*}/mailengine_test" && \
		STRICT=$(STRICT) uv run pytest -m model tests/model -v -rs

seed-contacts: ## Upsert seed addresses from config/seeds.json (idempotent); BUSINESS=<id> for one business's own
	@set -a && . ./.env && set +a && $(DBSWITCH)uv run python -m jobs.seed_cli $(if $(BUSINESS),--business $(BUSINESS),)

lint: ## Lint (ruff) and type-check (pyright)
	uv run ruff check .
	pyright

fmt: ## Auto-format with ruff
	uv run ruff format .

nuke: ## Stop Postgres and destroy the data volume
	docker compose down -v
