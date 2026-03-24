"""OpenAI-compatible LLM client wrapper."""

from openai import AsyncOpenAI

from ..config import settings


def get_client() -> AsyncOpenAI:
    """Create an OpenAI-compatible async client.

    Works with OpenAI, Azure OpenAI, Ollama, vLLM, or any
    provider that implements the OpenAI chat completions API.
    """
    return AsyncOpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_sec,
    )
