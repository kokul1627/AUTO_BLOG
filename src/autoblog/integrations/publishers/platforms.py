"""Platform suitability rules, layout presets, and connected-site status."""

from typing import Literal

from pydantic import BaseModel

from autoblog.config.settings import Settings, get_settings

PlatformId = Literal["devto", "hashnode", "ghost", "wordpress", "markdown", "html"]


class ImageBoxPreset(BaseModel):
    """A draggable/clickable demo image box preset allowed on a platform."""

    preset_id: str
    label: str
    aspect_ratio: str
    default_width_pct: int
    alignment: Literal["full", "center", "left", "right"]


class PlatformInfo(BaseModel):
    """Capabilities, strict image rules, and connection status for a blog platform."""

    id: PlatformId
    name: str
    connected: bool
    is_export_only: bool
    cover_aspect_ratio: str
    allow_css_floats: bool
    max_inline_images: int
    max_tags: int
    allowed_presets: list[ImageBoxPreset]
    rules_summary: list[str]


_PRESETS = {
    "hero": ImageBoxPreset(
        preset_id="hero",
        label="Hero Cover Banner (16:9)",
        aspect_ratio="16/9",
        default_width_pct=100,
        alignment="full",
    ),
    "devto_cover": ImageBoxPreset(
        preset_id="devto_cover",
        label="Dev.to Cover (1000×420)",
        aspect_ratio="1000/420",
        default_width_pct=100,
        alignment="full",
    ),
    "inline_center": ImageBoxPreset(
        preset_id="inline_center",
        label="Centered Inline Figure (16:10)",
        aspect_ratio="16/10",
        default_width_pct=85,
        alignment="center",
    ),
    "float_left": ImageBoxPreset(
        preset_id="float_left",
        label="Newspaper Left Float (4:3)",
        aspect_ratio="4/3",
        default_width_pct=45,
        alignment="left",
    ),
    "float_right": ImageBoxPreset(
        preset_id="float_right",
        label="Newspaper Right Float (4:3)",
        aspect_ratio="4/3",
        default_width_pct=45,
        alignment="right",
    ),
    "square_card": ImageBoxPreset(
        preset_id="square_card",
        label="Square Editorial Card (1:1)",
        aspect_ratio="1/1",
        default_width_pct=50,
        alignment="center",
    ),
}


def get_platforms_info(settings: Settings | None = None) -> list[PlatformInfo]:
    """Return all supported platforms with live .env connection status and strict layout rules."""
    s = settings or get_settings()

    def _has(secret) -> bool:
        return bool(secret and secret.get_secret_value())

    return [
        PlatformInfo(
            id="devto",
            name="Dev.to",
            connected=_has(s.devto_api_key),
            is_export_only=False,
            cover_aspect_ratio="1000/420",
            allow_css_floats=False,
            max_inline_images=6,
            max_tags=4,
            allowed_presets=[_PRESETS["devto_cover"], _PRESETS["inline_center"], _PRESETS["square_card"]],
            rules_summary=[
                "Cover image must be wide landscape (~1000×420).",
                "CSS left/right floats are disabled (Dev.to strips custom inline CSS).",
                "Maximum 4 lowercase tags.",
            ],
        ),
        PlatformInfo(
            id="hashnode",
            name="Hashnode",
            connected=_has(s.hashnode_api_key),
            is_export_only=False,
            cover_aspect_ratio="16/9",
            allow_css_floats=False,
            max_inline_images=8,
            max_tags=5,
            allowed_presets=[_PRESETS["hero"], _PRESETS["inline_center"], _PRESETS["square_card"]],
            rules_summary=[
                "Cover image uses 16:9 / 1600×840 ratio.",
                "Inline images render centered in Markdown.",
            ],
        ),
        PlatformInfo(
            id="ghost",
            name="Ghost CMS",
            connected=bool(s.ghost_api_url and _has(s.ghost_admin_api_key)),
            is_export_only=False,
            cover_aspect_ratio="16/9",
            allow_css_floats=True,
            max_inline_images=12,
            max_tags=6,
            allowed_presets=list(_PRESETS.values()),
            rules_summary=[
                "Supports full newspaper-style layouts including left/right floating figures.",
                "Hero cover uses 16:9 aspect ratio.",
            ],
        ),
        PlatformInfo(
            id="wordpress",
            name="WordPress",
            connected=bool(s.wordpress_url and _has(s.wordpress_app_password)),
            is_export_only=False,
            cover_aspect_ratio="16/9",
            allow_css_floats=True,
            max_inline_images=12,
            max_tags=8,
            allowed_presets=list(_PRESETS.values()),
            rules_summary=[
                "Supports full newspaper-style <figure> blocks with left/right floats and captions.",
                "Custom widths and cropped image framing preserved in HTML.",
            ],
        ),
        PlatformInfo(
            id="html",
            name="HTML5 Newspaper Export",
            connected=True,
            is_export_only=True,
            cover_aspect_ratio="16/9",
            allow_css_floats=True,
            max_inline_images=15,
            max_tags=10,
            allowed_presets=list(_PRESETS.values()),
            rules_summary=[
                "Full responsive newspaper CSS <figure> layout with custom widths, floats, and captions.",
            ],
        ),
        PlatformInfo(
            id="markdown",
            name="Markdown Export",
            connected=True,
            is_export_only=True,
            cover_aspect_ratio="16/9",
            allow_css_floats=False,
            max_inline_images=15,
            max_tags=10,
            allowed_presets=[_PRESETS["hero"], _PRESETS["inline_center"], _PRESETS["square_card"]],
            rules_summary=[
                "Standard Markdown ![alt](url) image blocks with YAML frontmatter.",
            ],
        ),
    ]


def get_platform_by_id(platform_id: PlatformId, settings: Settings | None = None) -> PlatformInfo:
    """Lookup a single platform's rules by ID."""
    for p in get_platforms_info(settings):
        if p.id == platform_id:
            return p
    raise ValueError(f"Unsupported platform: {platform_id}")
