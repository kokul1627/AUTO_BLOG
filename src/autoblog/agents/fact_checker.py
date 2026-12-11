"""Fact-Checker Agent — verifies claims in a draft against grounded sources and guardrails."""

from typing import Literal

from pydantic import BaseModel, Field

from autoblog.agents.researcher import SourceItem
from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class FactCheckRequest(BaseModel):
    """Input payload for the Fact-Checker Agent."""

    full_markdown: str = Field(..., min_length=50)
    sources: list[SourceItem] = Field(..., min_length=1)
    guardrails: list[str] = Field(default_factory=list)
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class ClaimCheck(BaseModel):
    """Verification result for a single factual claim."""

    claim: str
    cited_source_id: str | None = None
    verdict: Literal["supported", "partially_supported", "unsupported", "guardrail_violation"]
    explanation: str
    suggested_fix: str | None = None


class _FactCheckLLMOutput(BaseModel):
    """Internal LLM output schema."""

    claims_checked: list[ClaimCheck] = Field(..., min_length=1)
    summary: str


class FactCheckReport(BaseModel):
    """Final structured output of the Fact-Checker Agent."""

    passed: bool
    claims_checked: list[ClaimCheck]
    unsupported_count: int
    guardrail_violations: int
    summary: str
    usage: LLMUsage


class FactCheckerAgent(SkillRunner):
    """Audits drafted claims against retrieved sources and guardrails via skills/fact-checker/SKILL.md."""

    name = "fact_checker_agent"

    async def run(self, request: FactCheckRequest) -> FactCheckReport:
        """Verify factual claims and guardrail compliance in the draft."""
        source_blocks = "\n\n".join(
            f"[{s.id}] {s.title} ({s.url})\nExcerpt: {s.snippet[:600]}"
            for s in request.sources
        )
        guardrails_text = "\n".join(f"- {g}" for g in request.guardrails) or "None"

        user_prompt = (
            f"Editorial Guardrails:\n{guardrails_text}\n\n"
            f"Grounded Sources:\n{source_blocks}\n\n"
            f"Article Draft:\n{request.full_markdown}"
        )

        parsed, usage = await self.run_skill(
            skill_name="fact-checker",
            user_prompt=user_prompt,
            output_schema=_FactCheckLLMOutput,
            model=request.model,
        )

        unsupported_count = sum(1 for c in parsed.claims_checked if c.verdict == "unsupported")
        guardrail_violations = sum(1 for c in parsed.claims_checked if c.verdict == "guardrail_violation")
        passed = unsupported_count == 0 and guardrail_violations == 0

        return FactCheckReport(
            passed=passed,
            claims_checked=parsed.claims_checked,
            unsupported_count=unsupported_count,
            guardrail_violations=guardrail_violations,
            summary=parsed.summary,
            usage=usage,
        )
