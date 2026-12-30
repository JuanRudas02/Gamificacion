# Racha — tareas de desarrollo. `make help` lista todas.
SHELL := /bin/bash
VENV  := $(CURDIR)/.venv/bin
WEB   := apps/web
PYTHON ?= python3.12

.DEFAULT_GOAL := help
.PHONY: help setup dev dev-server dev-web test test-server test-web lint lint-server lint-web fmt build secrets migrate-prod

help: ## Lista los comandos disponibles
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-13s\033[0m %s\n", $$1, $$2}'

setup: ## Instala todo (Python 3.12 y Node 22) y crea la base local
	test -d .venv || $(PYTHON) -m venv .venv
	$(VENV)/pip install -q -r requirements-dev.txt pre-commit
	npm ci --prefix $(WEB)
	cd apps/server && DEBUG=1 $(VENV)/python manage.py migrate
	-$(VENV)/pre-commit install

dev: ## Web (http://localhost:5173) y API (http://localhost:8000) a la vez
	@$(MAKE) -j2 dev-server dev-web

dev-server:
	cd apps/server && DEBUG=1 $(VENV)/python manage.py migrate && DEBUG=1 $(VENV)/python manage.py runserver 8000

dev-web:
	npm run dev --prefix $(WEB)

test: ## Pruebas de web y servidor en paralelo
	@$(MAKE) -j2 test-server test-web

test-server:
	cd apps/server && DEBUG=1 $(VENV)/python -m pytest

test-web:
	npm test --prefix $(WEB)

lint: ## Linters de web y servidor en paralelo
	@$(MAKE) -j2 lint-server lint-web

lint-server:
	$(VENV)/ruff check api scripts apps/server
	$(VENV)/ruff format --check api scripts apps/server

lint-web:
	npm run lint --prefix $(WEB)
	npm run typecheck --prefix $(WEB)

fmt: ## Corrige y formatea el Python
	$(VENV)/ruff check --fix api scripts apps/server
	$(VENV)/ruff format api scripts apps/server

build: ## Compila el sitio como en producción
	npm run build --prefix $(WEB)

secrets: ## Genera los secretos para pegar en Vercel
	@echo "SECRET_KEY=$$(openssl rand -hex 32)"
	@echo "ENCRYPTION_KEY=$$(openssl rand -base64 32 | tr '+/' '-_')"
	@echo "CRON_SECRET=$$(openssl rand -hex 32)"

migrate-prod: ## Migra la base de producción (pide la conexión de sesión, puerto 5432)
	@url="$$MIGRATE_DATABASE_URL"; \
	if [ -z "$$url" ]; then read -rsp "Conexión de sesión de Supabase (puerto 5432; no se muestra): " url; echo; fi; \
	case "$$url" in *:6543/*) echo "Esa es la conexión de transacciones (6543). Usa la de sesión, puerto 5432."; exit 1;; \
		postgres*:5432/*) ;; *) echo "No parece una conexión de Postgres con puerto 5432."; exit 1;; esac; \
	export DATABASE_URL="$$url" SECRET_KEY=solo-migrar CRON_SECRET=solo-migrar; \
	export ENCRYPTION_KEY="$$(openssl rand -base64 32 | tr '+/' '-_')"; unset DEBUG; \
	cd apps/server && $(VENV)/python manage.py migrate --plan || exit 1; \
	read -rp "¿Aplicar estos cambios? Escribe si: " ok; \
	[ "$$ok" = "si" ] && $(VENV)/python manage.py migrate --noinput || { echo "No se aplicó."; exit 1; }
