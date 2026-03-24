# Architecture

This document covers the system design, data flow, component responsibilities, security model, and scaling behavior of Know Your Stuff.

## Design Philosophy

Traditional RAG systems split documents into chunks, generate embeddings, store them in a vector database, and retrieve the most similar chunks at query time. This works but introduces complexity: embedding models, vector storage, chunk-size tuning, and re-indexing pipelines.

Know Your Stuff takes a different approach: **let the LLM search for what it needs.** An LLM agent runs standard Unix commands (`grep`, `find`, `cat`) against the raw markdown files. The agent decides what to look for, reads the results, refines its search, and synthesizes an answer. This is how a human developer would search through documentation — and it turns out LLMs are good at it too.

**Advantages over traditional RAG:**
- No embedding pipeline to maintain
- No vector database to operate
- No chunk-size tuning — the agent reads as much or as little as it needs
- Updates are instant — just `git pull`, no re-indexing
- Fully deterministic retrieval — grep doesn't hallucinate matches
- Works with any file format grep can read

**Tradeoffs:**
- Higher per-query LLM token usage (multiple tool calls vs. single retrieval)
- Slower for very large knowledge bases (thousands of files)
- Search quality depends on the LLM's ability to formulate good search queries

## System Components

### Go API Service (`api/`)

The Go service is the public-facing entry point. It handles:

- **HTTP routing** — Go 1.22+ `http.ServeMux` with method-based routing
- **Authentication** — API key validation via `Authorization: Bearer <key>` or `X-API-Key` header
- **Rate limiting** — configurable token-bucket limiter (future)
- **Request logging** — structured JSON logs via `log/slog`
- **Panic recovery** — catches panics and returns 500
- **CORS** — configurable allowed origins
- **Health checks** — `/healthz` (liveness) and `/readyz` (readiness, checks agent + knowledge dir)
- **Query proxying** — forwards queries to the Python agent, returns the response

The Go service does not interact with the knowledge base or the LLM directly. It is a thin proxy that adds authentication, observability, and reliability around the Python agent.

**Why Go for this layer?** Fast startup, low memory, single static binary, excellent HTTP stdlib. The proxy logic is straightforward and benefits from Go's concurrency model for handling many simultaneous requests.

### Python Agent Service (`agent/`)

The Python service contains the intelligence. Its components:

#### Agentic Loop (`agent/loop.py`)

The core cycle:

```
1. Receive question
2. Route question → determine complexity, model, step budget
3. Build system prompt with search strategy instructions
4. Send question + system prompt to LLM
5. LLM responds with either:
   a. A text answer → done, return it
   b. Tool calls (bash/bash_batch) → execute them, feed results back, go to step 4
6. If approaching step budget, force text-only response
7. Extract answer, source references, and tool call log
8. Return structured response
```

The loop continues until the LLM produces a text answer (no tool calls) or the step budget is exhausted.

#### Complexity Router (`agent/router.py`)

Before running the main agent, a lightweight classification step determines how much effort the question needs:

| Complexity | Max Steps | Model | Example |
|-----------|-----------|-------|---------|
| trivial | 4 | gpt-4o-mini | "Hi" / "Thanks" |
| simple | 8 | gpt-4o-mini | "What is X?" (single concept) |
| moderate | 15 | gpt-4o | "Compare X and Y" / "How do I configure Z?" |
| complex | 25 | gpt-4o | "Explain the architecture" / "Debug this issue" |

The router uses a cheap, fast model (e.g., `gpt-4o-mini`) with structured output to classify the question. If routing fails, it falls back to moderate defaults.

#### Step Budget Policy (`agent/policy.py`)

Prevents runaway tool loops. The last 2 steps of the budget are reserved for generating the final text answer — the LLM is called without tools available, forcing it to synthesize what it found.

#### Shell Sandbox (`tools/sandbox.py`)

The security-critical component. See [Security Model](#security-model) below.

#### Tool Registry (`tools/registry.py`)

Defines two tools in OpenAI function-calling format:

- **`bash`** — execute a single command
- **`bash_batch`** — execute up to 10 commands in one call (preferred for efficiency)

The system prompt instructs the agent to prefer `bash_batch` to minimize round-trips.

#### System Prompt (`prompts/system.py`)

The prompt teaches the agent how to search effectively:

- Always use `bash_batch` over sequential calls
- Use `grep -rl` (file paths) over `grep -r` (content dumps)
- Always pipe through `head -N` to limit output
- Combine search and read in a single batch
- Cite source file paths in the answer
- Never fabricate information — only report what was found

**Why Python for this layer?** The `openai` Python library is the most mature client for the OpenAI chat completions API. The agentic loop involves complex async coordination between LLM calls and subprocess execution that maps naturally to Python's `asyncio`.

### Knowledge Base Volume

The knowledge base is a Git repo full of markdown (and optionally YAML, JSON, or text) files, cloned into `/data/knowledge` inside each pod. It is:

- **Cloned once** by the init container at pod startup
- **Updated periodically** by the sync sidecar
- **Mounted read-only** in the API and agent containers
- **Stored on `emptyDir`** — ephemeral per-pod storage, no persistent volume needed

### Sync Sidecar

Keeps the knowledge base current. Three strategies, selectable via `KYS_SYNC_MODE`:

| Mode | How it works | Best for |
|------|-------------|----------|
| `poll` | Runs `git fetch && git reset --hard` on a timer | Simple setups, personal projects |
| `webhook` | `POST /api/sync/webhook` triggers a pull when GitHub sends a push event | GitHub-integrated workflows |
| `kafka` | Consumes messages from a Kafka topic, pulls on each message | Enterprise environments with event buses |

All three call the same underlying `git fetch + reset` logic. The sync runs in a separate container so it can write to the volume while the API and agent containers have read-only access.

## Data Flow

### Query Lifecycle

```
Client                  Go API                 Python Agent              LLM Provider
  │                       │                        │                         │
  │  POST /api/query      │                        │                         │
  │──────────────────────→│                        │                         │
  │                       │  POST /query           │                         │
  │                       │───────────────────────→│                         │
  │                       │                        │  Route question          │
  │                       │                        │────────────────────────→│
  │                       │                        │  {complexity, model}    │
  │                       │                        │←────────────────────────│
  │                       │                        │                         │
  │                       │                        │  Chat completion        │
  │                       │                        │  (with tools)           │
  │                       │                        │────────────────────────→│
  │                       │                        │  tool_calls: [bash...]  │
  │                       │                        │←────────────────────────│
  │                       │                        │                         │
  │                       │                        │  Execute in sandbox     │
  │                       │                        │  grep/find/cat          │
  │                       │                        │  ──→ /data/knowledge    │
  │                       │                        │                         │
  │                       │                        │  Feed results back      │
  │                       │                        │────────────────────────→│
  │                       │                        │  (may repeat N times)   │
  │                       │                        │←────────────────────────│
  │                       │                        │                         │
  │                       │                        │  Final text answer      │
  │                       │                        │←────────────────────────│
  │                       │  QueryResponse         │                         │
  │                       │←───────────────────────│                         │
  │  JSON response        │                        │                         │
  │←──────────────────────│                        │                         │
```

### Sync Lifecycle

```
GitHub (push)  ──→  Webhook / Kafka / Timer  ──→  Sync sidecar  ──→  git fetch + reset
                                                                          │
                                                                          ▼
                                                                  /data/knowledge updated
                                                                  (shared emptyDir volume)
```

## Security Model

### Shell Sandbox — Defense in Depth

The sandbox validates every command before execution through multiple layers:

**Layer 1: Command Allowlist**

Only these commands are permitted: `grep`, `egrep`, `fgrep`, `find`, `ls`, `tree`, `cat`, `head`, `tail`, `wc`, `sort`, `uniq`, `cut`, `awk`, `sed`, `tr`, `column`, `echo`, `printf`, `test`, `basename`, `dirname`, `realpath`, `file`, `stat`, `du`, `diff`, `comm`, `xargs`, `tee`, `md5sum`, `sha256sum`.

Everything else is rejected before the command string reaches a shell.

**Layer 2: Pattern Blocklist**

Regex patterns detect and block:
- Command substitution: `$(...)` and backticks
- Shell keywords: `eval`, `exec`, `source`
- Nested shells: `bash`, `sh`, `zsh`
- Environment manipulation: `env`
- Write redirection: `> file` (but allows `2>/dev/null`)
- Interpreters: `python`, `node`, `perl`, `ruby`
- Network tools: `curl`, `wget`, `git`, `ssh`, `nc`
- Destructive commands: `rm`, `mv`, `cp`, `mkdir`, `chmod`, `chown`, `kill`, `dd`
- Privilege escalation: `sudo`

**Layer 3: Path Validation**

All absolute paths in the command are resolved and checked against the knowledge base directory. Relative `../` traversal is blocked outright. Safe system paths (`/dev/null`, `/dev/stdin`, etc.) are explicitly allowed.

**Layer 4: Execution Environment**

The subprocess runs with:
- Minimal `PATH` (`/usr/bin:/bin:/usr/local/bin`)
- `HOME=/tmp`
- No access to environment variables from the parent process
- 30-second timeout (killed on expiry)
- 50KB output cap (truncated beyond that)

**Layer 5: Volume Mount**

In Docker and Kubernetes, the knowledge base volume is mounted **read-only** in the agent container. Even if a write command somehow passed validation, the filesystem would reject it.

### API Authentication

Requests to `/api/query` require an API key via `Authorization: Bearer <key>` or `X-API-Key` header. Health endpoints (`/healthz`, `/readyz`) are unauthenticated for probe compatibility.

When no API keys are configured (`KYS_API_KEYS` empty), authentication is disabled — suitable for local development only.

### Network Isolation (Kubernetes)

The Python agent's port (8000) is never exposed outside the pod. It communicates with the Go API over `localhost` within the same pod. Only the Go API's port (8080) is exposed via the Kubernetes Service.

## Scaling

### Why This Architecture Scales

The bottleneck in this system is **LLM API latency**, not local computation. A single query takes 2–15 seconds, almost entirely spent waiting for LLM responses. The local grep/find/cat commands execute in milliseconds. This means:

- Each pod can handle ~5-15 concurrent queries (limited by outbound HTTP connections to the LLM)
- Adding more pods linearly increases throughput
- The knowledge base (markdown files) is typically <100MB — trivial to clone and store per pod

### Horizontal Pod Autoscaler

The included HPA configuration scales from 2 to 20 replicas based on CPU utilization (70% target). In practice, CPU is a reasonable proxy because the Python agent consumes CPU during JSON parsing and subprocess management while waiting for LLM responses.

For more precise scaling, you could add custom metrics (e.g., concurrent in-flight queries) via the Kubernetes metrics API.

### Pod Topology

Each pod is self-contained: it has its own copy of the knowledge base, its own agent, and its own API. There is no shared state between pods. This makes scaling simple — the load balancer distributes requests across pods, and each pod handles requests independently.

The `emptyDir` volume means each pod clones the repo independently. For a 50MB knowledge base with 20 pods, that's 1GB total — negligible.

### Pod Disruption Budget

The PDB ensures at least 1 pod remains available during voluntary disruptions (node drains, rolling updates). Combined with the rolling update strategy (`maxSurge: 1, maxUnavailable: 0`), this provides zero-downtime deployments.
