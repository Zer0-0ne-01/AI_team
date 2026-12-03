"""Environment-backed application configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime configuration populated from environment variables."""

    github_token: str | None = None
    llm_provider: str = "stub"
    llm_api_key: str | None = None
    llm_model: str = ""
    llm_base_url: str | None = None
    llm_timeout: float = 60.0
    search_provider: str = "none"
    tavily_api_key: str | None = None

    @classmethod
    def from_env(cls, *, load_file: bool = False) -> Settings:
        """Create settings from the process environment (optionally loading .env)."""
        if load_file:
            load_dotenv()
        return cls(
            github_token=os.getenv("GITHUB_TOKEN") or None,
            llm_provider=os.getenv("LLM_PROVIDER", "stub").lower(),
            llm_api_key=os.getenv("LLM_API_KEY") or None,
            llm_model=os.getenv("LLM_MODEL", ""),
            llm_base_url=os.getenv("LLM_BASE_URL") or None,
            llm_timeout=float(os.getenv("LLM_TIMEOUT", "60")),
            search_provider=os.getenv("SEARCH_PROVIDER", "none").lower(),
            tavily_api_key=os.getenv("TAVILY_API_KEY") or None,
        )
