# Configuration

All configuration is via environment variables (12-factor app). No config files. For Docker Compose, set them in `deploy/.env`. For Kubernetes, use the ConfigMap and Secret in `deploy/k8s/`.

## Required Variables

These must be set for the system to function.

| Variable | Service | Description |
|----------|---------|-------------|
| `KYS_KNOWLEDGE_REPO_URL` | API | Git clone URL of the knowledge base repo |
| `KYS_AGENT_LLM_API_KEY` | Agent | API key for the LLM provider |

## Go API Service Variables

All prefixed with `KYS_`.

### Server

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_LISTEN_ADDR` | `:8080` | Address and port the HTTP server binds to |
| `KYS_LOG_LEVEL` | `info` | Log level: `debug`, `info`, `warn`, `error` |

### Agent Communication

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_AGENT_URL` | `http://localhost:8000` | URL of the Python agent service. In K8s, the agent runs as a sidecar, so this stays as `localhost`. In Docker Compose, use the service name (`http://agent:8000`). |
| `KYS_AGENT_TIMEOUT_SEC` | `120` | Timeout for requests to the agent. Set high enough for complex queries that make many LLM round-trips. |

### Authentication

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_API_KEYS` | *(empty)* | Comma-separated list of valid API keys. When empty, auth is **disabled** (development mode). For production, always set this. |

Example: `KYS_API_KEYS=key-abc123,key-def456`

### Rate Limiting

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_RATE_LIMIT_RPS` | `10` | Maximum requests per second (per IP) |
| `KYS_RATE_LIMIT_BURST` | `20` | Burst capacity above the rate limit |

### Knowledge Repo

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_KNOWLEDGE_REPO_URL` | *(required)* | Git clone URL. Supports HTTPS. Example: `https://github.com/your-org/docs.git` |
| `KYS_KNOWLEDGE_REPO_BRANCH` | `main` | Branch to track |
| `KYS_KNOWLEDGE_LOCAL_PATH` | `/data/knowledge` | Where the repo is cloned locally. Rarely needs changing. |
| `KYS_KNOWLEDGE_GIT_TOKEN` | *(empty)* | GitHub Personal Access Token for private repos. The token is injected into the clone URL as `https://x-access-token:<token>@github.com/...` |

### Sync

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_SYNC_MODE` | `poll` | How the knowledge repo stays updated. Options: `poll`, `webhook`, `kafka` |
| `KYS_SYNC_POLL_INTERVAL` | `5m` | How often to `git pull` when `SYNC_MODE=poll`. Go duration format: `30s`, `5m`, `1h`. |
| `KYS_WEBHOOK_SECRET` | *(empty)* | Secret for validating GitHub webhook signatures. Required when `SYNC_MODE=webhook`. |

### Kafka (when `SYNC_MODE=kafka`)

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_KAFKA_BROKERS` | *(empty)* | Comma-separated list of Kafka broker addresses. Example: `kafka-1:9092,kafka-2:9092` |
| `KYS_KAFKA_TOPIC` | `knowledge-sync` | Topic to consume sync events from |
| `KYS_KAFKA_GROUP_ID` | `kys-sync` | Consumer group ID |

### CORS

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_CORS_ORIGINS` | `*` | Comma-separated list of allowed origins. Use `*` for development, specific origins for production. |

## Python Agent Service Variables

All prefixed with `KYS_AGENT_`.

### Server

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_AGENT_HOST` | `0.0.0.0` | Bind host |
| `KYS_AGENT_PORT` | `8000` | Bind port |
| `KYS_AGENT_LOG_LEVEL` | `info` | Log level |

### LLM Provider

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_AGENT_LLM_API_KEY` | *(required)* | API key for the LLM provider |
| `KYS_AGENT_LLM_BASE_URL` | `https://api.openai.com/v1` | Base URL of the OpenAI-compatible API. Change this to use other providers. |
| `KYS_AGENT_LLM_TIMEOUT_SEC` | `120` | Timeout for LLM API calls |

### Models

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_AGENT_DEFAULT_MODEL` | `gpt-4o` | Default model for answering questions |
| `KYS_AGENT_ROUTER_MODEL` | `gpt-4o-mini` | Model used by the complexity router (should be fast and cheap) |
| `KYS_AGENT_ROUTER_MODEL_TRIVIAL` | `gpt-4o-mini` | Model for trivial-complexity questions |
| `KYS_AGENT_ROUTER_MODEL_SIMPLE` | `gpt-4o-mini` | Model for simple-complexity questions |
| `KYS_AGENT_ROUTER_MODEL_MODERATE` | `gpt-4o` | Model for moderate-complexity questions |
| `KYS_AGENT_ROUTER_MODEL_COMPLEX` | `gpt-4o` | Model for complex questions |

You can use the same model for all complexities (e.g., set everything to `gpt-4o`) or differentiate to balance cost and quality.

### Sandbox

| Variable | Default | Description |
|----------|---------|-------------|
| `KYS_AGENT_KNOWLEDGE_PATH` | `/data/knowledge` | Path to the knowledge base directory |
| `KYS_AGENT_COMMAND_TIMEOUT_SEC` | `30` | Max execution time for a single shell command |
| `KYS_AGENT_MAX_OUTPUT_BYTES` | `50000` | Max output size per command (truncated beyond this) |

## Example Configurations

### Minimal (local dev with OpenAI)

```bash
KYS_KNOWLEDGE_REPO_URL=https://github.com/your-org/docs.git
KYS_AGENT_LLM_API_KEY=sk-your-key
```

### Local dev with Ollama

```bash
KYS_KNOWLEDGE_REPO_URL=https://github.com/your-org/docs.git
KYS_AGENT_LLM_API_KEY=ollama
KYS_AGENT_LLM_BASE_URL=http://host.docker.internal:11434/v1
KYS_AGENT_DEFAULT_MODEL=llama3.1
KYS_AGENT_ROUTER_MODEL=llama3.1
```

### Production with webhook sync

```bash
KYS_KNOWLEDGE_REPO_URL=https://github.com/your-org/docs.git
KYS_KNOWLEDGE_GIT_TOKEN=ghp_xxxx
KYS_AGENT_LLM_API_KEY=sk-your-key
KYS_API_KEYS=prod-key-1,prod-key-2
KYS_SYNC_MODE=webhook
KYS_WEBHOOK_SECRET=whsec_xxxx
KYS_CORS_ORIGINS=https://your-app.example.com
KYS_LOG_LEVEL=info
```

### Enterprise with Kafka sync

```bash
KYS_KNOWLEDGE_REPO_URL=https://github.com/your-org/docs.git
KYS_KNOWLEDGE_GIT_TOKEN=ghp_xxxx
KYS_AGENT_LLM_API_KEY=sk-your-key
KYS_API_KEYS=team-key-1,team-key-2,team-key-3
KYS_SYNC_MODE=kafka
KYS_KAFKA_BROKERS=kafka-1.internal:9092,kafka-2.internal:9092
KYS_KAFKA_TOPIC=docs-updated
KYS_KAFKA_GROUP_ID=kys-prod
KYS_CORS_ORIGINS=https://internal-app.corp.com
```
