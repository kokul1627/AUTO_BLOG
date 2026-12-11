"""Visual Agent — generates hero image prompts, stock queries, and Mermaid diagrams."""

from pydantic import BaseModel, Field

from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class VisualRequest(BaseModel):
    """Input payload for the Visual Agent."""

    title: str = Field(..., min_length=3)
    full_markdown: str = Field(..., min_length=50)
    max_diagrams: int = Field(default=2, ge=1, le=4)
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class DiagramSuggestion(BaseModel):
    """A Mermaid diagram suggestion tied to a specific article section."""

    section_heading: str
    caption: str
    mermaid_code: str = Field(..., description="Valid Mermaid diagram syntax (e.g. flowchart TD or sequenceDiagram).")


class _VisualLLMOutput(BaseModel):
    """Internal LLM output schema."""

    hero_image_prompt: str = Field(..., description="Detailed prompt for an AI image generator.")
    hero_alt_text: str = Field(..., description="Accessible alt text for the hero image.")
    unsplash_search_queries: list[str] = Field(..., min_length=2, max_length=3)
    section_diagrams: list[DiagramSuggestion] = Field(default_factory=list)


class VisualReport(BaseModel):
    """Final structured output of the Visual Agent."""

    hero_image_prompt: str
    hero_alt_text: str
    unsplash_search_queries: list[str]
    section_diagrams: list[DiagramSuggestion]
    usage: LLMUsage


class VisualAgent(SkillRunner):
    """Creates visual asset prompts, alt text, and Mermaid diagrams via skills/visual/SKILL.md."""

    name = "visual_agent"

    async def run(self, request: VisualRequest) -> VisualReport:
        """Analyze the draft and suggest visual assets and diagrams."""
        user_prompt = (
            f"Article Title: {request.title}\n"
            f"Max Diagrams: {request.max_diagrams}\n\n"
            f"Article Draft:\n{request.full_markdown}"
        )

        parsed, usage = await self.run_skill(
            skill_name="visual",
            user_prompt=user_prompt,
            output_schema=_VisualLLMOutput,
            model=request.model,
        )

        return VisualReport(
            hero_image_prompt=parsed.hero_image_prompt,
            hero_alt_text=parsed.hero_alt_text,
            unsplash_search_queries=parsed.unsplash_search_queries,
            section_diagrams=parsed.section_diagrams[: request.max_diagrams],
            usage=usage,
        )
