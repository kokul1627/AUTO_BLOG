"""Outline Agent — structures a ContentPlan into a source-mapped H2/H3 article outline."""

from pydantic import BaseModel, Field

from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class OutlineRequest(BaseModel):
    """Input payload for the Outline Agent."""

    working_title: str = Field(..., min_length=3)
    angle: str
    thesis: str
    reader_persona: str
    tone: str = Field(default="practical, authoritative, and engineering-focused")
    target_word_count: int = Field(default=1500, ge=500, le=5000)
    key_takeaways: list[str] = Field(..., min_length=1)
    guardrails: list[str] = Field(default_factory=list)
    key_findings: list[str] = Field(
        default_factory=list,
        description="Grounded findings with [S#] citations so sections can be mapped to sources.",
    )
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class OutlineSection(BaseModel):
    """A single H2 section in the article outline."""

    section_id: str = Field(..., description="Stable ID like sec_1, sec_2.")
    heading: str
    subheadings: list[str] = Field(default_factory=list, description="Optional H3 subheadings.")
    key_points: list[str] = Field(..., min_length=1)
    assigned_sources: list[str] = Field(
        default_factory=list,
        description="Source IDs (e.g. ['S1', 'S3']) that ground this section.",
    )
    target_words: int = Field(..., ge=100, le=1500)


class _OutlineLLMOutput(BaseModel):
    """Internal LLM output schema."""

    title: str
    introduction_hook: str
    sections: list[OutlineSection] = Field(..., min_length=3, max_length=8)
    conclusion_cta: str


class ArticleOutline(BaseModel):
    """Final structured output of the Outline Agent (reviewed at Human Checkpoint #1)."""

    title: str
    introduction_hook: str
    sections: list[OutlineSection]
    conclusion_cta: str
    total_target_words: int
    usage: LLMUsage


class OutlineAgent(SkillRunner):
    """Builds a structured, word-budgeted, source-mapped blog outline via skills/outline/SKILL.md."""

    name = "outline_agent"

    async def run(self, request: OutlineRequest) -> ArticleOutline:
        """Generate an ArticleOutline from the ContentPlan and grounded findings."""
        takeaways_text = "\n".join(f"- {t}" for t in request.key_takeaways)
        guardrails_text = "\n".join(f"- {g}" for g in request.guardrails) or "None"
        findings_text = "\n".join(f"- {f}" for f in request.key_findings) or "None"

        user_prompt = (
            f"Working Title: {request.working_title}\n"
            f"Angle: {request.angle}\n"
            f"Thesis: {request.thesis}\n"
            f"Reader Persona: {request.reader_persona}\n"
            f"Tone: {request.tone}\n"
            f"Total Target Word Count: {request.target_word_count}\n\n"
            f"Key Takeaways:\n{takeaways_text}\n\n"
            f"Grounded Findings:\n{findings_text}\n\n"
            f"Guardrails:\n{guardrails_text}"
        )

        parsed, usage = await self.run_skill(
            skill_name="outline",
            user_prompt=user_prompt,
            output_schema=_OutlineLLMOutput,
            model=request.model,
        )

        total_words = sum(sec.target_words for sec in parsed.sections)
        return ArticleOutline(
            title=parsed.title,
            introduction_hook=parsed.introduction_hook,
            sections=parsed.sections,
            conclusion_cta=parsed.conclusion_cta,
            total_target_words=total_words,
            usage=usage,
        )
