"""Universal SkillRunner executing any SKILL.md with structured Pydantic validation."""

from typing import TypeVar

from pydantic import BaseModel

from autoblog.agents.base import BaseAgent
from autoblog.config.settings import get_settings
from autoblog.llm.client import LLMClient, LLMUsage
from autoblog.skills.loader import SkillLoader

try:
    from langsmith import traceable
except ImportError:  # pragma: no cover
    def traceable(*args, **kwargs):  # type: ignore[no-redef]
        def _decorator(fn):
            return fn
        return _decorator

TModel = TypeVar("TModel", bound=BaseModel)


class SkillRunner(BaseAgent):
    """Single generalized executor that runs any SKILL.md definition."""

    name = "skill_runner"

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        loader: SkillLoader | None = None,
    ) -> None:
        super().__init__(llm_client=llm_client)
        self.loader = loader or SkillLoader()

    @traceable(run_type="chain", name="skill_runner.run")
    async def run_skill(
        self,
        skill_name: str,
        user_prompt: str,
        output_schema: type[TModel],
        model: str | None = None,
        temperature: float | None = None,
        section: str | None = None,
        include_references: bool = True,
    ) -> tuple[TModel, LLMUsage]:
        """Load a SKILL.md on demand and execute it against a structured output schema."""
        skill = self.loader.load_skill(skill_name, include_references=include_references)
        settings = get_settings()

        resolved_model = model
        if not resolved_model:
            resolved_model = (
                settings.default_reasoning_model
                if skill.meta.model_tier == "reasoning"
                else settings.default_fast_model
            )

        resolved_temp = skill.meta.temperature if temperature is None else temperature
        system_prompt = skill.render_system_prompt(section=section)

        self.name = f"skill:{skill.meta.name}"
        return await self.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            output_schema=output_schema,
            model=resolved_model,
            temperature=resolved_temp,
        )
