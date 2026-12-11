"""Tests for the SKILL.md progressive-disclosure loader and /api/v1/skills endpoints."""

from fastapi.testclient import TestClient

from autoblog.api.main import app
from autoblog.skills.loader import SkillLoader


def test_discover_all_editorial_skills() -> None:
    """SkillLoader should discover all 11 SKILL.md definitions."""
    skills = SkillLoader().discover_skills()
    names = {s.name for s in skills}
    expected = {
        "researcher",
        "source-validator",
        "planner",
        "outline",
        "writer",
        "fact-checker",
        "critic",
        "seo",
        "visual",
        "image-scorer",
        "publisher",
    }
    assert expected.issubset(names)


def test_load_writer_skill_includes_reference() -> None:
    """Writer skill should bundle references/style-guide.md when activated."""
    loaded = SkillLoader().load_skill("writer")
    assert loaded.meta.model_tier == "reasoning"
    assert "references/style-guide.md" in loaded.reference_texts
    rendered = loaded.render_system_prompt(section="Single Pass")
    assert "Bundled References" in rendered
    assert "Single Pass" not in rendered or "Follow all outline sections" in rendered


def test_researcher_section_extraction() -> None:
    """Researcher skill should extract only the requested phase section."""
    loaded = SkillLoader().load_skill("researcher")
    query_prompt = loaded.render_system_prompt(section="Query Planning")
    assert "web search queries" in query_prompt
    assert "Every `key_findings` item MUST cite" not in query_prompt


def test_skills_api_endpoints() -> None:
    """GET /api/v1/skills and /api/v1/skills/{name} should return discovered skills."""
    client = TestClient(app)
    resp = client.get("/api/v1/skills")
    assert resp.status_code == 200
    assert len(resp.json()) >= 11

    detail = client.get("/api/v1/skills/seo")
    assert detail.status_code == 200
    assert detail.json()["meta"]["name"] == "seo"
