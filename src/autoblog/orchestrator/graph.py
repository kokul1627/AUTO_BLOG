"""LangGraph multi-agent orchestrator with SQLite state persistence and 3 human checkpoints."""

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from langgraph.graph import END, StateGraph
from sqlmodel import Session

from autoblog.agents.critic import CriticAgent, CriticRequest
from autoblog.agents.fact_checker import FactCheckRequest, FactCheckerAgent
from autoblog.agents.outline import OutlineAgent, OutlineRequest
from autoblog.agents.planner import PlannerAgent, PlannerRequest
from autoblog.agents.publisher import PublishRequest, PublisherAgent
from autoblog.agents.researcher import ResearchRequest, ResearcherAgent, SourceItem
from autoblog.agents.seo import SEOAgent, SEORequest
from autoblog.agents.source_validator import SourceValidationRequest, SourceValidatorAgent
from autoblog.agents.visual import VisualAgent, VisualRequest
from autoblog.agents.writer import WriterAgent, WriterRequest
from autoblog.config.logging import get_logger
from autoblog.models.database import (
    AgentExecutionLog,
    ArticleVersion,
    WorkflowRun,
    get_engine,
    get_next_version_number,
)
from autoblog.orchestrator.state import BlogWorkflowState

logger = get_logger(__name__)


def _log_agent_execution(
    run_id: str,
    agent_name: str,
    usage: dict[str, Any] | None,
    duration_ms: int,
    status: str = "success",
    error: str | None = None,
) -> None:
    """Persist per-agent telemetry and accumulate totals on WorkflowRun."""
    u = usage or {}
    prompt_t = int(u.get("prompt_tokens", 0))
    completion_t = int(u.get("completion_tokens", 0))
    total_t = int(u.get("total_tokens", 0))
    cost = float(u.get("estimated_cost_usd", 0.0))

    with Session(get_engine()) as session:
        session.add(
            AgentExecutionLog(
                run_id=run_id,
                agent_name=agent_name,
                status=status,
                prompt_tokens=prompt_t,
                completion_tokens=completion_t,
                total_tokens=total_t,
                estimated_cost_usd=cost,
                duration_ms=duration_ms,
                error=error,
            )
        )
        run = session.get(WorkflowRun, run_id)
        if run:
            run.total_tokens += total_t
            run.total_cost_usd = round(run.total_cost_usd + cost, 6)
            run.updated_at = datetime.now(timezone.utc)
            session.add(run)
        session.commit()


def _persist_progress(run_id: str, current_stage: str, state: BlogWorkflowState, updates: dict[str, Any]) -> None:
    """Save intermediate node outputs to SQLite so progress is visible live and never lost."""
    merged = {**state, **updates, "current_stage": current_stage}
    with Session(get_engine()) as session:
        run = session.get(WorkflowRun, run_id)
        if run:
            run.current_stage = current_stage
            run.state_json = json.dumps(merged)
            run.updated_at = datetime.now(timezone.utc)
            session.add(run)
            session.commit()


async def _run_logged(
    run_id: str,
    agent_name: str,
    coro_fn: Callable[[], Awaitable[Any]],
) -> dict[str, Any]:
    """Execute an agent call, measure latency, and log usage or failure."""
    start = time.perf_counter()
    try:
        result = await coro_fn()
        duration_ms = int((time.perf_counter() - start) * 1000)
        data = result.model_dump()
        _log_agent_execution(run_id, agent_name, data.get("usage"), duration_ms)
        return data
    except Exception as exc:
        duration_ms = int((time.perf_counter() - start) * 1000)
        _log_agent_execution(run_id, agent_name, None, duration_ms, status="failed", error=str(exc))
        raise


# --- Stage 1 Nodes (Research -> Validate -> Plan -> Outline) ---

async def _research_node(state: BlogWorkflowState) -> dict[str, Any]:
    req = ResearchRequest(
        topic=state["topic"],
        target_audience=state["target_audience"],
        keywords=state.get("keywords", []),
        max_sources=state.get("max_sources", 5),
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "researcher_agent", lambda: ResearcherAgent().run(req))
    updates = {"research": data, "current_stage": "researcher"}
    _persist_progress(state["run_id"], "researcher", state, updates)
    return updates


async def _validate_node(state: BlogWorkflowState) -> dict[str, Any]:
    sources = [SourceItem(**s) for s in state["research"]["sources"]]
    req = SourceValidationRequest(
        topic=state["topic"],
        target_audience=state["target_audience"],
        sources=sources,
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "source_validator_agent", lambda: SourceValidatorAgent().run(req))
    updates = {"validation": data, "current_stage": "source_validator"}
    _persist_progress(state["run_id"], "source_validator", state, updates)
    return updates


async def _plan_node(state: BlogWorkflowState) -> dict[str, Any]:
    approved = state["validation"]["approved_sources"] or state["research"]["sources"]
    titles = [f"{s['id']}: {s['title']}" for s in approved]
    req = PlannerRequest(
        topic=state["topic"],
        target_audience=state["target_audience"],
        tone=state["tone"],
        target_word_count=state["target_word_count"],
        key_findings=state["research"]["key_findings"],
        knowledge_gaps=state["research"]["knowledge_gaps"],
        approved_source_titles=titles,
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "planner_agent", lambda: PlannerAgent().run(req))
    updates = {"plan": data, "current_stage": "planner"}
    _persist_progress(state["run_id"], "planner", state, updates)
    return updates


async def _outline_node(state: BlogWorkflowState) -> dict[str, Any]:
    plan = state["plan"]
    req = OutlineRequest(
        working_title=plan["working_title"],
        angle=plan["angle"],
        thesis=plan["thesis"],
        reader_persona=plan["reader_persona"],
        tone=plan["tone"],
        target_word_count=plan["target_word_count"],
        key_takeaways=plan["key_takeaways"],
        guardrails=plan["guardrails"],
        key_findings=state["research"]["key_findings"],
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "outline_agent", lambda: OutlineAgent().run(req))
    return {
        "outline": data,
        "current_stage": "checkpoint_1",
        "status": "awaiting_checkpoint_1",
    }


# --- Stage 2 Nodes (Write -> Fact-Check -> Critic -> SEO -> Visual) ---

async def _write_node(state: BlogWorkflowState) -> dict[str, Any]:
    plan = state["plan"]
    outline = state["outline"]
    guardrails = list(plan.get("guardrails", []))
    if state.get("human_feedback"):
        guardrails.append(f"Human revision request: {state['human_feedback']}")

    model_name = state.get("model") or ""
    req = WriterRequest(
        title=outline["title"],
        angle=plan["angle"],
        thesis=plan["thesis"],
        tone=plan["tone"],
        guardrails=guardrails,
        sections=outline["sections"],
        sources=[SourceItem(**s) for s in state["research"]["sources"]],
        parallel=not model_name.startswith("ollama/"),
        single_pass=True,
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "writer_agent", lambda: WriterAgent().run(req))
    updates = {
        "draft": data,
        "revision_count": state.get("revision_count", 0) + 1,
        "current_stage": "writer",
    }
    _persist_progress(state["run_id"], "writer", state, updates)
    return updates


async def _fact_check_node(state: BlogWorkflowState) -> dict[str, Any]:
    req = FactCheckRequest(
        full_markdown=state["draft"]["full_markdown"],
        sources=[SourceItem(**s) for s in state["research"]["sources"]],
        guardrails=state["plan"].get("guardrails", []),
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "fact_checker_agent", lambda: FactCheckerAgent().run(req))
    updates = {"fact_check": data, "current_stage": "fact_checker"}
    _persist_progress(state["run_id"], "fact_checker", state, updates)
    return updates


async def _critic_node(state: BlogWorkflowState) -> dict[str, Any]:
    plan = state["plan"]
    req = CriticRequest(
        title=state["draft"]["title"],
        thesis=plan["thesis"],
        reader_persona=plan["reader_persona"],
        tone=plan["tone"],
        full_markdown=state["draft"]["full_markdown"],
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "critic_agent", lambda: CriticAgent().run(req))
    updates = {"critic": data, "current_stage": "critic"}
    _persist_progress(state["run_id"], "critic", state, updates)
    return updates


def _route_after_critic(state: BlogWorkflowState) -> str:
    """Allow at most 1 automatic revision on cloud models (skip auto-loop on local Ollama)."""
    model_name = state.get("model") or ""
    if model_name.startswith("ollama/"):
        return "proceed"

    fc_passed = state.get("fact_check", {}).get("passed", True)
    critic_passed = state.get("critic", {}).get("passed", True)
    revisions = state.get("revision_count", 1)

    if (not fc_passed or not critic_passed) and revisions < 2:
        logger.info("Quality gate triggered revision (revision_count=%d)", revisions)
        return "revise"
    return "proceed"


async def _seo_and_visual_node(state: BlogWorkflowState) -> dict[str, Any]:
    """Run SEO and Visual agents concurrently."""
    seo_req = SEORequest(
        title=state["draft"]["title"],
        full_markdown=state["draft"]["full_markdown"],
        target_keywords=state.get("keywords", []),
        model=state.get("model"),
    )
    visual_req = VisualRequest(
        title=state["draft"]["title"],
        full_markdown=state["draft"]["full_markdown"],
        model=state.get("model"),
    )
    seo_data, visual_data = await asyncio.gather(
        _run_logged(state["run_id"], "seo_agent", lambda: SEOAgent().run(seo_req)),
        _run_logged(state["run_id"], "visual_agent", lambda: VisualAgent().run(visual_req)),
    )
    return {
        "seo": seo_data,
        "visual": visual_data,
        "current_stage": "checkpoint_2",
        "status": "awaiting_checkpoint_2",
    }


# --- Stage 3 Node (Publisher Prep -> Checkpoint 3) ---

async def _publish_prep_node(state: BlogWorkflowState) -> dict[str, Any]:
    seo = state["seo"]
    req = PublishRequest(
        title=seo["seo_title"],
        slug=seo["slug"],
        meta_description=seo["meta_description"],
        tags=[seo["primary_keyword"], *seo["secondary_keywords"][:3]],
        full_markdown=state["draft"]["full_markdown"],
        platform=state.get("platform", "markdown"),
        approved_for_publish=False,
        model=state.get("model"),
    )
    data = await _run_logged(state["run_id"], "publisher_agent", lambda: PublisherAgent().run(req))
    return {
        "publish_package": data,
        "current_stage": "checkpoint_3",
        "status": "awaiting_checkpoint_3",
    }


def _build_stage1_graph():
    g = StateGraph(BlogWorkflowState)
    g.add_node("researcher", _research_node)
    g.add_node("source_validator", _validate_node)
    g.add_node("planner", _plan_node)
    g.add_node("outline", _outline_node)
    g.set_entry_point("researcher")
    g.add_edge("researcher", "source_validator")
    g.add_edge("source_validator", "planner")
    g.add_edge("planner", "outline")
    g.add_edge("outline", END)
    return g.compile()


def _build_stage2_graph():
    g = StateGraph(BlogWorkflowState)
    g.add_node("writer", _write_node)
    g.add_node("fact_checker", _fact_check_node)
    g.add_node("critic", _critic_node)
    g.add_node("seo_visual", _seo_and_visual_node)
    g.set_entry_point("writer")
    g.add_edge("writer", "fact_checker")
    g.add_edge("fact_checker", "critic")
    g.add_conditional_edges(
        "critic",
        _route_after_critic,
        {"revise": "writer", "proceed": "seo_visual"},
    )
    g.add_edge("seo_visual", END)
    return g.compile()


def _build_stage3_graph():
    g = StateGraph(BlogWorkflowState)
    g.add_node("publisher", _publish_prep_node)
    g.set_entry_point("publisher")
    g.add_edge("publisher", END)
    return g.compile()


class WorkflowOrchestrator:
    """Coordinates the 3-stage LangGraph pipeline with SQLite persistence & human checkpoints."""

    def __init__(self) -> None:
        self._stage1 = _build_stage1_graph()
        self._stage2 = _build_stage2_graph()
        self._stage3 = _build_stage3_graph()

    def _save_run_state(self, run_id: str, state: BlogWorkflowState) -> WorkflowRun:
        with Session(get_engine()) as session:
            run = session.get(WorkflowRun, run_id)
            if not run:
                raise ValueError(f"WorkflowRun {run_id} not found")
            run.status = state.get("status", run.status)
            run.current_stage = state.get("current_stage", run.current_stage)
            run.state_json = json.dumps(state)
            run.updated_at = datetime.now(timezone.utc)
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def _save_article_version(
        self,
        run_id: str,
        stage: str,
        title: str,
        markdown: str,
        seo: dict | None = None,
    ) -> None:
        with Session(get_engine()) as session:
            ver = get_next_version_number(session, run_id)
            session.add(
                ArticleVersion(
                    run_id=run_id,
                    version_number=ver,
                    stage=stage,
                    title=title,
                    markdown=markdown,
                    seo_json=json.dumps(seo or {}),
                )
            )
            session.commit()

    def create_pending_run(self, initial_state: BlogWorkflowState) -> tuple[WorkflowRun, BlogWorkflowState]:
        """Create a DB record in 'running' status so BackgroundTasks can execute Stage 1."""
        run = WorkflowRun(
            topic=initial_state["topic"],
            target_audience=initial_state["target_audience"],
            tone=initial_state["tone"],
            target_word_count=initial_state["target_word_count"],
            status="running",
            current_stage="researcher",
        )
        with Session(get_engine()) as session:
            session.add(run)
            session.commit()
            session.refresh(run)

        initial_state["run_id"] = run.id
        initial_state["revision_count"] = 0
        self._save_run_state(run.id, initial_state)
        return run, initial_state

    async def execute_stage1(self, run_id: str, initial_state: BlogWorkflowState) -> WorkflowRun:
        """Execute Stage 1 up to Human Checkpoint #1."""
        try:
            config = {
                "run_name": "autoblog-stage1-research-outline",
                "tags": ["stage1", "autoblog"],
                "metadata": {"run_id": run_id, "topic": initial_state.get("topic", "")},
            }
            final_state = await self._stage1.ainvoke(initial_state, config=config)
            return self._save_run_state(run_id, final_state)
        except Exception as exc:
            logger.exception("Stage 1 failed for run_id=%s", run_id)
            with Session(get_engine()) as session:
                db_run = session.get(WorkflowRun, run_id)
                if db_run:
                    db_run.status = "failed"
                    db_run.error_message = str(exc)
                    db_run.updated_at = datetime.now(timezone.utc)
                    session.add(db_run)
                    session.commit()
            raise

    async def start(self, initial_state: BlogWorkflowState) -> WorkflowRun:
        """Create DB record and run Stage 1 synchronously up to Human Checkpoint #1."""
        run, state = self.create_pending_run(initial_state)
        return await self.execute_stage1(run.id, state)

    def mark_running_for_checkpoint(
        self,
        run_id: str,
        model: str | None = None,
    ) -> tuple[WorkflowRun, str]:
        """Validate run is at a checkpoint (or failed) and mark it 'running' before background execution."""
        with Session(get_engine()) as session:
            run = session.get(WorkflowRun, run_id)
            if not run:
                raise ValueError(f"WorkflowRun {run_id} not found")
            state: BlogWorkflowState = json.loads(run.state_json)
            prev_status = run.status

            if prev_status == "failed":
                if state.get("publish_package"):
                    prev_status = "awaiting_checkpoint_3"
                elif state.get("visual"):
                    prev_status = "awaiting_checkpoint_2"
                elif state.get("outline"):
                    prev_status = "awaiting_checkpoint_1"

            if prev_status not in ("awaiting_checkpoint_1", "awaiting_checkpoint_2", "awaiting_checkpoint_3"):
                raise ValueError(f"Workflow is in status '{run.status}' and not awaiting a checkpoint.")

            if model:
                state["model"] = model
            run.status = "running"
            run.error_message = None
            run.state_json = json.dumps(state)
            run.updated_at = datetime.now(timezone.utc)
            session.add(run)
            session.commit()
            session.refresh(run)
            return run, prev_status

    async def handle_checkpoint(
        self,
        run_id: str,
        approved: bool,
        feedback: str | None = None,
        platform: str | None = None,
        model: str | None = None,
        assumed_status: str | None = None,
    ) -> WorkflowRun:
        """Process a human approval/revision decision at Checkpoint 1, 2, or 3 (or retry failed)."""
        with Session(get_engine()) as session:
            run = session.get(WorkflowRun, run_id)
            if not run:
                raise ValueError(f"WorkflowRun {run_id} not found")
            state: BlogWorkflowState = json.loads(run.state_json)
            status = assumed_status or run.status

        if platform:
            state["platform"] = platform  # type: ignore[typeddict-item]
        if feedback:
            state["human_feedback"] = feedback
        if model:
            state["model"] = model

        # Allow recovering a failed run from its last completed checkpoint
        if status == "failed":
            if state.get("publish_package"):
                status = "awaiting_checkpoint_3"
            elif state.get("visual"):
                status = "awaiting_checkpoint_2"
            elif state.get("outline"):
                status = "awaiting_checkpoint_1"

        try:
            if status == "awaiting_checkpoint_1":
                if approved:
                    state["checkpoint_1_approved"] = True
                    state["human_feedback"] = None
                    config = {
                        "run_name": "autoblog-stage2-write-quality-seo",
                        "tags": ["stage2", "autoblog"],
                        "metadata": {"run_id": run_id, "topic": state.get("topic", "")},
                    }
                    final_state = await self._stage2.ainvoke(state, config=config)
                    self._save_article_version(
                        run_id=run_id,
                        stage="draft",
                        title=final_state["draft"]["title"],
                        markdown=final_state["draft"]["full_markdown"],
                        seo=final_state.get("seo"),
                    )
                    return self._save_run_state(run_id, final_state)
                # Re-run outline with feedback
                state["outline"] = (await _outline_node(state))["outline"]
                state["status"] = "awaiting_checkpoint_1"
                state["current_stage"] = "checkpoint_1"
                return self._save_run_state(run_id, state)

            if status == "awaiting_checkpoint_2":
                if approved:
                    state["checkpoint_2_approved"] = True
                    state["human_feedback"] = None
                    config = {
                        "run_name": "autoblog-stage3-publish-prep",
                        "tags": ["stage3", "autoblog"],
                        "metadata": {"run_id": run_id, "topic": state.get("topic", "")},
                    }
                    final_state = await self._stage3.ainvoke(state, config=config)
                    return self._save_run_state(run_id, final_state)
                # Re-run Stage 2 with feedback
                config = {
                    "run_name": "autoblog-stage2-revision",
                    "tags": ["stage2", "revision", "autoblog"],
                    "metadata": {"run_id": run_id, "topic": state.get("topic", "")},
                }
                final_state = await self._stage2.ainvoke(state, config=config)
                self._save_article_version(
                    run_id=run_id,
                    stage="revised_draft",
                    title=final_state["draft"]["title"],
                    markdown=final_state["draft"]["full_markdown"],
                    seo=final_state.get("seo"),
                )
                return self._save_run_state(run_id, final_state)

            if status == "awaiting_checkpoint_3":
                if approved:
                    state["checkpoint_3_approved"] = True
                    state["status"] = "completed"
                    state["current_stage"] = "completed"
                    if "publish_package" in state:
                        state["publish_package"]["ready_to_publish"] = True
                    self._save_article_version(
                        run_id=run_id,
                        stage="final",
                        title=state["seo"]["seo_title"],
                        markdown=state["publish_package"]["formatted_content"],
                        seo=state.get("seo"),
                    )
                else:
                    state["status"] = "awaiting_checkpoint_2"
                    state["current_stage"] = "checkpoint_2"
                return self._save_run_state(run_id, state)

            raise ValueError(f"Workflow is in status '{status}' and not awaiting a checkpoint.")
        except Exception as exc:
            with Session(get_engine()) as session:
                db_run = session.get(WorkflowRun, run_id)
                if db_run:
                    db_run.status = "failed"
                    db_run.error_message = str(exc)
                    db_run.updated_at = datetime.now(timezone.utc)
                    session.add(db_run)
                    session.commit()
            raise
