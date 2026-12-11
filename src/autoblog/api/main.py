"""FastAPI application entrypoint and Swagger UI configuration."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from autoblog.api.agents_router import router as agents_router
from autoblog.api.media_router import router as media_router
from autoblog.api.publishing_router import router as publishing_router
from autoblog.api.skills_router import router as skills_router
from autoblog.api.workflows_router import router as workflows_router
from autoblog.config.logging import get_logger, setup_logging
from autoblog.config.settings import get_settings
from autoblog.llm.client import LLMClient, LLMResponse
from autoblog.models.database import init_db

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize logging, database tables, observability, and startup resources."""
    setup_logging()
    init_db()
    settings = get_settings()
    ls_enabled = settings.configure_langsmith()
    logger.info(
        "Starting %s in %s mode (langsmith=%s, project=%s)",
        settings.app_name,
        settings.app_env,
        ls_enabled,
        settings.langsmith_project,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title="AutoBlog AI API",
    description="Multi-agent AI editorial platform — test individual agents and workflows via Swagger.",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(agents_router)
app.include_router(workflows_router)
app.include_router(media_router)
app.include_router(publishing_router)
app.include_router(skills_router)

Path("media/uploads").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory="media"), name="media")


class LLMTestRequest(BaseModel):
    """Request payload for testing LLM connectivity in Swagger."""

    prompt: str = Field(..., min_length=1, examples=["Give me 3 blog post angles on AI agents."])
    system_prompt: str = Field(
        default="You are a helpful editorial assistant.",
        examples=["You are a concise tech editor."],
    )
    model: str | None = Field(
        default=None,
        description="Optional LiteLLM model name (e.g. gemini/gemini-2.5-flash, ollama/llama3.1:8b).",
        examples=["gemini/gemini-2.5-flash"],
    )
    temperature: float = Field(default=0.3, ge=0.0, le=2.0)


@app.get("/health", tags=["System"])
async def health_check() -> dict:
    """Check API health and which providers have keys/URLs configured."""
    settings = get_settings()
    return {
        "status": "ok",
        "app_name": settings.app_name,
        "environment": settings.app_env,
        "providers": settings.configured_providers(),
    }


@app.post("/api/v1/llm/test", response_model=LLMResponse, tags=["LLM"])
async def test_llm(payload: LLMTestRequest) -> LLMResponse:
    """Send a quick test prompt to verify your configured local or cloud LLM."""
    client = LLMClient()
    messages = [
        {"role": "system", "content": payload.system_prompt},
        {"role": "user", "content": payload.prompt},
    ]
    try:
        return await client.generate(
            messages=messages,
            model=payload.model,
            temperature=payload.temperature,
        )
    except Exception as exc:
        logger.exception("LLM test call failed")
        raise HTTPException(status_code=502, detail=f"LLM call failed: {exc}") from exc
