"""SEO Agent — optimizes search visibility, metadata, slug, and heading structure."""

from pydantic import BaseModel, Field

from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class SEORequest(BaseModel):
    """Input payload for the SEO Agent."""

    title: str = Field(..., min_length=3)
    full_markdown: str = Field(..., min_length=50)
    target_keywords: list[str] = Field(default_factory=list)
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class _SEOLLMOutput(BaseModel):
    """Internal LLM output schema."""

    seo_title: str = Field(..., description="Search-friendly title (ideally <= 60 characters).")
    meta_description: str = Field(..., description="Compelling meta description (120-160 characters).")
    slug: str = Field(..., description="URL-safe lowercase kebab-case slug.")
    primary_keyword: str
    secondary_keywords: list[str] = Field(..., min_length=2, max_length=6)
    heading_suggestions: list[str] = Field(default_factory=list)
    readability_notes: list[str] = Field(default_factory=list)


class SEOReport(BaseModel):
    """Final structured output of the SEO Agent."""

    seo_title: str
    meta_description: str
    slug: str
    primary_keyword: str
    secondary_keywords: list[str]
    heading_suggestions: list[str]
    readability_notes: list[str]
    usage: LLMUsage


class SEOAgent(SkillRunner):
    """Generates search metadata, slug, and SEO recommendations via skills/seo/SKILL.md."""

    name = "seo_agent"

    async def run(self, request: SEORequest) -> SEOReport:
        """Analyze the draft and produce SEO metadata and recommendations."""
        keywords_text = ", ".join(request.target_keywords) if request.target_keywords else "Infer from article"
        user_prompt = (
            f"Current Title: {request.title}\n"
            f"Target Keywords: {keywords_text}\n\n"
            f"Article Draft:\n{request.full_markdown}"
        )

        parsed, usage = await self.run_skill(
            skill_name="seo",
            user_prompt=user_prompt,
            output_schema=_SEOLLMOutput,
            model=request.model,
        )

        return SEOReport(
            seo_title=parsed.seo_title,
            meta_description=parsed.meta_description,
            slug=parsed.slug,
            primary_keyword=parsed.primary_keyword,
            secondary_keywords=parsed.secondary_keywords,
            heading_suggestions=parsed.heading_suggestions,
            readability_notes=parsed.readability_notes,
            usage=usage,
        )
