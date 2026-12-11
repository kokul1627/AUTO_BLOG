"""Progressive-disclosure SKILL.md loader (Discovery -> Activation -> References)."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


def _default_skills_dir() -> Path:
    """Resolve the project's top-level skills/ folder reliably regardless of cwd."""
    cwd_skills = Path("skills")
    if cwd_skills.exists():
        return cwd_skills
    return Path(__file__).resolve().parents[3] / "skills"


class SkillMetadata(BaseModel):
    """Lightweight discovery metadata parsed from SKILL.md YAML frontmatter."""

    name: str
    description: str
    model_tier: Literal["fast", "reasoning"] = "fast"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    references: list[str] = Field(default_factory=list)
    skill_path: str


class LoadedSkill(BaseModel):
    """Full activated skill including Markdown instructions and optional references."""

    meta: SkillMetadata
    instructions: str
    reference_texts: dict[str, str] = Field(default_factory=dict)

    def render_system_prompt(self, section: str | None = None) -> str:
        """Render the Markdown body (or a specific '## Section') plus any reference docs."""
        body = self.instructions
        if section:
            extracted = _extract_markdown_section(body, section)
            if extracted:
                body = extracted

        if not self.reference_texts:
            return body

        refs_block = "\n\n".join(
            f"### Reference: {ref_name}\n{content}"
            for ref_name, content in self.reference_texts.items()
        )
        return f"{body}\n\n## Bundled References\n{refs_block}"


def _extract_markdown_section(markdown: str, heading: str) -> str | None:
    """Extract a '## <heading>' subsection if a multi-phase skill defines subsections."""
    target = f"## {heading.strip().lower()}"
    lines = markdown.splitlines()
    capturing = False
    captured: list[str] = []
    for line in lines:
        low = line.strip().lower()
        if low.startswith("## "):
            if capturing:
                break
            if low == target:
                capturing = True
                continue
        if capturing:
            captured.append(line)
    text = "\n".join(captured).strip()
    return text or None


def _parse_frontmatter(raw_text: str, fallback_name: str, skill_path: Path) -> tuple[SkillMetadata, str]:
    """Parse YAML frontmatter (--- ... ---) and return (SkillMetadata, markdown_body)."""
    stripped = raw_text.lstrip()
    if not stripped.startswith("---"):
        return (
            SkillMetadata(
                name=fallback_name,
                description=f"Skill instructions for {fallback_name}.",
                skill_path=str(skill_path),
            ),
            raw_text.strip(),
        )

    parts = stripped.split("---", 2)
    if len(parts) < 3:
        return (
            SkillMetadata(
                name=fallback_name,
                description=f"Skill instructions for {fallback_name}.",
                skill_path=str(skill_path),
            ),
            raw_text.strip(),
        )

    fm_block, body = parts[1], parts[2].strip()
    data: dict[str, str | list[str]] = {}
    current_list_key: str | None = None

    for raw_line in fm_block.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("- ") and current_list_key:
            val = line[2:].strip().strip('"').strip("'")
            existing = data.setdefault(current_list_key, [])
            if isinstance(existing, list):
                existing.append(val)
            continue
        current_list_key = None
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        key = key.strip()
        val = val.strip()
        if not val:
            data[key] = []
            current_list_key = key
        elif val.startswith("[") and val.endswith("]"):
            items = [v.strip().strip('"').strip("'") for v in val[1:-1].split(",") if v.strip()]
            data[key] = items
        else:
            data[key] = val.strip('"').strip("'")

    tier_raw = str(data.get("model_tier", "fast")).lower()
    model_tier: Literal["fast", "reasoning"] = "reasoning" if tier_raw == "reasoning" else "fast"
    try:
        temperature = float(data.get("temperature", 0.2))  # type: ignore[arg-type]
    except ValueError:
        temperature = 0.2

    refs_val = data.get("references", [])
    references = refs_val if isinstance(refs_val, list) else [str(refs_val)]

    meta = SkillMetadata(
        name=str(data.get("name") or fallback_name),
        description=str(data.get("description") or f"Skill instructions for {fallback_name}."),
        model_tier=model_tier,
        temperature=temperature,
        references=references,
        skill_path=str(skill_path),
    )
    return meta, body


class SkillLoader:
    """Discovers and loads SKILL.md definitions with mtime-aware hot reload."""

    def __init__(self, skills_dir: Path | None = None) -> None:
        self.skills_dir = skills_dir or _default_skills_dir()
        self._cache: dict[str, tuple[float, LoadedSkill]] = {}

    def discover_skills(self) -> list[SkillMetadata]:
        """Layer 1 (Discovery): load only lightweight frontmatter from skills/*/SKILL.md."""
        if not self.skills_dir.exists():
            return []
        found: list[SkillMetadata] = []
        for skill_file in sorted(self.skills_dir.glob("*/SKILL.md")):
            folder_name = skill_file.parent.name
            meta, _ = _parse_frontmatter(
                skill_file.read_text(encoding="utf-8"),
                fallback_name=folder_name,
                skill_path=skill_file,
            )
            found.append(meta)
        return found

    def load_skill(self, name: str, include_references: bool = True) -> LoadedSkill:
        """Layer 2 & 3 (Activation): load full SKILL.md body + optional references/."""
        skill_file = self.skills_dir / name / "SKILL.md"
        if not skill_file.exists():
            raise FileNotFoundError(f"Skill '{name}' not found at {skill_file}")

        mtime = skill_file.stat().st_mtime
        cached = self._cache.get(name)
        if cached and cached[0] == mtime:
            return cached[1]

        meta, body = _parse_frontmatter(
            skill_file.read_text(encoding="utf-8"),
            fallback_name=name,
            skill_path=skill_file,
        )

        ref_texts: dict[str, str] = {}
        if include_references:
            for rel_ref in meta.references:
                ref_path = skill_file.parent / rel_ref
                if ref_path.exists() and ref_path.is_file():
                    ref_texts[rel_ref] = ref_path.read_text(encoding="utf-8").strip()

        loaded = LoadedSkill(meta=meta, instructions=body, reference_texts=ref_texts)
        self._cache[name] = (mtime, loaded)
        return loaded
