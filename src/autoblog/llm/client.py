"""Unified async LLM client supporting local (Ollama) and cloud providers via LiteLLM."""

import asyncio
import os
from typing import Any

# Use LiteLLM's bundled cost map so server startup never stalls fetching GitHub
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

import litellm
from pydantic import BaseModel, Field
from tenacity import retry, stop_after_attempt, wait_exponential

try:
    from langsmith import traceable
except ImportError:  # pragma: no cover - optional fallback if langsmith not installed
    def traceable(*args, **kwargs):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn
        return _decorator

from autoblog.config.logging import get_logger
from autoblog.config.settings import Settings, get_settings

logger = get_logger(__name__)

# Keep LiteLLM logs quiet unless debugging
litellm.suppress_debug_info = True

_ollama_semaphore: asyncio.Semaphore | None = None


def _get_ollama_semaphore() -> asyncio.Semaphore:
    """Serialize local Ollama calls so parallel cloud fallbacks never stampede local hardware."""
    global _ollama_semaphore
    if _ollama_semaphore is None:
        _ollama_semaphore = asyncio.Semaphore(1)
    return _ollama_semaphore


class LLMUsage(BaseModel):
    """Token usage and estimated cost for a single LLM call."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0


class LLMResponse(BaseModel):
    """Standardized response returned by LLMClient."""

    content: str
    model: str
    usage: LLMUsage = Field(default_factory=LLMUsage)


class LLMClient:
    """Wrapper around LiteLLM with retries, provider routing, and cost tracking."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _normalize_model_name(self, model: str) -> str:
        """Add provider prefix if user passes a bare Gemini model name like 'gemini-3.5-flash'."""
        if model.startswith("gemini-") and "/" not in model:
            return f"gemini/{model}"
        return model

    def _resolve_provider_kwargs(self, model: str) -> dict[str, Any]:
        """Resolve API key or base URL based on the LiteLLM model prefix."""
        kwargs: dict[str, Any] = {}

        if model.startswith("ollama/"):
            kwargs["api_base"] = self.settings.ollama_base_url
        elif model.startswith("gemini/") and self.settings.gemini_api_key:
            kwargs["api_key"] = self.settings.gemini_api_key.get_secret_value()
        elif (model.startswith("openai/") or model.startswith("gpt-")) and self.settings.openai_api_key:
            kwargs["api_key"] = self.settings.openai_api_key.get_secret_value()
        elif (model.startswith("anthropic/") or model.startswith("claude-")) and self.settings.anthropic_api_key:
            kwargs["api_key"] = self.settings.anthropic_api_key.get_secret_value()

        return kwargs

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        reraise=True,
    )
    @traceable(run_type="llm", name="litellm.acompletion")
    async def _call_single_model(
        self,
        model: str,
        messages: list[dict[str, str]],
        temperature: float,
        max_tokens: int | None,
        response_format: type[BaseModel] | dict[str, Any] | None,
    ) -> LLMResponse:
        """Execute a single model call with retries."""
        provider_kwargs = self._resolve_provider_kwargs(model)

        is_ollama = model.startswith("ollama/")
        request_kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "timeout": 300.0 if is_ollama else 180.0,
            **provider_kwargs,
        }
        if max_tokens is not None:
            request_kwargs["max_tokens"] = max_tokens
        if response_format is not None:
            request_kwargs["response_format"] = response_format

        logger.info("Calling LLM model=%s", model)
        if is_ollama:
            async with _get_ollama_semaphore():
                response = await litellm.acompletion(**request_kwargs)
        else:
            response = await litellm.acompletion(**request_kwargs)

        content = response.choices[0].message.content or ""
        usage_obj = getattr(response, "usage", None)

        prompt_tokens = getattr(usage_obj, "prompt_tokens", 0) or 0
        completion_tokens = getattr(usage_obj, "completion_tokens", 0) or 0
        total_tokens = getattr(usage_obj, "total_tokens", 0) or (prompt_tokens + completion_tokens)

        cost = 0.0
        if not model.startswith("ollama/"):
            try:
                cost = float(litellm.completion_cost(completion_response=response))
            except Exception:
                cost = 0.0

        usage = LLMUsage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            estimated_cost_usd=round(cost, 6),
        )
        logger.info(
            "LLM complete model=%s tokens=%d cost=$%.6f",
            model,
            usage.total_tokens,
            usage.estimated_cost_usd,
        )
        return LLMResponse(content=content, model=model, usage=usage)

    async def generate(
        self,
        messages: list[dict[str, str]],
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int | None = None,
        response_format: type[BaseModel] | dict[str, Any] | None = None,
    ) -> LLMResponse:
        """Send an async chat completion request with automatic fallback models on transient failures."""
        primary_model = self._normalize_model_name(model or self.settings.default_fast_model)
        candidates = [primary_model] + [
            m for m in self.settings.fallback_models if m != primary_model
        ]

        last_exc: Exception | None = None
        for idx, candidate in enumerate(candidates):
            try:
                return await self._call_single_model(
                    model=candidate,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    response_format=response_format,
                )
            except (litellm.ServiceUnavailableError, litellm.RateLimitError, litellm.APIConnectionError) as exc:
                last_exc = exc
                if idx < len(candidates) - 1:
                    logger.warning(
                        "Model %s failed (%s); falling back to %s",
                        candidate,
                        type(exc).__name__,
                        candidates[idx + 1],
                    )
                    continue
                raise

        assert last_exc is not None
        raise last_exc
