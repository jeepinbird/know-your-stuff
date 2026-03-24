# Know Your Stuff

A cloud-agnostic knowledge search system that answers questions by searching through markdown documents. No embeddings. No vector database. Just an LLM agent that knows how to `grep`.

## How It Works

You point it at a GitHub repo full of markdown docs. When a user asks a question, an LLM agent runs shell commands (`grep`, `find`, `cat`) against a local clone of that repo to find the relevant content, then synthesizes an answer citing the source files.

```
User: "How do I configure authentication?"

Agent thinks: I need to search the docs for authentication info.
  → grep -rl "authentication" . --include="*.md" | head -5
  → cat docs/auth/getting-started.md
  → grep -n -C3 "configure" docs/auth/getting-started.md

Agent: "Based on docs/auth/getting-started.md, you configure authentication by..."
```

The agent decides what to search for, reads the results, and repeats until it has enough context to answer. All file access is sandboxed to read-only commands within the knowledge base directory.

## Architecture

```
┌──────────────────────────────────────────────────────────────────┐
│  Pod (replicated via HPA)                                        │
│                                                                  │
│  ┌─────────────┐    HTTP :8000     ┌──────────────────────────┐  │
│  │  Go API     │ ───────────────→  │  Python Agent            │  │
│  │  :8080      │                   │  (FastAPI)               │  │
│  │             │  ←──────────────  │                          │  │
│  │  • auth     │    JSON response  │  • LLM agentic loop      │  │
│  │  • rate lim │                   │  • shell sandbox         │  │
│  │  • logging  │                   │  • complexity router     │  │
│  └─────────────┘                   └──────────────────────────┘  │
│        │                                    │                    │
│        │                     (grep/find/cat)│                    │
│        ▼                                    ▼                    │
│  ┌──────────────────────────────────────────────────────────┐    │
│  │  /data/knowledge  (read-only volume)                     │    │
│  │  └── your-markdown-repo/                                 │    │
│  └──────────────────────────────────────────────────────────┘    │
│        ▲                                                         │
│  ┌─────┴────────                                                 │
│  │ Sync sidecar │ ← git pull on schedule / webhook / Kafka       │
│  └──────────────┘                                                │
└──────────────────────────────────────────────────────────────────┘
```

Each pod contains four containers:

| Container | Purpose |
|-----------|---------|
| **init-knowledge** | Clones the knowledge repo on pod startup |
| **api** | Go HTTP service — receives queries, authenticates, proxies to agent |
| **agent** | Python service — runs the LLM agentic loop, executes sandboxed searches |
| **sync** | Keeps the knowledge repo up to date via polling, webhook, or Kafka |

## Quick Start

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) and Docker Compose
- An OpenAI API key (or any OpenAI-compatible provider)
- A GitHub repo containing markdown documents

### 1. Clone and configure

```bash
git clone https://github.com/jeepinbird/know-your-stuff.git
cd know-your-stuff/deploy
cp .env.example .env
```

Edit `.env` and set the two required values:

```bash
KYS_KNOWLEDGE_REPO_URL=https://github.com/jeepinbird/your-docs.git
KYS_AGENT_LLM_API_KEY=sk-your-key-here
```

### 2. Start the services

```bash
cd ..   # back to repo root
make dev
```

This builds both Docker images, clones your knowledge repo, and starts the API on `http://localhost:8080`.

### 3. Ask a question

```bash
make query QUESTION="What is the deployment process?"
```

Or with curl directly:

```bash
curl -s -X POST http://localhost:8080/api/query \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer dev-key-change-me" \
  -d '{"question": "What is the deployment process?"}' | python3 -m json.tool
```

### Local knowledge directory (skip git clone)

If you already have the markdown repo checked out locally, you can bind-mount it directly instead of having Docker clone it:

```bash
KYS_KNOWLEDGE_LOCAL_DIR=~/path/to/your-markdown-repo make dev-local
```

This skips the `init-knowledge` git clone and mounts your local directory read-only into both containers.

### 4. Stop

```bash
make dev-down
```

## Using a Different LLM Provider

Know Your Stuff works with any OpenAI-compatible API. Set `KYS_AGENT_LLM_BASE_URL` in your `.env`:

| Provider | Base URL | Notes |
|----------|----------|-------|
| OpenAI | `https://api.openai.com/v1` | Default |
| Ollama (local) | `http://host.docker.internal:11434/v1` | Free, runs on your machine |
| Azure OpenAI | `https://YOUR_RESOURCE.openai.azure.com/openai/deployments/YOUR_DEPLOYMENT` | Enterprise |
| vLLM | `http://your-vllm-host:8000/v1` | Self-hosted |
| Together AI | `https://api.together.xyz/v1` | Cloud |
| Groq | `https://api.groq.com/openai/v1` | Fast inference |

## API Reference

### `POST /api/query`

Send a question and receive an answer.

**Headers:**
- `Authorization: Bearer <api-key>` (or `X-API-Key: <api-key>`)
- `Content-Type: application/json`

**Request body:**
```json
{
  "question": "How do I configure authentication?",
  "model": "gpt-4o",        // optional: override model
  "max_steps": 15           // optional: override step budget
}
```

**Response:**
```json
{
  "answer": "Based on docs/auth/getting-started.md, you configure...",
  "sources": [
    {"path": "docs/auth/getting-started.md"},
    {"path": "docs/auth/providers.md"}
  ],
  "tool_calls": [
    {
      "tool": "bash_batch",
      "input": "{\"commands\": [\"grep -rl 'authentication' . --include='*.md' | head -5\"]}",
      "output": "$ grep -rl ...\n./docs/auth/getting-started.md\n./docs/auth/providers.md",
      "duration_ms": 12
    }
  ],
  "model": "gpt-4o",
  "duration_ms": 3420,
  "token_usage": {
    "input_tokens": 1250,
    "output_tokens": 340,
    "total_tokens": 1590
  }
}
```

### `GET /healthz`

Liveness probe. Returns `200` if the process is running.

### `GET /readyz`

Readiness probe. Returns `200` if both the agent service is reachable and the knowledge directory exists.

## Project Structure

```
know-your-stuff/
├── api/                          # Go HTTP API service
│   ├── cmd/server/main.go        # Entry point
│   ├── internal/
│   │   ├── server/               # Route registration + middleware wiring
│   │   ├── handler/              # Query proxy, health checks
│   │   ├── middleware/           # Auth, logging, recovery, CORS
│   │   ├── agent/                # HTTP client to Python agent
│   │   └── config/               # Env var configuration
│   └── Dockerfile
│
├── agent/                        # Python LLM agent service
│   ├── src/
│   │   ├── main.py              # FastAPI app
│   │   ├── agent/               # Agentic loop, complexity router, step policy
│   │   ├── tools/               # Shell sandbox + tool definitions
│   │   ├── prompts/             # System prompts
│   │   └── llm/                 # OpenAI-compatible client
│   ├── tests/
│   └── Dockerfile
│
├── deploy/
│   ├── .env.example             # Environment variable template
│   ├── docker-compose.yml       # Local development
│   ├── docker-compose.kafka.yml # Kafka overlay
│   └── k8s/                     # Kubernetes manifests
│       ├── namespace.yml
│       ├── configmap.yml
│       ├── secret.yml
│       ├── deployment.yml       # Pod with init + api + agent + sync
│       ├── service.yml
│       ├── hpa.yml              # Autoscaler (2–20 replicas)
│       ├── ingress.yml
│       └── pdb.yml
│
├── Makefile                     # All project commands
├── CLAUDE.md                    # AI assistant conventions
└── docs/
    ├── architecture.md          # Deep dive into system design
    ├── configuration.md         # All environment variables
    ├── deployment.md            # K8s, AWS, GCP deployment guides
    └── local-development.md     # Local dev setup and workflows
```

## Make Targets

```
make help          Show all available targets
make dev           Start all services via Docker Compose
make dev-local     Start with local knowledge dir (set KYS_KNOWLEDGE_LOCAL_DIR)
make dev-down      Stop all services
make dev-kafka     Start with Kafka overlay
make build         Build both Docker images
make test          Run all tests (Python + Go)
make test-agent    Run Python agent tests only
make test-go       Run Go tests only
make lint          Lint both services
make go-build      Build Go binary locally
make go-run        Run Go API locally (no Docker)
make agent-run     Run Python agent locally (no Docker)
make query         Send a test query (QUESTION="..." API_KEY="...")
```

## Documentation

| Doc | What's in it |
|-----|-------------|
| [Architecture](docs/architecture.md) | System design, data flow, security model, scaling |
| [Configuration](docs/configuration.md) | Every environment variable, with defaults and examples |
| [Deployment](docs/deployment.md) | Kubernetes, AWS EKS, GCP GKE, and production hardening |
| [Local Development](docs/local-development.md) | Setup, running without Docker, testing, debugging |

## Security

The shell sandbox is the security-critical component. It enforces:

- **Command allowlist** — only `grep`, `find`, `cat`, `head`, `tail`, `ls`, `wc`, `sort`, and other read-only commands
- **Pattern blocklist** — blocks `$(...)`, backticks, `eval`, interpreters, write redirects, network tools, destructive commands
- **Path validation** — all file paths must resolve inside the knowledge base directory
- **Execution limits** — 30-second timeout per command, 50KB max output
- **Restricted environment** — minimal `PATH`, no access to system directories
- **Read-only volume** — the knowledge base is mounted read-only in the agent container

See [Architecture > Security Model](docs/architecture.md#security-model) for details.

## License

TBD
