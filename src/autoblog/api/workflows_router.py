"""FastAPI router for starting, inspecting, and approving multi-agent blog workflows."""

import json

from fastapi import APIRouter, BackgroundTasks, HTTPException
from sqlmodel import Session, select

from autoblog.config.logging import get_logger
from autoblog.models.database import AgentExecutionLog, ArticleVersion, WorkflowRun, get_engine
from autoblog.orchestrator.graph import WorkflowOrchestrator
from autoblog.orchestrator.state import (
    BlogWorkflowState,
    CheckpointDecision,
    WorkflowRunDetail,
    WorkflowRunSummary,
    WorkflowStartRequest,
)

logger = get_logger(__name__)

router = APIRouter(prefix="/api/v1/workflows", tags=["Workflows"])


def _to_detail(run: WorkflowRun) -> WorkflowRunDetail:
    with Session(get_engine()) as session:
        logs = session.exec(
            select(AgentExecutionLog)
            .where(AgentExecutionLog.run_id == run.id)
            .order_by(AgentExecutionLog.created_at)
        ).all()
    return WorkflowRunDetail(
        id=run.id,
        topic=run.topic,
        status=run.status,
        current_stage=run.current_stage,
        total_tokens=run.total_tokens,
        total_cost_usd=run.total_cost_usd,
        error_message=run.error_message,
        state=json.loads(run.state_json or "{}"),
        logs=[
            {
                "agent_name": log.agent_name,
                "status": log.status,
                "total_tokens": log.total_tokens,
                "estimated_cost_usd": log.estimated_cost_usd,
                "duration_ms": log.duration_ms,
                "error": log.error,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ],
    )


@router.post("/start", response_model=WorkflowRunDetail)
async def start_workflow(payload: WorkflowStartRequest, background_tasks: BackgroundTasks) -> WorkflowRunDetail:
    """Start a new blog workflow in the background (poll GET /{run_id} for live stage progress)."""
    orchestrator = WorkflowOrchestrator()
    initial_state: BlogWorkflowState = {
        "topic": payload.topic,
        "target_audience": payload.target_audience,
        "tone": payload.tone,
        "keywords": payload.keywords,
        "target_word_count": payload.target_word_count,
        "max_sources": payload.max_sources,
        "platform": payload.platform,
        "model": payload.model,
    }
    try:
        run, state = orchestrator.create_pending_run(initial_state)
        background_tasks.add_task(orchestrator.execute_stage1, run.id, state)
        return _to_detail(run)
    except Exception as exc:
        logger.exception("Workflow start failed")
        raise HTTPException(status_code=502, detail=f"Workflow failed: {exc}") from exc


@router.get("", response_model=list[WorkflowRunSummary])
async def list_workflows() -> list[WorkflowRunSummary]:
    """List all persisted blog workflow runs."""
    with Session(get_engine()) as session:
        runs = session.exec(select(WorkflowRun).order_by(WorkflowRun.created_at.desc())).all()
    return [
        WorkflowRunSummary(
            id=r.id,
            topic=r.topic,
            status=r.status,
            current_stage=r.current_stage,
            total_tokens=r.total_tokens,
            total_cost_usd=r.total_cost_usd,
            created_at=r.created_at.isoformat(),
            updated_at=r.updated_at.isoformat(),
        )
        for r in runs
    ]


@router.get("/{run_id}", response_model=WorkflowRunDetail)
async def get_workflow(run_id: str) -> WorkflowRunDetail:
    """Fetch full workflow state, current checkpoint, and agent execution logs."""
    with Session(get_engine()) as session:
        run = session.get(WorkflowRun, run_id)
    if not run:
        raise HTTPException(status_code=404, detail="Workflow run not found")
    return _to_detail(run)


@router.get("/{run_id}/versions")
async def get_workflow_versions(run_id: str) -> list[dict]:
    """List saved article versions (drafts and final export) for a workflow run."""
    with Session(get_engine()) as session:
        versions = session.exec(
            select(ArticleVersion)
            .where(ArticleVersion.run_id == run_id)
            .order_by(ArticleVersion.version_number)
        ).all()
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "stage": v.stage,
            "title": v.title,
            "markdown": v.markdown,
            "seo": json.loads(v.seo_json or "{}"),
            "created_at": v.created_at.isoformat(),
        }
        for v in versions
    ]


@router.post("/{run_id}/approve", response_model=WorkflowRunDetail)
async def approve_checkpoint(
    run_id: str,
    decision: CheckpointDecision,
    background_tasks: BackgroundTasks,
) -> WorkflowRunDetail:
    """Approve or request revision at Checkpoint 1, 2, or 3 (runs next stage in the background)."""
    orchestrator = WorkflowOrchestrator()
    try:
        run, prev_status = orchestrator.mark_running_for_checkpoint(run_id, model=decision.model)
        if prev_status == "awaiting_checkpoint_3":
            run = await orchestrator.handle_checkpoint(
                run_id=run_id,
                approved=decision.approved,
                feedback=decision.feedback,
                platform=decision.platform,
                model=decision.model,
                assumed_status=prev_status,
            )
            return _to_detail(run)

        background_tasks.add_task(
            orchestrator.handle_checkpoint,
            run_id=run_id,
            approved=decision.approved,
            feedback=decision.feedback,
            platform=decision.platform,
            model=decision.model,
            assumed_status=prev_status,
        )
        return _to_detail(run)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Checkpoint handling failed")
        raise HTTPException(status_code=502, detail=f"Checkpoint failed: {exc}") from exc
