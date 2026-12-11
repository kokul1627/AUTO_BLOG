"""FastAPI router to inspect discovered SKILL.md definitions and instructions."""

from fastapi import APIRouter, HTTPException

from autoblog.skills.loader import LoadedSkill, SkillLoader, SkillMetadata

router = APIRouter(prefix="/api/v1/skills", tags=["Skills"])


@router.get("", response_model=list[SkillMetadata])
async def list_skills() -> list[SkillMetadata]:
    """Discovery layer: list metadata from all skills/*/SKILL.md files."""
    return SkillLoader().discover_skills()


@router.get("/{skill_name}", response_model=LoadedSkill)
async def inspect_skill(skill_name: str) -> LoadedSkill:
    """Activation layer: inspect full Markdown instructions and bundled references for a skill."""
    try:
        return SkillLoader().load_skill(skill_name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
