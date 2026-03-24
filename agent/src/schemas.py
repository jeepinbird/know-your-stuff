"""Request/response schemas for the agent API."""

from pydantic import BaseModel, Field


class SourceRef(BaseModel):
    path: str
    lines: str | None = None
    snippet: str | None = None


class PriorTurn(BaseModel):
    question: str
    answer: str
    sources: list[SourceRef] = []


class QueryRequest(BaseModel):
    question: str
    model: str | None = None
    max_steps: int | None = None
    knowledge_path: str | None = None
    prior_turns: list[PriorTurn] = []


class ToolCallRecord(BaseModel):
    tool: str
    input: str
    output: str = Field(default="", max_length=5000)
    duration_ms: int = 0


class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0


class QueryResponse(BaseModel):
    answer: str
    sources: list[SourceRef] = []
    tool_calls: list[ToolCallRecord] = []
    model: str = ""
    duration_ms: int = 0
    token_usage: TokenUsage = TokenUsage()


class HealthResponse(BaseModel):
    status: str = "ok"
