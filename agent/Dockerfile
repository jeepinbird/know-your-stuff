FROM python:3.13-slim

# Install system packages needed for shell commands in the sandbox
RUN apt-get update && apt-get install -y --no-install-recommends \
    grep findutils coreutils gawk sed diffutils tree \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install uv for fast dependency management
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Create non-root user before installing deps
RUN useradd --create-home --shell /bin/bash agent

COPY pyproject.toml uv.lock ./
RUN uv sync --no-dev --frozen

COPY src/ ./src/

RUN chown -R agent:agent /app
USER agent

EXPOSE 8000
CMD ["uv", "run", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
