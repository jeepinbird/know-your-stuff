.PHONY: help dev dev-local dev-down build test test-agent test-go lint query go-build go-run agent-run

# Defaults
API_URL  ?= http://localhost:8080
API_KEY  ?= dev-key-change-me
QUESTION ?= What is Chatterbox and when would I use it?
CONV_ID  ?=

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-20s\033[0m %s\n", $$1, $$2}'

# --- Local dev (Docker Compose) ---

dev: ## Start all services via Docker Compose
	docker compose -f deploy/docker-compose.yml up --build

dev-down: ## Stop all services
	docker compose -f deploy/docker-compose.yml down

dev-local: ## Start services with local knowledge dir (set KYS_KNOWLEDGE_LOCAL_DIR)
	docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml up --build

dev-kafka: ## Start all services with Kafka overlay
	docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.kafka.yml up --build

# --- Build ---

build: ## Build both Docker images
	docker compose -f deploy/docker-compose.yml build

go-build: ## Build Go API binary locally
	cd api && go build -o bin/server ./cmd/server

# --- Run locally (without Docker) ---

go-run: ## Run Go API locally
	cd api && go run ./cmd/server

agent-run: ## Run Python agent locally
	cd agent && uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload

# --- Test ---

test: test-agent test-go ## Run all tests

test-agent: ## Run Python agent tests
	cd agent && uv run pytest tests/ -v

test-go: ## Run Go tests
	cd api && go test ./...

# --- Lint ---

lint: ## Lint both services
	cd api && go vet ./...
	cd agent && uv run python -m py_compile src/main.py

# --- Smoke test ---

query: ## Send a test query (usage: make query QUESTION="..." CONV_ID="...")
	@curl -s -X POST "$(API_URL)/api/query" \
		-H "Content-Type: application/json" \
		-H "Authorization: Bearer $(API_KEY)" \
		-d '{"question": "$(QUESTION)", "conversation_id": "$(CONV_ID)"}' | python3 -m json.tool
