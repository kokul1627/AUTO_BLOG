"""Deterministic Markdown (with YAML frontmatter) and HTML exporters."""

import html
import re


def build_frontmatter(
    title: str,
    slug: str,
    description: str,
    tags: list[str],
    published: bool = False,
) -> dict:
    """Build standard blog frontmatter metadata."""
    return {
        "title": title,
        "slug": slug,
        "description": description,
        "tags": tags[:4],
        "published": published,
    }


def export_markdown(markdown_body: str, frontmatter: dict) -> str:
    """Prepend YAML frontmatter to Markdown content."""
    tags_yaml = ", ".join(f'"{t}"' for t in frontmatter.get("tags", []))
    lines = [
        "---",
        f'title: "{frontmatter["title"]}"',
        f'slug: "{frontmatter["slug"]}"',
        f'description: "{frontmatter["description"]}"',
        f"tags: [{tags_yaml}]",
        f'published: {"true" if frontmatter.get("published") else "false"}',
        "---",
        "",
        markdown_body.strip(),
        "",
    ]
    return "\n".join(lines)


def export_html(markdown_body: str, title: str, description: str) -> str:
    """Convert Markdown (plus pre-rendered <figure> blocks) into a clean HTML5 article."""
    html_lines: list[str] = []
    for raw_line in markdown_body.strip().splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("<figure", "</figure", "<img", "<figcaption")):
            html_lines.append(line)
            continue
        escaped = html.escape(line)
        if line.startswith("### "):
            html_lines.append(f"<h3>{html.escape(line[4:])}</h3>")
        elif line.startswith("## "):
            html_lines.append(f"<h2>{html.escape(line[3:])}</h2>")
        elif line.startswith("# "):
            html_lines.append(f"<h1>{html.escape(line[2:])}</h1>")
        elif line.startswith("- "):
            html_lines.append(f"<li>{html.escape(line[2:])}</li>")
        else:
            formatted = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
            html_lines.append(f"<p>{formatted}</p>")

    body = "\n    ".join(html_lines)
    return (
        "<!DOCTYPE html>\n"
        "<html lang=\"en\">\n"
        "<head>\n"
        "  <meta charset=\"utf-8\" />\n"
        f"  <title>{html.escape(title)}</title>\n"
        f"  <meta name=\"description\" content=\"{html.escape(description)}\" />\n"
        "  <style>\n"
        "    body { font-family: Georgia, serif; max-width: 780px; margin: 2rem auto; padding: 0 1.25rem; line-height: 1.7; color: #1e293b; }\n"
        "    h1, h2, h3 { font-family: Inter, system-ui, sans-serif; color: #0f172a; }\n"
        "    figure { box-sizing: border-box; }\n"
        "    article::after { content: ''; display: table; clear: both; }\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        "  <article>\n"
        f"    {body}\n"
        "  </article>\n"
        "</body>\n"
        "</html>\n"
    )
