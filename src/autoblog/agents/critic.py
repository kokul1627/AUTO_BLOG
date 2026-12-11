"""Critic Agent — reviews draft quality, narrative flow, tone, and cross-section coherence."""

from typing import Literal

from pydantic import BaseModel, Field

from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class CriticRequest(BaseModel):
    """Input payload for the Critic Agent."""

    title: str = Field(..., min_length=3)
    thesis: str
    reader_persona: str
    tone: str = Field(default="practical, authoritative, and engineering-focused")
    full_markdown: str = Field(..., min_length=50)
    min_score: int = Field(default=7, ge=1, le=10, description="Minimum score (1-10) to pass review.")
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class EditorialIssue(BaseModel):
    """A specific quality or coherence issue found in the draft."""

    section: str = Field(..., description="Section heading or 'Overall'.")
    severity: Literal["major", "minor"]
    issue: str
    recommendation: str


class _CriticLLMOutput(BaseModel):
    """Internal LLM output schema."""

    overall_score: int = Field(..., ge=1, le=10)
    strengths: list[str] = Field(..., min_length=1)
    issues: list[EditorialIssue] = Field(default_factory=list)
    revision_instructions: str = Field(
        ...,
        description="Concise instructions for revising the draft, or 'Ready for SEO/publication.' if strong.",
    )


class CriticReport(BaseModel):
    """Final structured output of the Critic Agent."""

    overall_score: int
    passed: bool
    strengths: list[str]
    issues: list[EditorialIssue]
    revision_instructions: str
    usage: LLMUsage


class CriticAgent(SkillRunner):
    """Evaluates editorial quality, coherence, and reader fit via skills/critic/SKILL.md."""

    name = "critic_agent"

    async def run(self, request: CriticRequest) -> CriticReport:
        """Review the full draft and return structured editorial feedback."""
        user_prompt = (
            f"Title: {request.title}\n"
            f"Thesis: {request.thesis}\n"
            f"Reader Persona: {request.reader_persona}\n"
            f"Desired Tone: {request.tone}\n\n"
            f"Article Draft:\n{request.full_markdown}"
        )

        parsed, usage = await self.run_skill(
            skill_name="critic",
            user_prompt=user_prompt,
            output_schema=_CriticLLMOutput,
            model=request.model,
        )

        has_major = any(i.severity == "major" for i in parsed.issues)
        passed = parsed.overall_score >= request.min_score and not has_major

        return CriticReport(
            overall_score=parsed.overall_score,
            passed=passed,
            strengths=parsed.strengths,
            issues=parsed.issues,
            revision_instructions=parsed.revision_instructions,
            usage=usage,
        )
