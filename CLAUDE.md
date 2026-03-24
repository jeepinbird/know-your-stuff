# Know Your Stuff — AI Development Conventions

## Project Identity

- **Repo**: `know-your-stuff` — cloud-agnostic knowledge search system
- **Status**: Phase 1 MVP — building core query pipeline
- **Architecture doc**: See plan file or `docs/architecture.md` (future)

**No third-party dependencies without explicit user approval.**

## What This Project Does

An LLM agent answers questions by searching through markdown documents using standard Unix commands (grep, find, cat). No embeddings, no vector DB — just file-system search guided by an LLM.

**Core loop**: User query → Go API → Python agent → LLM plans search commands → sandbox executes grep/find/cat → results fed back to LLM → synthesized answer returned.

## Tech Stack

| Layer | Choice | Notes |
|-------|--------|-------|
| API Service | Go (stdlib `net/http`) | Go 1.22+ routing, single binary |
| Agent Service | Python (FastAPI) | Agentic tool-use loop with OpenAI-compatible API |
| LLM Provider | OpenAI-compatible | Works with OpenAI, Azure, Ollama, vLLM, etc. |
| Package Mgmt | `uv` | **Always use uv, never pip** |
| Containers | Docker / K8s | docker-compose for local dev, K8s manifests for prod |
| Knowledge Base | Markdown files | Separate GitHub repo, cloned into each container |

## Project Structure

```
know-your-stuff/
├── api/                          # Go HTTP API service
│   ├── cmd/server/main.go
│   ├── internal/
│   │   ├── server/server.go      # Route registration + middleware
│   │   ├── handler/              # HTTP handlers (query, health)
│   │   ├── middleware/           # Auth, logging, recovery, CORS
│   │   ├── agent/client.go      # HTTP client to Python agent
│   │   └── config/config.go     # Env var configuration
│   ├── go.mod
│   └── Dockerfile
│
├── agent/                        # Python LLM agent service
│   ├── src/
│   │   ├── main.py              # FastAPI entry point
│   │   ├── config.py            # Pydantic settings
│   │   ├── schemas.py           # Request/response models
│   │   ├── agent/
│   │   │   ├── loop.py          # Core agentic tool-use loop
│   │   │   ├── router.py        # Complexity router
│   │   │   └── policy.py        # Step budget enforcement
│   │   ├── tools/
│   │   │   ├── sandbox.py       # Shell command validation + execution
│   │   │   └── registry.py      # Tool definitions for LLM
│   │   ├── prompts/             # System prompts
│   │   └── llm/client.py        # OpenAI-compatible client wrapper
│   ├── tests/
│   ├── pyproject.toml
│   └── Dockerfile
│
├── deploy/
│   ├── docker-compose.yml        # Local development
│   ├── docker-compose.kafka.yml  # Kafka overlay
│   └── k8s/                      # Kubernetes manifests (future)
│
├── Makefile                      # All project commands live here
└── CLAUDE.md
```

## Commands

```bash
make help          # Show all available targets
make dev           # Start all services via Docker Compose
make dev-down      # Stop services
make test          # Run all tests (Python + Go)
make test-agent    # Run Python agent tests only
make test-go       # Run Go tests only
make lint          # Lint both services
make go-build      # Build Go binary locally
make go-run        # Run Go API locally (no Docker)
make agent-run     # Run Python agent locally (no Docker)
make query QUESTION="your question here"  # Smoke test
```

## Conventions

### Go (api/)
- **Routing**: Go 1.22+ `http.ServeMux` with method patterns (`GET /healthz`)
- **Logging**: `log/slog` structured JSON logging
- **Errors**: Wrap with `fmt.Errorf("context: %w", err)`
- **Config**: All via environment variables, parsed in `config.Load()`
- **No external dependencies** beyond stdlib

### Python (agent/)
- **Package management**: Always `uv`, never `pip`
- **Framework**: FastAPI with Pydantic models
- **LLM client**: `openai` library (works with any OpenAI-compatible endpoint)
- **Shell sandbox**: All commands validated against allowlist before execution
- **Testing**: pytest with pytest-asyncio

### General
- Put all runnable commands in the Makefile — no standalone scripts
- Environment variables prefixed with `KYS_` (API) or `KYS_AGENT_` (agent)
- No hardcoded secrets — always via env vars
