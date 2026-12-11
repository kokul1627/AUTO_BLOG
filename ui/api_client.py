"""Thin HTTP client for communicating with the AutoBlog AI FastAPI backend."""

from typing import Any

import httpx


class AutoBlogAPIClient:
    """Synchronous httpx client used by the Streamlit UI."""

    def __init__(self, base_url: str = "http://127.0.0.1:8000") -> None:
        self.base_url = base_url.rstrip("/")

    def health(self) -> dict[str, Any]:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(f"{self.base_url}/health")
            resp.raise_for_status()
            return resp.json()

    def list_workflows(self) -> list[dict[str, Any]]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{self.base_url}/api/v1/workflows")
            resp.raise_for_status()
            return resp.json()

    def get_workflow(self, run_id: str) -> dict[str, Any]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{self.base_url}/api/v1/workflows/{run_id}")
            resp.raise_for_status()
            return resp.json()

    def get_versions(self, run_id: str) -> list[dict[str, Any]]:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"{self.base_url}/api/v1/workflows/{run_id}/versions")
            resp.raise_for_status()
            return resp.json()

    def start_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        # Long read timeout because Stage 1 runs 4 agents (especially on local Ollama)
        with httpx.Client(timeout=httpx.Timeout(10.0, read=900.0)) as client:
            resp = client.post(f"{self.base_url}/api/v1/workflows/start", json=payload)
            resp.raise_for_status()
            return resp.json()

    def approve_checkpoint(
        self,
        run_id: str,
        approved: bool,
        feedback: str | None = None,
        platform: str | None = None,
        model: str | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"approved": approved}
        if feedback:
            body["feedback"] = feedback
        if platform:
            body["platform"] = platform
        if model:
            body["model"] = model

        # Stage 2 runs Writer + Fact-Checker + Critic + SEO + Visual (~5-10 LLM calls)
        with httpx.Client(timeout=httpx.Timeout(10.0, read=900.0)) as client:
            resp = client.post(f"{self.base_url}/api/v1/workflows/{run_id}/approve", json=body)
            resp.raise_for_status()
            return resp.json()
