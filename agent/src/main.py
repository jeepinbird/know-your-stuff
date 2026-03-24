"""FastAPI entry point for the knowledge search agent service."""

import logging

from fastapi import FastAPI

from .agent.loop import run_agent
from .config import settings
from .schemas import HealthResponse, QueryRequest, QueryResponse

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)

app = FastAPI(
    title="Know Your Stuff Agent",
    version="0.1.0",
    description="LLM agent that searches markdown knowledge bases using shell commands",
)


@app.post("/query", response_model=QueryResponse)
async def query(req: QueryRequest) -> QueryResponse:
    """Answer a question by searching the knowledge base."""
    return await run_agent(req)


@app.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Health check endpoint."""
    return HealthResponse(status="ok")
