"""Shared typed state schema and API payloads for the LangGraph workflow."""

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field

from autoblog.agents.publisher import PlatformType


class BlogWorkflowState(TypedDict, total=False):
    """Typed shared state passed between LangGraph agent nodes."""

    run_id: str
    topic: str
    target_audience: str
    tone: str
    keywords: list[str]
    target_word_count: int
    max_sources: int
    platform: PlatformType
    model: str | None

    # Outputs accumulated across stages (serialized dicts for clean JSON persistence)
    research: dict[str, Any]
    validation: dict[str, Any]
    plan: dict[str, Any]
    outline: dict[str, Any]
    draft: dict[str, Any]
    fact_check: dict[str, Any]
    critic: dict[str, Any]
    seo: dict[str, Any]
    visual: dict[str, Any]
    publish_package: dict[str, Any]

    # Revision & human-in-the-loop control
    revision_count: int
    checkpoint_1_approved: bool
    checkpoint_2_approved: bool
    checkpoint_3_approved: bool
    human_feedback: str | None
    current_stage: str
    status: str


class WorkflowStartRequest(BaseModel):
    """Request body to start a new end-to-end AutoBlog AI workflow."""

    topic: str = Field(..., min_length=3, examples=["Multi-Agent AI Workflows in Production"])
    target_audience: str = Field(
        default="software developers and AI builders",
        examples=["backend engineers"],
    )
    tone: str = Field(
        default="practical, authoritative, and engineering-focused",
    )
    keywords: list[str] = Field(
        default_factory=list,
        examples=[["LangGraph", "context engineering", "human-in-the-loop"]],
    )
    target_word_count: int = Field(default=1500, ge=500, le=5000)
    max_sources: int = Field(default=5, ge=2, le=10)
    platform: PlatformType = Field(default="markdown")
    model: str | None = Field(default=None, description="Optional LiteLLM model override.")


class CheckpointDecision(BaseModel):
    """Human decision submitted at Checkpoint 1, 2, or 3."""

    approved: bool = Field(..., description="True to advance to the next stage; False to request revision.")
    feedback: str | None = Field(
        default=None,
        description="Optional revision instructions when approved=False.",
    )
    platform: PlatformType | None = Field(
        default=None,
        description="Optional platform override at Checkpoint 2/3.",
    )
    model: str | None = Field(
        default=None,
        description="Optional LLM model override for the next stage (e.g. gemini/gemini-3.5-flash).",
    )


class WorkflowRunSummary(BaseModel):
    """Compact summary returned when listing workflow runs."""

    id: str
    topic: str
    status: str
    current_stage: str
    total_tokens: int
    total_cost_usd: float
    created_at: str
    updated_at: str


class WorkflowRunDetail(BaseModel):
    """Full workflow state and execution telemetry for inspection in Swagger or UI."""

    id: str
    topic: str
    status: str
    current_stage: str
    total_tokens: int
    total_cost_usd: float
    error_message: str | None
    state: dict[str, Any]
    logs: list[dict[str, Any]]
