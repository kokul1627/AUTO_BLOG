"""Source Validator Agent — evaluates credibility, relevance, and quality of research sources."""

from typing import Literal

from pydantic import BaseModel, Field

from autoblog.agents.researcher import SourceItem
from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class SourceValidationRequest(BaseModel):
    """Input payload for the Source Validator Agent."""

    topic: str = Field(..., min_length=3)
    target_audience: str = Field(default="software developers and AI builders")
    sources: list[SourceItem] = Field(..., min_length=1)
    min_score: int = Field(default=6, ge=1, le=10, description="Minimum score (1-10) to approve a source.")
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class ValidatedSource(BaseModel):
    """Evaluation result for a single source."""

    id: str
    title: str
    url: str
    credibility_score: int = Field(..., ge=1, le=10)
    relevance_score: int = Field(..., ge=1, le=10)
    tier: Literal["primary", "supporting", "reject"]
    rationale: str


class _ValidationLLMOutput(BaseModel):
    """Internal LLM output schema."""

    evaluations: list[ValidatedSource]
    overall_evidence_quality: Literal["strong", "moderate", "weak"]
    summary: str


class SourceValidationReport(BaseModel):
    """Final structured output of the Source Validator Agent."""

    topic: str
    approved_sources: list[ValidatedSource]
    rejected_sources: list[ValidatedSource]
    overall_evidence_quality: Literal["strong", "moderate", "weak"]
    summary: str
    usage: LLMUsage


class SourceValidatorAgent(SkillRunner):
    """Scores and filters research sources via skills/source-validator/SKILL.md."""

    name = "source_validator_agent"

    async def run(self, request: SourceValidationRequest) -> SourceValidationReport:
        """Evaluate each source for credibility and relevance."""
        source_blocks = "\n\n".join(
            f"[{s.id}] Title: {s.title}\nURL: {s.url}\nExcerpt: {s.snippet[:500]}"
            for s in request.sources
        )
        user_prompt = (
            f"Topic: {request.topic}\n"
            f"Target Audience: {request.target_audience}\n\n"
            f"Sources to Evaluate:\n{source_blocks}"
        )

        parsed, usage = await self.run_skill(
            skill_name="source-validator",
            user_prompt=user_prompt,
            output_schema=_ValidationLLMOutput,
            model=request.model,
        )

        approved: list[ValidatedSource] = []
        rejected: list[ValidatedSource] = []
        for item in parsed.evaluations:
            avg_score = (item.credibility_score + item.relevance_score) / 2
            if item.tier == "reject" or avg_score < request.min_score:
                rejected.append(item)
            else:
                approved.append(item)

        return SourceValidationReport(
            topic=request.topic,
            approved_sources=approved,
            rejected_sources=rejected,
            overall_evidence_quality=parsed.overall_evidence_quality,
            summary=parsed.summary,
            usage=usage,
        )
