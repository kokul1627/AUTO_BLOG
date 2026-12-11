"""Publisher Agent — prepares final formatted packages for export or publishing platforms."""

from typing import Literal

from pydantic import BaseModel, Field

from autoblog.integrations.exporters.formats import build_frontmatter, export_html, export_markdown
from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner

PlatformType = Literal["markdown", "html", "devto", "hashnode", "ghost", "wordpress"]


class PublishRequest(BaseModel):
    """Input payload for the Publisher Agent."""

    title: str = Field(..., min_length=3)
    slug: str = Field(..., min_length=2)
    meta_description: str = Field(..., min_length=10)
    tags: list[str] = Field(default_factory=list)
    full_markdown: str = Field(..., min_length=50)
    platform: PlatformType = Field(default="markdown")
    approved_for_publish: bool = Field(
        default=False,
        description="Must be True before live publishing (Human Checkpoint #3).",
    )
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class _PlatformPrepOutput(BaseModel):
    """Internal LLM output for platform-specific summary/social snippet."""

    social_teaser: str = Field(..., description="Short 1-2 sentence post to share the article.")
    normalized_tags: list[str] = Field(..., min_length=1, max_length=4)


class PublishPackage(BaseModel):
    """Final publication-ready artifact (never auto-publishes without human approval)."""

    platform: PlatformType
    filename: str
    frontmatter: dict
    formatted_content: str
    social_teaser: str
    ready_to_publish: bool
    checklist: list[str]
    usage: LLMUsage


class PublisherAgent(SkillRunner):
    """Formats the approved article for export or CMS publishing via skills/publisher/SKILL.md."""

    name = "publisher_agent"

    async def run(self, request: PublishRequest) -> PublishPackage:
        """Prepare formatted export content and pre-publish checklist."""
        user_prompt = (
            f"Platform: {request.platform}\n"
            f"Title: {request.title}\n"
            f"Description: {request.meta_description}\n"
            f"Suggested Tags: {', '.join(request.tags) or 'ai, engineering'}"
        )

        prep, usage = await self.run_skill(
            skill_name="publisher",
            user_prompt=user_prompt,
            output_schema=_PlatformPrepOutput,
            model=request.model,
        )

        frontmatter = build_frontmatter(
            title=request.title,
            slug=request.slug,
            description=request.meta_description,
            tags=prep.normalized_tags,
            published=request.approved_for_publish,
        )

        if request.platform == "html":
            formatted = export_html(request.full_markdown, request.title, request.meta_description)
            filename = f"{request.slug}.html"
        else:
            formatted = export_markdown(request.full_markdown, frontmatter)
            filename = f"{request.slug}.md"

        checklist = [
            f"Target platform: {request.platform}",
            f"Slug verified: {request.slug}",
            f"Tags normalized: {', '.join(prep.normalized_tags)}",
            "Human approval received" if request.approved_for_publish else "Awaiting Human Checkpoint #3 approval before live publish",
        ]

        return PublishPackage(
            platform=request.platform,
            filename=filename,
            frontmatter=frontmatter,
            formatted_content=formatted,
            social_teaser=prep.social_teaser,
            ready_to_publish=request.approved_for_publish,
            checklist=checklist,
            usage=usage,
        )
