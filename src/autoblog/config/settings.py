"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
import os
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized configuration for AutoBlog AI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # App
    app_name: str = "AutoBlog AI"
    app_env: Literal["development", "production", "test"] = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite:///./autoblog.db"

    # Local LLM (Ollama)
    ollama_base_url: str = "http://localhost:11434"

    # Cloud LLM Providers
    gemini_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None

    # Default Model Routing (LiteLLM format)
    default_fast_model: str = "gemini/gemini-3.5-flash"
    default_reasoning_model: str = "gemini/gemini-3.5-flash"
    default_local_model: str = "ollama/llama3.2:3b"
    fallback_models: list[str] = ["ollama/llama3.2:3b"]

    # Research & Search
    tavily_api_key: SecretStr | None = None
    serper_api_key: SecretStr | None = None

    # Visuals
    unsplash_access_key: SecretStr | None = None

    # Publishing Platforms
    devto_api_key: SecretStr | None = None
    hashnode_api_key: SecretStr | None = None
    ghost_api_url: str | None = None
    ghost_admin_api_key: SecretStr | None = None
    wordpress_url: str | None = None
    wordpress_app_password: SecretStr | None = None

    # Observability (LangSmith) — auto-enabled whenever LANGSMITH_API_KEY is set unless LANGSMITH_TRACING=false
    langsmith_tracing: bool | None = None
    langsmith_api_key: SecretStr | None = None
    langsmith_project: str = "autoblog-ai"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    def _is_langsmith_active(self) -> bool:
        key = self.langsmith_api_key.get_secret_value() if self.langsmith_api_key else ""
        if not key:
            return False
        return True if self.langsmith_tracing is None else self.langsmith_tracing

    def configure_langsmith(self) -> bool:
        """Sync LangSmith settings to environment variables expected by LangGraph/LangSmith."""
        if self._is_langsmith_active():
            assert self.langsmith_api_key is not None
            os.environ["LANGSMITH_TRACING"] = "true"
            os.environ["LANGCHAIN_TRACING_V2"] = "true"
            os.environ["LANGSMITH_API_KEY"] = self.langsmith_api_key.get_secret_value()
            os.environ["LANGSMITH_PROJECT"] = self.langsmith_project
            os.environ["LANGSMITH_ENDPOINT"] = self.langsmith_endpoint
            return True
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        return False

    def configured_providers(self) -> dict[str, bool]:
        """Return availability status of external providers without exposing secrets."""
        return {
            "ollama": bool(self.ollama_base_url),
            "gemini": bool(self.gemini_api_key and self.gemini_api_key.get_secret_value()),
            "openai": bool(self.openai_api_key and self.openai_api_key.get_secret_value()),
            "anthropic": bool(self.anthropic_api_key and self.anthropic_api_key.get_secret_value()),
            "tavily": bool(self.tavily_api_key and self.tavily_api_key.get_secret_value()),
            "serper": bool(self.serper_api_key and self.serper_api_key.get_secret_value()),
            "langsmith": self._is_langsmith_active(),
        }


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
