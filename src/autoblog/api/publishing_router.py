"""FastAPI router for platform rules, image search/scoring, layout preview, and publishing."""

import json
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session

from autoblog.agents.image_scorer import (
    ImageScorerAgent,
    ImageSearchScoreReport,
    ImageSearchScoreRequest,
)
from autoblog.config.logging import get_logger
from autoblog.integrations.publishers.clients import (
    PlacedImageBlock,
    PublishResult,
    compose_article_with_layout,
    publish_to_platform,
)
from autoblog.integrations.publishers.platforms import PlatformId, PlatformInfo, get_platforms_info
from autoblog.models.database import ArticleVersion, WorkflowRun, get_engine, get_next_version_number

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/publishing", tags=["Publishing & Visual Layout"])


class LayoutSaveRequest(BaseModel):
    """Placed, resized, and cropped image boxes (plus optional edited text) for a blog run."""

    platform: PlatformId
    blocks: list[PlacedImageBlock] = Field(default_factory=list)
    edited_markdown: str | None = Field(
        default=None,
        description="Optional updated article Markdown edited on the canvas.",
    )


class LayoutPreviewResponse(BaseModel):
    """Rendered Markdown and HTML preview with placed newspaper image blocks."""

    platform: PlatformId
    hero_url: str | None
    final_markdown: str
    final_html: str


class FinalPostRequest(BaseModel):
    """Final review & publish request after placing images on the canvas."""

    platform: PlatformId
    blocks: list[PlacedImageBlock] = Field(default_factory=list)
    edited_markdown: str | None = Field(
        default=None,
        description="Optional updated article Markdown edited on the canvas.",
    )
    publish_live: bool = Field(
        default=True,
        description="True to publish live on the selected site; False to save as draft on the site.",
    )
    confirm_publish: bool = Field(
        default=False,
        description="Explicit human confirmation required before posting.",
    )


@router.get("/platforms", response_model=list[PlatformInfo])
async def list_platforms() -> list[PlatformInfo]:
    """List all blog platforms, their .env connection status, and strict image/layout rules."""
    return get_platforms_info()


@router.post("/images/search-and-score", response_model=ImageSearchScoreReport)
async def search_and_score_images(payload: ImageSearchScoreRequest) -> ImageSearchScoreReport:
    """Search candidate images and score how well each fits the blog topic and platform."""
    agent = ImageScorerAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Image search & score failed")
        raise HTTPException(status_code=502, detail=f"Image search & score failed: {exc}") from exc


def _extract_article_fields(run: WorkflowRun) -> tuple[dict, str, str, str, list[str], str]:
    state = json.loads(run.state_json or "{}")
    draft = state.get("draft") or {}
    seo = state.get("seo") or {}
    if not draft.get("full_markdown"):
        raise ValueError("Workflow run does not have a generated draft yet.")

    title = seo.get("seo_title") or draft.get("title") or run.topic
    slug = seo.get("slug") or "autoblog-post"
    description = seo.get("meta_description") or run.topic
    tags = [seo["primary_keyword"], *seo.get("secondary_keywords", [])[:3]] if seo.get("primary_keyword") else ["blog"]
    body = draft["full_markdown"]
    return state, title, slug, description, tags, body


@router.post("/{run_id}/preview-layout", response_model=LayoutPreviewResponse)
async def preview_and_save_layout(run_id: str, payload: LayoutSaveRequest) -> LayoutPreviewResponse:
    """Save the user's placed/resized/cropped image boxes and return rendered Markdown + HTML."""
    with Session(get_engine()) as session:
        run = session.get(WorkflowRun, run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Workflow run not found")
        try:
            state, title, slug, description, tags, body = _extract_article_fields(run)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if payload.edited_markdown and payload.edited_markdown.strip():
            body = payload.edited_markdown.strip()
            state["draft"]["full_markdown"] = body
            state["draft"]["total_word_count"] = len(body.split())

        final_md, final_html, hero_url = compose_article_with_layout(
            markdown_body=body,
            blocks=payload.blocks,
            platform_id=payload.platform,
            title=title,
            slug=slug,
            description=description,
            tags=tags,
            published=False,
        )
        # Save physical export files to exports/<slug>.html and exports/<slug>.md
        exports_dir = Path("exports")
        exports_dir.mkdir(parents=True, exist_ok=True)
        (exports_dir / f"{slug}.html").write_text(final_html, encoding="utf-8")
        (exports_dir / f"{slug}.md").write_text(final_md, encoding="utf-8")

        state["platform"] = payload.platform
        state["visual_layout"] = [b.model_dump() for b in payload.blocks]
        run.state_json = json.dumps(state)
        run.updated_at = datetime.now(timezone.utc)
        session.add(run)
        session.commit()

    return LayoutPreviewResponse(
        platform=payload.platform,
        hero_url=hero_url,
        final_markdown=final_md,
        final_html=final_html,
    )


@router.post("/{run_id}/post", response_model=PublishResult)
async def post_to_selected_site(run_id: str, payload: FinalPostRequest) -> PublishResult:
    """Final review & post button: compose layout and publish to the selected blog site."""
    if not payload.confirm_publish:
        raise HTTPException(status_code=400, detail="confirm_publish must be true before posting.")

    with Session(get_engine()) as session:
        run = session.get(WorkflowRun, run_id)
        if not run:
            raise HTTPException(status_code=404, detail="Workflow run not found")
        try:
            state, title, slug, description, tags, body = _extract_article_fields(run)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        if payload.edited_markdown and payload.edited_markdown.strip():
            body = payload.edited_markdown.strip()
            state["draft"]["full_markdown"] = body
            state["draft"]["total_word_count"] = len(body.split())

        final_md, final_html, hero_url = compose_article_with_layout(
            markdown_body=body,
            blocks=payload.blocks,
            platform_id=payload.platform,
            title=title,
            slug=slug,
            description=description,
            tags=tags,
            published=payload.publish_live,
        )

        try:
            result = await publish_to_platform(
                platform_id=payload.platform,
                title=title,
                slug=slug,
                description=description,
                tags=tags,
                final_markdown=final_md,
                final_html=final_html,
                hero_url=hero_url,
                publish_live=payload.publish_live,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            logger.exception("Publishing failed for run_id=%s", run_id)
            raise HTTPException(status_code=502, detail=f"Publishing failed: {exc}") from exc

        # Save physical export files to exports/<slug>.html and exports/<slug>.md
        exports_dir = Path("exports")
        exports_dir.mkdir(parents=True, exist_ok=True)
        (exports_dir / f"{slug}.html").write_text(final_html, encoding="utf-8")
        (exports_dir / f"{slug}.md").write_text(final_md, encoding="utf-8")

        state["platform"] = payload.platform
        state["visual_layout"] = [b.model_dump() for b in payload.blocks]
        state["publish_result"] = result.model_dump()
        state["status"] = "completed"
        state["current_stage"] = "completed"
        run.state_json = json.dumps(state)
        run.status = "completed"
        run.current_stage = "completed"
        run.updated_at = datetime.now(timezone.utc)
        session.add(run)

        ver = get_next_version_number(session, run_id)
        session.add(
            ArticleVersion(
                run_id=run_id,
                version_number=ver,
                stage=f"published_{payload.platform}",
                title=title,
                markdown=final_md,
                seo_json=json.dumps(state.get("seo") or {}),
            )
        )
        session.commit()

        return result
