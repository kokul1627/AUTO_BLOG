"""FastAPI router exposing individual editorial agents for manual Swagger testing."""

from fastapi import APIRouter, HTTPException

from autoblog.agents.critic import CriticAgent, CriticReport, CriticRequest
from autoblog.agents.fact_checker import FactCheckReport, FactCheckRequest, FactCheckerAgent
from autoblog.agents.outline import ArticleOutline, OutlineAgent, OutlineRequest
from autoblog.agents.planner import ContentPlan, PlannerAgent, PlannerRequest
from autoblog.agents.publisher import PublishPackage, PublishRequest, PublisherAgent
from autoblog.agents.researcher import ResearchReport, ResearchRequest, ResearcherAgent
from autoblog.agents.seo import SEOAgent, SEOReport, SEORequest
from autoblog.agents.source_validator import (
    SourceValidationReport,
    SourceValidationRequest,
    SourceValidatorAgent,
)
from autoblog.agents.visual import VisualAgent, VisualReport, VisualRequest
from autoblog.agents.writer import ArticleDraft, WriterAgent, WriterRequest
from autoblog.config.logging import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/agents", tags=["Agents"])


@router.post("/researcher", response_model=ResearchReport)
async def run_researcher_agent(payload: ResearchRequest) -> ResearchReport:
    """Run the Researcher Agent to plan queries, fetch web sources, and synthesize findings."""
    agent = ResearcherAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Researcher agent failed")
        raise HTTPException(status_code=502, detail=f"Researcher agent failed: {exc}") from exc


@router.post("/source-validator", response_model=SourceValidationReport)
async def run_source_validator_agent(payload: SourceValidationRequest) -> SourceValidationReport:
    """Run the Source Validator Agent to score credibility/relevance and filter sources."""
    agent = SourceValidatorAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Source Validator agent failed")
        raise HTTPException(status_code=502, detail=f"Source Validator agent failed: {exc}") from exc


@router.post("/planner", response_model=ContentPlan)
async def run_planner_agent(payload: PlannerRequest) -> ContentPlan:
    """Run the Planner Agent to define editorial angle, thesis, takeaways, and guardrails."""
    agent = PlannerAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Planner agent failed")
        raise HTTPException(status_code=502, detail=f"Planner agent failed: {exc}") from exc


@router.post("/outline", response_model=ArticleOutline)
async def run_outline_agent(payload: OutlineRequest) -> ArticleOutline:
    """Run the Outline Agent to generate a word-budgeted, source-mapped H2/H3 outline."""
    agent = OutlineAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Outline agent failed")
        raise HTTPException(status_code=502, detail=f"Outline agent failed: {exc}") from exc


@router.post("/writer", response_model=ArticleDraft)
async def run_writer_agent(payload: WriterRequest) -> ArticleDraft:
    """Run the Writer Agent to draft all outline sections (parallel or sequential)."""
    agent = WriterAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Writer agent failed")
        raise HTTPException(status_code=502, detail=f"Writer agent failed: {exc}") from exc


@router.post("/fact-checker", response_model=FactCheckReport)
async def run_fact_checker_agent(payload: FactCheckRequest) -> FactCheckReport:
    """Run the Fact-Checker Agent to verify claims against grounded sources and guardrails."""
    agent = FactCheckerAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Fact-Checker agent failed")
        raise HTTPException(status_code=502, detail=f"Fact-Checker agent failed: {exc}") from exc


@router.post("/critic", response_model=CriticReport)
async def run_critic_agent(payload: CriticRequest) -> CriticReport:
    """Run the Critic Agent to review editorial quality, flow, and thesis alignment."""
    agent = CriticAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Critic agent failed")
        raise HTTPException(status_code=502, detail=f"Critic agent failed: {exc}") from exc


@router.post("/seo", response_model=SEOReport)
async def run_seo_agent(payload: SEORequest) -> SEOReport:
    """Run the SEO Agent to generate title, meta description, slug, and keyword recommendations."""
    agent = SEOAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("SEO agent failed")
        raise HTTPException(status_code=502, detail=f"SEO agent failed: {exc}") from exc


@router.post("/visual", response_model=VisualReport)
async def run_visual_agent(payload: VisualRequest) -> VisualReport:
    """Run the Visual Agent to generate hero image prompts, stock queries, and Mermaid diagrams."""
    agent = VisualAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Visual agent failed")
        raise HTTPException(status_code=502, detail=f"Visual agent failed: {exc}") from exc


@router.post("/publisher", response_model=PublishPackage)
async def run_publisher_agent(payload: PublishRequest) -> PublishPackage:
    """Run the Publisher Agent to format Markdown/HTML export and pre-publish checklist."""
    agent = PublisherAgent()
    try:
        return await agent.run(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Publisher agent failed")
        raise HTTPException(status_code=502, detail=f"Publisher agent failed: {exc}") from exc
