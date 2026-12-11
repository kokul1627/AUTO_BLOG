"""Image Scorer Agent — evaluates whether searched images fit the blog topic & platform rules."""

from typing import Literal

from pydantic import BaseModel, Field

from autoblog.agents.base import accumulate_usage
from autoblog.integrations.images.search import ImageCandidate, ImageSearchClient
from autoblog.integrations.publishers.platforms import PlatformId, get_platform_by_id
from autoblog.llm.client import LLMClient, LLMUsage
from autoblog.skills.runner import SkillRunner


class ImageSearchScoreRequest(BaseModel):
    """Input payload for searching and scoring images for a blog post."""

    topic: str = Field(..., min_length=3)
    section_headings: list[str] = Field(default_factory=list)
    platform: PlatformId = Field(default="markdown")
    custom_query: str | None = Field(default=None, description="Optional manual search query override.")
    max_candidates: int = Field(default=8, ge=3, le=15)
    min_score: int = Field(default=6, ge=1, le=10)
    model: str | None = Field(default=None)


class _QueryGenOutput(BaseModel):
    query: str = Field(..., description="Clean 3-6 word visual image search query.")


class ScoredImage(BaseModel):
    """A candidate image scored for blog relevance and platform suitability."""

    id: str
    url: str
    thumb_url: str
    description: str
    source_provider: str
    orientation: str
    relevance_score: int = Field(..., ge=1, le=10)
    platform_fit_score: int = Field(..., ge=1, le=10)
    overall_score: float
    fits_blog: bool
    suggested_slot: Literal["hero", "inline", "reject"]
    suggested_section: str
    rationale: str


class _ImageScoreItem(BaseModel):
    id: str
    relevance_score: int = Field(..., ge=1, le=10)
    platform_fit_score: int = Field(..., ge=1, le=10)
    suggested_slot: Literal["hero", "inline", "reject"]
    suggested_section: str | None = None
    rationale: str


class _ImageScoreLLMOutput(BaseModel):
    evaluations: list[_ImageScoreItem]


class ImageSearchScoreReport(BaseModel):
    """Ranked top-scored images and rejected candidates."""

    query_used: str
    platform: PlatformId
    top_images: list[ScoredImage]
    rejected_images: list[ScoredImage]
    usage: LLMUsage


class ImageScorerAgent(SkillRunner):
    """Searches candidate images and scores fit via skills/image-scorer/SKILL.md."""

    name = "image_scorer_agent"

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        image_client: ImageSearchClient | None = None,
    ) -> None:
        super().__init__(llm_client=llm_client)
        self.image_client = image_client or ImageSearchClient()

    async def run(self, request: ImageSearchScoreRequest) -> ImageSearchScoreReport:
        """Search images and rank them by blog relevance and platform suitability."""
        usages: list[LLMUsage] = []
        platform_info = get_platform_by_id(request.platform)

        if request.custom_query and request.custom_query.strip():
            query = request.custom_query.strip()
        else:
            q_out, u1 = await self.run_skill(
                skill_name="image-scorer",
                section="Query Generation",
                user_prompt=f"Topic: {request.topic}",
                output_schema=_QueryGenOutput,
                model=request.model,
            )
            usages.append(u1)
            query = q_out.query

        candidates: list[ImageCandidate] = await self.image_client.search(
            query=query,
            max_results=request.max_candidates,
        )
        if not candidates:
            return ImageSearchScoreReport(
                query_used=query,
                platform=request.platform,
                top_images=[],
                rejected_images=[],
                usage=accumulate_usage(usages),
            )

        cand_block = "\n".join(
            f"- id={c.id} | provider={c.source_provider} | orientation={c.orientation} | desc={c.description[:160]}"
            for c in candidates
        )
        sections_text = ", ".join(request.section_headings) or "Introduction / Main Body"

        user_prompt = (
            f"Blog Topic: {request.topic}\n"
            f"Sections: {sections_text}\n"
            f"Target Platform: {platform_info.name} (Cover ratio: {platform_info.cover_aspect_ratio}, "
            f"Floats allowed: {platform_info.allow_css_floats})\n\n"
            f"Candidates:\n{cand_block}"
        )

        scored_out, u2 = await self.run_skill(
            skill_name="image-scorer",
            section="Candidate Scoring",
            user_prompt=user_prompt,
            output_schema=_ImageScoreLLMOutput,
            model=request.model,
        )
        usages.append(u2)

        by_id = {c.id: c for c in candidates}
        top_images: list[ScoredImage] = []
        rejected_images: list[ScoredImage] = []

        for ev in scored_out.evaluations:
            cand = by_id.get(ev.id)
            if not cand:
                continue
            overall = round((ev.relevance_score * 0.65) + (ev.platform_fit_score * 0.35), 2)
            fits = ev.suggested_slot != "reject" and overall >= request.min_score
            item = ScoredImage(
                id=cand.id,
                url=cand.url,
                thumb_url=cand.thumb_url,
                description=cand.description,
                source_provider=cand.source_provider,
                orientation=cand.orientation,
                relevance_score=ev.relevance_score,
                platform_fit_score=ev.platform_fit_score,
                overall_score=overall,
                fits_blog=fits,
                suggested_slot=ev.suggested_slot,
                suggested_section=ev.suggested_section or "General",
                rationale=ev.rationale,
            )
            if fits:
                top_images.append(item)
            else:
                rejected_images.append(item)

        top_images.sort(key=lambda x: x.overall_score, reverse=True)
        rejected_images.sort(key=lambda x: x.overall_score, reverse=True)

        return ImageSearchScoreReport(
            query_used=query,
            platform=request.platform,
            top_images=top_images,
            rejected_images=rejected_images,
            usage=accumulate_usage(usages),
        )
