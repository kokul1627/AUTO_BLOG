"""Layout composer and real publishing clients for Dev.to, Hashnode, Ghost, and WordPress."""

import html
import re
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from autoblog.config.logging import get_logger
from autoblog.config.settings import Settings, get_settings
from autoblog.integrations.exporters.formats import build_frontmatter, export_html, export_markdown
from autoblog.integrations.publishers.platforms import PlatformId, get_platform_by_id

logger = get_logger(__name__)


class PlacedImageBlock(BaseModel):
    """A single placed, resized, and cropped image box on the newspaper canvas."""

    box_id: str
    after_block_index: int = Field(
        default=-1,
        description="-1 for Hero Cover at top, or 0-based content block index.",
    )
    image_url: str
    alt_text: str = ""
    caption: str = ""
    width_pct: int = Field(default=100, ge=25, le=100)
    aspect_ratio: str = "16/9"
    alignment: Literal["full", "center", "left", "right"] = "center"
    crop_x: float = Field(default=50.0, ge=0.0, le=100.0)
    crop_y: float = Field(default=50.0, ge=0.0, le=100.0)
    zoom: float = Field(default=1.0, ge=1.0, le=3.0)


def _render_figure_html(box: PlacedImageBlock, allow_floats: bool) -> str:
    """Render a responsive newspaper-style <figure> with crop/alignment."""
    align = box.alignment if allow_floats or box.alignment in ("full", "center") else "center"
    float_css = ""
    if align == "left":
        float_css = "float:left;margin:0.5rem 1.5rem 1rem 0;"
    elif align == "right":
        float_css = "float:right;margin:0.5rem 0 1rem 1.5rem;"
    elif align == "center":
        float_css = "margin:1.5rem auto;"
    else:
        float_css = "margin:1.5rem 0;"

    caption_html = f"<figcaption style=\"font-size:0.875rem;color:#555;margin-top:0.4rem;\">{html.escape(box.caption)}</figcaption>" if box.caption else ""
    return (
        f'<figure style="width:{box.width_pct}%;max-width:100%;{float_css}">\n'
        f'  <img src="{html.escape(box.image_url)}" alt="{html.escape(box.alt_text)}" '
        f'style="width:100%;aspect-ratio:{html.escape(box.aspect_ratio)};object-fit:cover;'
        f'object-position:{box.crop_x}% {box.crop_y}%;border-radius:6px;display:block;" />\n'
        f'  {caption_html}\n'
        f"</figure>"
    )


def compose_article_with_layout(
    markdown_body: str,
    blocks: list[PlacedImageBlock],
    platform_id: PlatformId,
    title: str,
    slug: str,
    description: str,
    tags: list[str],
    published: bool = False,
) -> tuple[str, str, str | None]:
    """Inject placed image boxes into Markdown and HTML respecting platform rules.

    Returns (final_markdown, final_html, hero_cover_url).
    """
    platform = get_platform_by_id(platform_id)
    paragraphs = [p for p in markdown_body.strip().split("\n\n") if p.strip()]

    hero_url: str | None = None
    by_index: dict[int, list[PlacedImageBlock]] = {}
    for box in blocks[: platform.max_inline_images + 1]:
        if box.after_block_index < 0 and hero_url is None:
            hero_url = box.image_url
        by_index.setdefault(box.after_block_index, []).append(box)

    md_parts: list[str] = []
    html_parts: list[str] = []

    for box in by_index.get(-1, []):
        html_parts.append(_render_figure_html(box, platform.allow_css_floats))
        md_parts.append(f"![{box.alt_text}]({box.image_url})")
        if box.caption:
            md_parts.append(f"*{box.caption}*")

    for idx, para in enumerate(paragraphs):
        md_parts.append(para)
        html_parts.append(para)
        for box in by_index.get(idx, []):
            html_parts.append(_render_figure_html(box, platform.allow_css_floats))
            md_parts.append(f"![{box.alt_text}]({box.image_url})")
            if box.caption:
                md_parts.append(f"*{box.caption}*")

    composed_md_body = "\n\n".join(md_parts)
    frontmatter = build_frontmatter(
        title=title,
        slug=slug,
        description=description,
        tags=tags[: platform.max_tags],
        published=published,
    )
    final_markdown = export_markdown(composed_md_body, frontmatter)
    final_html = export_html("\n\n".join(html_parts), title=title, description=description)
    return final_markdown, final_html, hero_url


class PublishResult(BaseModel):
    """Result returned after posting to a blog site or generating a final export."""

    platform: PlatformId
    status: str
    published_url: str | None = None
    external_id: str | None = None
    final_markdown: str
    final_html: str


async def publish_to_platform(
    platform_id: PlatformId,
    title: str,
    slug: str,
    description: str,
    tags: list[str],
    final_markdown: str,
    final_html: str,
    hero_url: str | None = None,
    publish_live: bool = True,
    settings: Settings | None = None,
) -> PublishResult:
    """Post the final article to the selected connected platform (or return export)."""
    s = settings or get_settings()
    platform = get_platform_by_id(platform_id, s)

    if platform.is_export_only:
        return PublishResult(
            platform=platform_id,
            status="exported",
            final_markdown=final_markdown,
            final_html=final_html,
        )

    if not platform.connected:
        raise ValueError(f"Platform '{platform.name}' is not connected. Add its API credentials to .env.")

    clean_tags = [t.lower().replace(" ", "-") for t in tags[: platform.max_tags]]

    if platform_id == "devto":
        api_key = s.devto_api_key.get_secret_value()  # type: ignore[union-attr]
        # Dev.to requires strictly alphanumeric lowercase tags, max 30 chars each, max 4 tags
        devto_tags: list[str] = []
        for raw_tag in tags:
            cleaned = re.sub(r"[^a-z0-9]", "", raw_tag.lower())[:30]
            if cleaned and cleaned not in devto_tags:
                devto_tags.append(cleaned)
            if len(devto_tags) == 4:
                break
        # Strip YAML frontmatter so JSON fields don't conflict with frontmatter tags
        body_no_fm = re.sub(r"^---\s*\n[\s\S]*?\n---\s*\n*", "", final_markdown).strip()

        article_payload: dict = {
            "title": title,
            "body_markdown": body_no_fm,
            "published": publish_live,
            "description": description[:250],
            "tags": devto_tags,
        }
        if hero_url and hero_url.startswith("http"):
            article_payload["main_image"] = hero_url
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://dev.to/api/articles",
                headers={"api-key": api_key, "Content-Type": "application/json"},
                json={"article": article_payload},
            )
            if resp.status_code >= 400:
                raise ValueError(f"Dev.to API error ({resp.status_code}): {resp.text}")
            data = resp.json()
        return PublishResult(
            platform="devto",
            status="published" if publish_live else "draft_created",
            published_url=data.get("url"),
            external_id=str(data.get("id", "")),
            final_markdown=final_markdown,
            final_html=final_html,
        )

    if platform_id == "hashnode":
        api_key = s.hashnode_api_key.get_secret_value()  # type: ignore[union-attr]
        mutation = """
        mutation PublishPost($input: PublishPostInput!) {
          publishPost(input: $input) {
            post { id url slug }
          }
        }
        """
        variables = {
            "input": {
                "title": title,
                "contentMarkdown": final_markdown,
                "slug": slug,
                "tags": [{"slug": t, "name": t} for t in clean_tags],
            }
        }
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                "https://gql.hashnode.com",
                headers={"Authorization": api_key, "Content-Type": "application/json"},
                json={"query": mutation, "variables": variables},
            )
            resp.raise_for_status()
            data = resp.json()
        post = (data.get("data") or {}).get("publishPost", {}).get("post") or {}
        return PublishResult(
            platform="hashnode",
            status="published",
            published_url=post.get("url"),
            external_id=post.get("id"),
            final_markdown=final_markdown,
            final_html=final_html,
        )

    if platform_id == "wordpress":
        wp_url = (s.wordpress_url or "").rstrip("/")
        app_pw = s.wordpress_app_password.get_secret_value()  # type: ignore[union-attr]
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{wp_url}/wp-json/wp/v2/posts",
                headers={"Authorization": f"Basic {app_pw}", "Content-Type": "application/json"},
                json={
                    "title": title,
                    "slug": slug,
                    "content": final_html,
                    "excerpt": description,
                    "status": "publish" if publish_live else "draft",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        return PublishResult(
            platform="wordpress",
            status="published" if publish_live else "draft_created",
            published_url=data.get("link"),
            external_id=str(data.get("id", "")),
            final_markdown=final_markdown,
            final_html=final_html,
        )

    # Ghost CMS
    ghost_url = (s.ghost_api_url or "").rstrip("/")
    ghost_key = s.ghost_admin_api_key.get_secret_value()  # type: ignore[union-attr]
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"{ghost_url}/ghost/api/admin/posts/",
            headers={"Authorization": f"Ghost {ghost_key}", "Content-Type": "application/json"},
            json={
                "posts": [
                    {
                        "title": title,
                        "slug": slug,
                        "html": final_html,
                        "custom_excerpt": description,
                        "status": "published" if publish_live else "draft",
                    }
                ]
            },
        )
        resp.raise_for_status()
        post = (resp.json().get("posts") or [{}])[0]
    return PublishResult(
        platform="ghost",
        status="published" if publish_live else "draft_created",
        published_url=post.get("url"),
        external_id=str(post.get("id", "")),
        final_markdown=final_markdown,
        final_html=final_html,
    )
