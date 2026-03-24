# Local Development

This guide covers everything you need to develop, test, and debug Know Your Stuff on your machine.

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| [Docker](https://docs.docker.com/get-docker/) | 24+ | Running services in containers |
| [Go](https://go.dev/dl/) | 1.22+ | Building the API service |
| [Python](https://www.python.org/downloads/) | 3.11+ | Running the agent service |
| [uv](https://docs.astral.sh/uv/) | latest | Python package management |
| [Make](https://www.gnu.org/software/make/) | any | Running project commands |

Go, Python, and uv are only needed if you want to run services outside Docker (faster iteration). For a purely Docker-based workflow, only Docker and Make are required.

## Getting Started

### Option A: Docker Compose (recommended for first run)

The simplest way to get everything running:

```bash
# 1. Clone the repo
git clone https://github.com/your-org/know-your-stuff.git
cd know-your-stuff

# 2. Configure environment
cd deploy
cp .env.example .env
# Edit .env — set KYS_KNOWLEDGE_REPO_URL and KYS_AGENT_LLM_API_KEY
cd ..

# 3. Start everything
make dev

# 4. Test it
make query QUESTION="What does this project do?"
```

`make dev` builds both Docker images, runs the init container to clone your knowledge repo, starts the agent and API services, and waits for health checks to pass.

### Option B: Run services directly (faster iteration)

For active development, running the services without Docker gives you faster restarts and live reloading.

**Terminal 1 — Python Agent:**

```bash
cd agent
uv sync --extra dev        # Install dependencies (first time only)

# Set required env vars
export KYS_AGENT_LLM_API_KEY=sk-your-key
export KYS_AGENT_KNOWLEDGE_PATH=/path/to/your/knowledge-repo

uv run uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

Or more concisely:

```bash
KYS_AGENT_LLM_API_KEY=sk-your-key \
KYS_AGENT_KNOWLEDGE_PATH=~/repos/your-docs \
make agent-run
```

**Terminal 2 — Go API:**

```bash
cd api

# Set required env vars
export KYS_AGENT_URL=http://localhost:8000
export KYS_KNOWLEDGE_LOCAL_PATH=/path/to/your/knowledge-repo

go run ./cmd/server
```

Or:

```bash
KYS_AGENT_URL=http://localhost:8000 \
KYS_KNOWLEDGE_LOCAL_PATH=~/repos/your-docs \
make go-run
```

**Terminal 3 — Test:**

```bash
make query QUESTION="How do I get started?"
```

### Option C: Hybrid (one service in Docker, one local)

Useful when you're working on one service and want the other running stably.

**Agent in Docker, API local:**

```bash
# Start just the agent in Docker
docker compose -f deploy/docker-compose.yml up agent

# Run API locally, pointing at dockerized agent
KYS_AGENT_URL=http://localhost:8000 make go-run
```

## Project Layout for Development

```
know-your-stuff/
├── api/                    # Go service — edit here, rebuild with `go run`
│   ├── cmd/server/         # Entry point
│   └── internal/           # All business logic
│
├── agent/                  # Python service — edit here, uvicorn --reload picks it up
│   ├── src/                # Source code
│   └── tests/              # Pytest tests
│
└── deploy/                 # Docker Compose + K8s manifests
    └── .env                # Your local config (git-ignored)
```

## Running Tests

```bash
# All tests
make test

# Python agent tests only (60 tests for sandbox security)
make test-agent

# Go tests only
make test-go

# Specific Python test file
cd agent && uv run pytest tests/test_sandbox.py -v

# Specific test by name
cd agent && uv run pytest tests/test_sandbox.py -v -k "test_grep"
```

## Linting

```bash
make lint

# Go
cd api && go vet ./...
cd api && gofmt -l .        # Check formatting (should print nothing)

# Python
cd agent && uv run python -m py_compile src/main.py
```

## Common Development Tasks

### Adding a new allowed shell command

1. Add the command to `ALLOWED_COMMANDS` in `agent/src/tools/sandbox.py`
2. Add a test in `agent/tests/test_sandbox.py` under `TestAllowedCommands`
3. Run `make test-agent` to verify

### Changing the system prompt

Edit `agent/src/prompts/system.py`. If running with `--reload`, changes are picked up automatically.

### Adding a new API endpoint

1. Create a handler in `api/internal/handler/`
2. Register the route in `api/internal/server/server.go`
3. Run `go vet ./...` and test

### Changing the complexity router

Edit `agent/src/agent/router.py`. The `COMPLEXITY_DEFAULTS` dict maps complexity levels to step budgets and model selections.

### Using a different LLM provider locally

Set the environment variables before starting the agent:

```bash
# Ollama (free, local)
export KYS_AGENT_LLM_API_KEY=ollama
export KYS_AGENT_LLM_BASE_URL=http://localhost:11434/v1
export KYS_AGENT_DEFAULT_MODEL=llama3.1
export KYS_AGENT_ROUTER_MODEL=llama3.1

# Then start the agent
make agent-run
```

### Testing with a sample knowledge base

If you don't have a knowledge repo handy, create a temporary one:

```bash
mkdir -p /tmp/test-knowledge/docs
echo "# Getting Started\nWelcome to the project.\n\n## Installation\nRun \`pip install mylib\`." > /tmp/test-knowledge/docs/getting-started.md
echo "# API Reference\n\n## POST /api/query\nSends a question.\n\n## GET /healthz\nHealth check." > /tmp/test-knowledge/docs/api.md
echo "# FAQ\n\n**Q: How do I reset my password?**\nA: Go to Settings > Security." > /tmp/test-knowledge/docs/faq.md

KYS_AGENT_KNOWLEDGE_PATH=/tmp/test-knowledge make agent-run
```

## Debugging

### Agent not returning answers

Check the agent logs for LLM API errors:

```bash
# If running via Docker Compose
docker compose -f deploy/docker-compose.yml logs agent

# Common issues:
# - Invalid API key → 401 from LLM provider
# - Wrong base URL → connection refused
# - Model name doesn't exist at provider → 404
```

### Sandbox rejecting a command

The sandbox validation error message tells you which check failed:

- `"Command not allowed: xyz"` — command not in the allowlist
- `"Blocked pattern detected"` — matched a blocklist regex
- `"Path outside sandbox"` — absolute path resolves outside the knowledge dir
- `"Path traversal not allowed"` — contains `../`

To debug, run the validator directly:

```python
from src.tools.sandbox import validate_command
validate_command("your command here", "/path/to/knowledge")
```

### Health check failing

```bash
# Check liveness
curl http://localhost:8080/healthz

# Check readiness (needs agent + knowledge dir)
curl http://localhost:8080/readyz

# If readyz fails with "agent service unreachable":
curl http://localhost:8000/health    # Check agent directly

# If readyz fails with "knowledge directory not found":
ls /data/knowledge                  # Or your configured path
```

### Viewing the full request/response

Set log level to debug for verbose output:

```bash
KYS_LOG_LEVEL=debug make go-run
KYS_AGENT_LOG_LEVEL=debug make agent-run
```

## Docker Compose with Kafka

To test the Kafka sync strategy locally:

```bash
make dev-kafka
```

This starts a single-node Kafka broker alongside the regular services. The API switches to `SYNC_MODE=kafka` and consumes from the `knowledge-sync` topic.

To simulate a sync event:

```bash
# Produce a message to the topic
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.kafka.yml \
  exec kafka kafka-console-producer --topic knowledge-sync --bootstrap-server localhost:9092
# Type a message and press Enter:
# {"repo": "your-repo", "branch": "main", "commit": "abc123"}
```
