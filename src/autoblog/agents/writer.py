"""Writer Agent — drafts blog sections in parallel or sequentially with scoped source context."""

import asyncio

from pydantic import BaseModel, Field

from autoblog.agents.base import accumulate_usage
from autoblog.agents.outline import OutlineSection
from autoblog.agents.researcher import SourceItem
from autoblog.llm.client import LLMUsage
from autoblog.skills.runner import SkillRunner


class WriterRequest(BaseModel):
    """Input payload for the Writer Agent."""

    title: str = Field(..., min_length=3)
    angle: str
    thesis: str
    tone: str = Field(default="practical, authoritative, and engineering-focused")
    guardrails: list[str] = Field(default_factory=list)
    sections: list[OutlineSection] = Field(..., min_length=1)
    sources: list[SourceItem] = Field(default_factory=list)
    parallel: bool = Field(default=True, description="Draft sections concurrently via asyncio.gather (used when single_pass=False).")
    single_pass: bool = Field(default=True, description="Draft the full article in 1 fast LLM call.")
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class DraftSection(BaseModel):
    """A drafted Markdown section."""

    section_id: str
    heading: str
    markdown: str
    word_count: int
    cited_sources: list[str]


class _SectionLLMOutput(BaseModel):
    """Internal LLM output schema for a single section."""

    markdown: str = Field(..., description="Complete Markdown for this section starting with '## <Heading>'.")
    cited_sources: list[str] = Field(
        default_factory=list,
        description="Source IDs actually cited in this section (e.g. ['S1', 'S3']).",
    )


class _SinglePassLLMOutput(BaseModel):
    """Internal LLM output schema for fast single-pass drafting."""

    body_markdown: str = Field(
        ...,
        description="Complete article body in Markdown covering all outline sections with '## Heading' headers.",
    )
    cited_sources: list[str] = Field(
        default_factory=list,
        description="All source IDs cited in the article (e.g. ['S1', 'S2']).",
    )


class ArticleDraft(BaseModel):
    """Assembled multi-section blog draft."""

    title: str
    sections: list[DraftSection]
    full_markdown: str
    total_word_count: int
    usage: LLMUsage


class WriterAgent(SkillRunner):
    """Drafts article sections using skills/writer/SKILL.md + references/style-guide.md."""

    name = "writer_agent"

    def _select_section_sources(
        self,
        assigned_ids: list[str],
        all_sources: list[SourceItem],
    ) -> str:
        """Filter sources to only those assigned to this section."""
        if not all_sources:
            return "No external sources provided."

        by_id = {s.id: s for s in all_sources}
        selected = [by_id[sid] for sid in assigned_ids if sid in by_id]
        if not selected:
            selected = all_sources

        return "\n\n".join(
            f"[{s.id}] {s.title} ({s.url})\nExcerpt: {s.snippet[:600]}"
            for s in selected
        )

    async def _write_section(
        self,
        section: OutlineSection,
        request: WriterRequest,
    ) -> tuple[DraftSection, LLMUsage]:
        """Draft a single section with only its relevant sources and guardrails."""
        scoped_sources = self._select_section_sources(section.assigned_sources, request.sources)
        subheadings = "\n".join(f"- ### {h}" for h in section.subheadings) or "None"
        key_points = "\n".join(f"- {p}" for p in section.key_points)
        guardrails = "\n".join(f"- {g}" for g in request.guardrails) or "None"

        user_prompt = (
            f"Article Title: {request.title}\n"
            f"Editorial Angle: {request.angle}\n"
            f"Thesis: {request.thesis}\n"
            f"Tone: {request.tone}\n\n"
            f"--- YOUR ASSIGNED SECTION ---\n"
            f"Heading: {section.heading}\n"
            f"Target Word Count: ~{section.target_words} words\n"
            f"Subheadings:\n{subheadings}\n"
            f"Key Points to Cover:\n{key_points}\n\n"
            f"Guardrails:\n{guardrails}\n\n"
            f"Scoped Sources:\n{scoped_sources}"
        )

        parsed, usage = await self.run_skill(
            skill_name="writer",
            section="Section Pass",
            user_prompt=user_prompt,
            output_schema=_SectionLLMOutput,
            model=request.model,
        )

        word_count = len(parsed.markdown.split())
        draft = DraftSection(
            section_id=section.section_id,
            heading=section.heading,
            markdown=parsed.markdown.strip(),
            word_count=word_count,
            cited_sources=parsed.cited_sources,
        )
        return draft, usage

    async def _write_single_pass(self, request: WriterRequest) -> ArticleDraft:
        """Draft all outline sections in one cohesive LLM call for maximum speed."""
        outline_blocks = "\n\n".join(
            f"## {sec.heading} (~{sec.target_words} words)\n"
            f"Subheadings: {', '.join(sec.subheadings) or 'None'}\n"
            f"Key Points: {'; '.join(sec.key_points)}\n"
            f"Assigned Sources: {', '.join(sec.assigned_sources) or 'Any'}"
            for sec in request.sections
        )
        sources_block = "\n\n".join(
            f"[{s.id}] {s.title} ({s.url})\nExcerpt: {s.snippet[:500]}"
            for s in request.sources
        ) or "No external sources provided."
        guardrails = "\n".join(f"- {g}" for g in request.guardrails) or "None"

        user_prompt = (
            f"Article Title: {request.title}\n"
            f"Editorial Angle: {request.angle}\n"
            f"Thesis: {request.thesis}\n"
            f"Tone: {request.tone}\n\n"
            f"Outline:\n{outline_blocks}\n\n"
            f"Guardrails:\n{guardrails}\n\n"
            f"Grounded Sources:\n{sources_block}"
        )

        parsed, usage = await self.run_skill(
            skill_name="writer",
            section="Single Pass",
            user_prompt=user_prompt,
            output_schema=_SinglePassLLMOutput,
            model=request.model,
        )

        body = parsed.body_markdown.strip()
        full_markdown = f"# {request.title}\n\n{body}"
        total_words = len(body.split())
        summary_section = DraftSection(
            section_id="full_article",
            heading=request.title,
            markdown=body,
            word_count=total_words,
            cited_sources=parsed.cited_sources,
        )
        return ArticleDraft(
            title=request.title,
            sections=[summary_section],
            full_markdown=full_markdown,
            total_word_count=total_words,
            usage=usage,
        )

    async def run(self, request: WriterRequest) -> ArticleDraft:
        """Draft all sections (single-pass by default, or per-section) and assemble the article."""
        if request.single_pass:
            return await self._write_single_pass(request)

        if request.parallel:
            results = await asyncio.gather(
                *(self._write_section(sec, request) for sec in request.sections)
            )
        else:
            results = []
            for sec in request.sections:
                results.append(await self._write_section(sec, request))

        draft_sections = [r[0] for r in results]
        usages = [r[1] for r in results]

        body = "\n\n".join(sec.markdown for sec in draft_sections)
        full_markdown = f"# {request.title}\n\n{body}"
        total_words = sum(sec.word_count for sec in draft_sections)

        return ArticleDraft(
            title=request.title,
            sections=draft_sections,
            full_markdown=full_markdown,
            total_word_count=total_words,
            usage=accumulate_usage(usages),
        )
