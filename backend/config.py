from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    provider: str = Field(default="open_data", description="Entity-data provider: open_data | sayari")
    provider_client_id: str = Field(default="", description="OAuth client_id for providers that need one")
    provider_client_secret: str = Field(default="", description="OAuth client_secret for providers that need one")

    gleif_api_base: str = Field(default="https://api.gleif.org/api/v1")
    max_screened_connections: int = Field(
        default=10, description="Max related entities screened against OpenSanctions per source entity",
    )

    opensanctions_api_key: str = Field(default="", description="OpenSanctions API key (optional)")

    openrouter_api_key: str = Field(default="", description="OpenRouter API key")
    openrouter_model: str = Field(
        default="anthropic/claude-haiku-5.5",
        description="Primary OpenRouter model (paid tier, $0.10/$0.50 per M tokens)",
    )
    openrouter_fallback_model: str = Field(
        default="nvidia/nemotron-3.5-lightning:free",
        description="Fallback model (free tier)",
    )
    openrouter_structured_output: bool = Field(
        default=True,
        description="Use JSON schema enforcement when supported",
    )
    openrouter_max_price_prompt: float = Field(
        default=1.0,
        description="Max $/M input tokens",
    )
    openrouter_max_price_completion: float = Field(
        default=5.0,
        description="Max $/M output tokens",
    )

    db_path: Path = Field(default=Path("data/cache.db"))
    cache_ttl_days: int = Field(default=7)

    concurrency_limit: int = Field(default=3, description="Max concurrent provider API calls")
    llm_concurrency: int = Field(default=2, description="Max concurrent LLM calls")
    max_retries: int = Field(default=3)
    retry_base_delay: float = Field(default=1.0, description="Exponential backoff base (seconds)")

    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8000)

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
