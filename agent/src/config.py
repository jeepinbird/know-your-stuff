"""Agent service configuration via environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Server
    host: str = "0.0.0.0"
    port: int = 8000
    log_level: str = "info"

    # LLM
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_timeout_sec: float = 120.0

    # Models
    default_model: str = "gpt-4o"
    router_model: str = "gpt-4o-mini"
    router_model_trivial: str = "gpt-4o-mini"
    router_model_simple: str = "gpt-4o-mini"
    router_model_moderate: str = "gpt-4o"
    router_model_complex: str = "gpt-4o"

    # Sandbox
    knowledge_path: str = "/data/knowledge"
    command_timeout_sec: int = 30
    max_output_bytes: int = 50_000

    model_config = {"env_prefix": "KYS_AGENT_"}


settings = Settings()
