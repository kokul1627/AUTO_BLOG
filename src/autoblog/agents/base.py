"""Base agent class with structured output parsing and token accumulation."""

import json
import re
from typing import Any, Literal, TypeVar, Union, get_args, get_origin

from pydantic import BaseModel

from autoblog.config.logging import get_logger
from autoblog.llm.client import LLMClient, LLMUsage

logger = get_logger(__name__)

TModel = TypeVar("TModel", bound=BaseModel)


def _extract_json_text(raw: str) -> str:
    """Strip optional markdown code fences around JSON responses."""
    cleaned = raw.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if fence_match:
        return fence_match.group(1).strip()
    return cleaned


def accumulate_usage(usages: list[LLMUsage]) -> LLMUsage:
    """Sum token counts and costs across multiple LLM calls in one agent run."""
    return LLMUsage(
        prompt_tokens=sum(u.prompt_tokens for u in usages),
        completion_tokens=sum(u.completion_tokens for u in usages),
        total_tokens=sum(u.total_tokens for u in usages),
        estimated_cost_usd=round(sum(u.estimated_cost_usd for u in usages), 6),
    )


def _example_value(annotation: Any) -> Any:
    """Build a concrete placeholder value for a Pydantic field annotation."""
    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Union:
        non_none = [a for a in args if a is not type(None)]
        return _example_value(non_none[0]) if non_none else None
    if origin is Literal:
        return args[0] if args else "value"
    if origin is list:
        item_type = args[0] if args else str
        return [_example_value(item_type)]
    if origin is dict:
        return {"key": "value"}
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return _build_example_dict(annotation)
    if annotation is int:
        return 0
    if annotation is float:
        return 0.0
    if annotation is bool:
        return True
    return "<string>"


def _build_example_dict(schema: type[BaseModel]) -> dict[str, Any]:
    """Build a concrete JSON data template (no JSON Schema keywords)."""
    return {name: _example_value(field.annotation) for name, field in schema.model_fields.items()}


def _describe_fields(schema: type[BaseModel]) -> str:
    """Render a concise field-by-field guide."""
    lines: list[str] = []
    for name, field in schema.model_fields.items():
        desc = f" — {field.description}" if field.description else ""
        lines.append(f'- "{name}"{desc}')
    return "\n".join(lines)


def _coerce_dict_for_schema(data: Any, schema: type[BaseModel]) -> Any:
    """Coerce minor small-LLM type mismatches (e.g. dict/list returned for a str field)."""
    if not isinstance(data, dict):
        return data
    coerced = dict(data)
    for name, field in schema.model_fields.items():
        if name not in coerced:
            continue
        val = coerced[name]
        if field.annotation is str and isinstance(val, dict):
            coerced[name] = " — ".join(f"{k}: {v}" for k, v in val.items())
        elif field.annotation is str and isinstance(val, list):
            coerced[name] = "; ".join(str(v) for v in val)
    return coerced


class BaseAgent:
    """Shared foundation for all specialized AutoBlog AI editorial agents."""

    name: str = "base_agent"

    def __init__(self, llm_client: LLMClient | None = None) -> None:
        self.llm = llm_client or LLMClient()

    async def generate_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: type[TModel],
        model: str | None = None,
        temperature: float = 0.2,
    ) -> tuple[TModel, LLMUsage]:
        """Call the LLM and parse/validate the response into a Pydantic model (with 1 repair retry)."""
        field_guide = _describe_fields(output_schema)
        example_json = json.dumps(_build_example_dict(output_schema), indent=2)
        engineered_system = (
            f"{system_prompt}\n\n"
            "CRITICAL OUTPUT RULES:\n"
            "- Return ONLY a valid JSON object matching the exact keys and types in the template below.\n"
            "- Replace all placeholder values with real content.\n"
            "- Field descriptions:\n"
            f"{field_guide}\n\n"
            f"Required JSON format:\n{example_json}"
        )

        messages = [
            {"role": "system", "content": engineered_system},
            {"role": "user", "content": user_prompt},
        ]
        usages: list[LLMUsage] = []

        for attempt in range(2):
            response = await self.llm.generate(
                messages=messages,
                model=model,
                temperature=temperature,
                response_format={"type": "json_object"},
            )
            usages.append(response.usage)
            raw_json = _extract_json_text(response.content)

            try:
                loaded = _coerce_dict_for_schema(json.loads(raw_json), output_schema)
                parsed = output_schema.model_validate(loaded)
                return parsed, accumulate_usage(usages)
            except Exception as exc:
                if attempt == 0:
                    logger.warning("%s invalid JSON on attempt 1, retrying repair: %s", self.name, exc)
                    messages.append({"role": "assistant", "content": raw_json})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your JSON failed validation:\n{exc}\n\n"
                                "Return ONLY the corrected JSON data object with the required keys (NOT a schema)."
                            ),
                        }
                    )
                    continue
                logger.error("%s failed to parse structured output: %s", self.name, raw_json[:400])
                raise ValueError(
                    f"{self.name} returned invalid JSON for {output_schema.__name__}: {exc}"
                ) from exc

        raise RuntimeError("Unreachable")
