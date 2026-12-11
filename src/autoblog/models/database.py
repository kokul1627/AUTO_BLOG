"""SQLite/SQLModel database tables and session helpers for workflow state, versions, and logs."""

from collections.abc import Generator
from datetime import datetime, timezone
from uuid import uuid4

from sqlmodel import Field, Session, SQLModel, create_engine, select

from autoblog.config.settings import get_settings


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WorkflowRun(SQLModel, table=True):
    """Persisted record of a multi-agent blog generation workflow."""

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    topic: str
    target_audience: str
    tone: str
    target_word_count: int = 1500
    status: str = Field(default="running", index=True)
    current_stage: str = Field(default="researcher")
    state_json: str = Field(default="{}")
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    error_message: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class ArticleVersion(SQLModel, table=True):
    """Saved snapshot of an article draft or final export."""

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    run_id: str = Field(foreign_key="workflowrun.id", index=True)
    version_number: int = 1
    stage: str = "draft"
    title: str
    markdown: str
    seo_json: str = "{}"
    created_at: datetime = Field(default_factory=_utcnow)


class AgentExecutionLog(SQLModel, table=True):
    """Per-agent execution telemetry (tokens, cost, latency, errors)."""

    id: str = Field(default_factory=lambda: str(uuid4()), primary_key=True)
    run_id: str = Field(foreign_key="workflowrun.id", index=True)
    agent_name: str
    status: str = "success"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    duration_ms: int = 0
    error: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


_engine = None


def get_engine():
    """Return a cached SQLAlchemy/SQLModel engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
        _engine = create_engine(settings.database_url, connect_args=connect_args)
    return _engine


def init_db() -> None:
    """Create database tables if they do not exist."""
    SQLModel.metadata.create_all(get_engine())


def get_session() -> Generator[Session, None, None]:
    """Yield a database session."""
    with Session(get_engine()) as session:
        yield session


def get_next_version_number(session: Session, run_id: str) -> int:
    """Return the next sequential version number for an article run."""
    statement = select(ArticleVersion).where(ArticleVersion.run_id == run_id)
    existing = session.exec(statement).all()
    return len(existing) + 1
