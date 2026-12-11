"""Researcher Agent — gathers and synthesizes grounded web sources for a blog topic."""

from pydantic import BaseModel, Field

from autoblog.agents.base import accumulate_usage
from autoblog.config.logging import get_logger
from autoblog.integrations.search.tavily import SearchResult, TavilySearchClient
from autoblog.llm.client import LLMClient, LLMUsage
from autoblog.skills.runner import SkillRunner

logger = get_logger(__name__)

MAX_SNIPPET_CHARS = 800


class ResearchRequest(BaseModel):
    """Input configuration for the Researcher Agent."""

    topic: str = Field(..., min_length=3, examples=["Multi-Agent AI Workflows in Production"])
    target_audience: str = Field(
        default="software developers and AI builders",
        examples=["backend engineers"],
    )
    keywords: list[str] = Field(
        default_factory=list,
        examples=[["LangGraph", "context engineering", "human-in-the-loop"]],
    )
    max_sources: int = Field(default=5, ge=2, le=10)
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class _SearchQueryPlan(BaseModel):
    """Internal schema for Step 1: search query generation."""

    queries: list[str] = Field(..., min_length=1, max_length=3)


class SourceItem(BaseModel):
    """A single grounded reference source with its relevance note."""

    id: str = Field(..., description="Short citation ID like S1, S2.")
    title: str
    url: str
    snippet: str
    relevance_note: str


class _SynthesisOutput(BaseModel):
    """Internal schema for Step 3: grounded synthesis."""

    relevance_notes: dict[str, str] = Field(
        ...,
        description="Map of source ID (e.g. 'S1') to a 1-sentence note on why it matters.",
    )
    key_findings: list[str] = Field(
        ...,
        description="Actionable facts or insights grounded in the sources, citing [S1], [S2], etc.",
    )
    knowledge_gaps: list[str] = Field(
        default_factory=list,
        description="Important angles not well covered by the retrieved sources.",
    )


class ResearchReport(BaseModel):
    """Final structured output of the Researcher Agent."""

    topic: str
    search_queries: list[str]
    sources: list[SourceItem]
    key_findings: list[str]
    knowledge_gaps: list[str]
    usage: LLMUsage


class ResearcherAgent(SkillRunner):
    """Plans web searches, trims retrieved context, and synthesizes via skills/researcher/SKILL.md."""

    name = "researcher_agent"

    def __init__(
        self,
        llm_client: LLMClient | None = None,
        search_client: TavilySearchClient | None = None,
    ) -> None:
        super().__init__(llm_client=llm_client)
        self.search_client = search_client or TavilySearchClient()

    def _format_context_block(self, results: list[SearchResult]) -> tuple[str, list[tuple[str, SearchResult]]]:
        """Trim each search result and assign stable [S1..SN] citation IDs."""
        indexed: list[tuple[str, SearchResult]] = []
        blocks: list[str] = []

        for idx, item in enumerate(results, start=1):
            sid = f"S{idx}"
            trimmed = item.content.strip().replace("\n", " ")[:MAX_SNIPPET_CHARS]
            indexed.append((sid, item))
            blocks.append(f"[{sid}] Title: {item.title}\nURL: {item.url}\nExcerpt: {trimmed}")

        return "\n\n".join(blocks), indexed

    async def run(self, request: ResearchRequest) -> ResearchReport:
        """Execute the 3-step grounded research workflow."""
        usages: list[LLMUsage] = []

        # Step 1: Query Planning via skills/researcher/SKILL.md (## Query Planning)
        query_user = (
            f"Topic: {request.topic}\n"
            f"Target Audience: {request.target_audience}\n"
            f"Keywords: {', '.join(request.keywords) if request.keywords else 'None'}"
        )
        query_plan, u1 = await self.run_skill(
            skill_name="researcher",
            section="Query Planning",
            user_prompt=query_user,
            output_schema=_SearchQueryPlan,
            model=request.model,
        )
        usages.append(u1)

        # Step 2: Retrieve & Deduplicate Web Sources
        seen_urls: dict[str, SearchResult] = {}
        for q in query_plan.queries:
            hits = await self.search_client.search(query=q, max_results=request.max_sources)
            for hit in hits:
                existing = seen_urls.get(hit.url)
                if existing is None or hit.score > existing.score:
                    seen_urls[hit.url] = hit

        top_results = sorted(seen_urls.values(), key=lambda r: r.score, reverse=True)[: request.max_sources]
        if not top_results:
            raise ValueError("Web search returned 0 usable sources for this topic.")

        context_block, indexed = self._format_context_block(top_results)

        # Step 3: Grounded Synthesis via skills/researcher/SKILL.md (## Grounded Synthesis)
        synth_user = (
            f"Topic: {request.topic}\n"
            f"Target Audience: {request.target_audience}\n\n"
            f"Retrieved Sources:\n{context_block}"
        )
        synthesis, u2 = await self.run_skill(
            skill_name="researcher",
            section="Grounded Synthesis",
            user_prompt=synth_user,
            output_schema=_SynthesisOutput,
            model=request.model,
        )
        usages.append(u2)

        sources = [
            SourceItem(
                id=sid,
                title=item.title,
                url=item.url,
                snippet=item.content[:MAX_SNIPPET_CHARS],
                relevance_note=synthesis.relevance_notes.get(sid, "Relevant reference source."),
            )
            for sid, item in indexed
        ]

        return ResearchReport(
            topic=request.topic,
            search_queries=query_plan.queries,
            sources=sources,
            key_findings=synthesis.key_findings,
            knowledge_gaps=synthesis.knowledge_gaps,
            usage=accumulate_usage(usages),
        )
