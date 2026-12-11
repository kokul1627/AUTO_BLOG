"""Planner Agent — defines editorial angle, thesis, tone, and guardrails before outlining."""

from pydantic import BaseModel, Field

from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class PlannerRequest(BaseModel):
    """Input payload for the Planner Agent (trimmed to only what strategy needs)."""

    topic: str = Field(..., min_length=3)
    target_audience: str = Field(default="software developers and AI builders")
    tone: str = Field(default="practical, authoritative, and engineering-focused")
    target_word_count: int = Field(default=1500, ge=500, le=5000)
    key_findings: list[str] = Field(..., min_length=1)
    knowledge_gaps: list[str] = Field(default_factory=list)
    approved_source_titles: list[str] = Field(
        default_factory=list,
        description="Compact list of approved source IDs/titles (no full snippets needed).",
    )
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class _PlannerLLMOutput(BaseModel):
    """Internal LLM output schema."""

    working_title: str
    angle: str = Field(..., description="Unique editorial hook that makes this post stand out.")
    thesis: str = Field(..., description="Core 1-2 sentence argument the article will prove.")
    reader_persona: str = Field(..., description="Who the reader is and what problem they want solved.")
    key_takeaways: list[str] = Field(..., min_length=3, max_length=6)
    guardrails: list[str] = Field(
        default_factory=list,
        description="Topics/claims to avoid or explicitly caveat based on knowledge gaps.",
    )


class ContentPlan(BaseModel):
    """Final structured output of the Planner Agent."""

    topic: str
    working_title: str
    angle: str
    thesis: str
    reader_persona: str
    tone: str
    target_word_count: int
    key_takeaways: list[str]
    guardrails: list[str]
    usage: LLMUsage


class PlannerAgent(SkillRunner):
    """Transforms validated research findings into a focused editorial strategy via skills/planner/SKILL.md."""

    name = "planner_agent"

    async def run(self, request: PlannerRequest) -> ContentPlan:
        """Generate an editorial ContentPlan from research findings and gaps."""
        findings_text = "\n".join(f"- {f}" for f in request.key_findings)
        gaps_text = "\n".join(f"- {g}" for g in request.knowledge_gaps) or "None noted"
        sources_text = "\n".join(f"- {s}" for s in request.approved_source_titles) or "None provided"

        user_prompt = (
            f"Topic: {request.topic}\n"
            f"Target Audience: {request.target_audience}\n"
            f"Desired Tone: {request.tone}\n"
            f"Target Word Count: {request.target_word_count}\n\n"
            f"Approved Sources:\n{sources_text}\n\n"
            f"Key Findings:\n{findings_text}\n\n"
            f"Knowledge Gaps:\n{gaps_text}"
        )

        parsed, usage = await self.run_skill(
            skill_name="planner",
            user_prompt=user_prompt,
            output_schema=_PlannerLLMOutput,
            model=request.model,
        )

        return ContentPlan(
            topic=request.topic,
            working_title=parsed.working_title,
            angle=parsed.angle,
            thesis=parsed.thesis,
            reader_persona=parsed.reader_persona,
            tone=request.tone,
            target_word_count=request.target_word_count,
            key_takeaways=parsed.key_takeaways,
            guardrails=parsed.guardrails,
            usage=usage,
        )
