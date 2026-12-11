# AutoBlog AI

A personal AI-powered editorial platform that transforms a topic or idea into a researched, structured, fact-checked, SEO-optimized, visually laid-out blog post ready for publication—powered by **LangGraph orchestration**, **modular `SKILL.md` skills**, **hybrid local/cloud LLMs**, and **mandatory human-in-the-loop checkpoints**.

---

## Core Principles

- **Skills-Driven Intelligence (`skills/*/SKILL.md`)**: Editorial rules, rubrics, and prompts live in hot-reloadable Markdown skills executed by one universal `SkillRunner`, while Python owns deterministic orchestration, schemas, and external APIs.
- **Human-in-the-Loop Control**: Three mandatory approval gates ensure nothing is drafted, finalized, or published without your review.
- **Hybrid Local + Cloud LLMs**: Run locally via **Ollama** (`ollama/llama3.2:3b`) for free/private drafting or switch to cloud models (**Gemini**, **OpenAI**, **Anthropic**) at any checkpoint, with automatic fallback routing.
- **Full Traceability & Version History**: Persists workflow states, article versions, token/cost telemetry in SQLite, and traces LLM/skill execution in **LangSmith**.

---

## End-to-End Workflow & Human Loops

```mermaid

flowchart TD
    A(["💡 YOUR IDEA<br/>Topic + Preferences"])

    subgraph S1["1. RESEARCH & PLAN"]
        B["Research the Topic"]
        C["Verify Sources"]
        D["Create Article Outline"]
        B --> C --> D
    end

    E{"Approve Outline?"}
    A --> B
    D --> E
    E -->|Revise| D

    subgraph S2["2. WRITE & REVIEW"]
        F["AI Writes the Article"]
        G["Fact-Check + Quality Review"]
        H{"Quality Passed?"}
        F --> G --> H
        H -->|Needs Improvement| F
    end

    E -->|Approve| F

    subgraph S3["3. ENHANCE CONTENT"]
        I["SEO Optimization"]
        J["Find & Prepare Images"]
        I --> K["Content Ready for Review"]
        J --> K
    end

    H -->|Passed| I
    K --> L{"Approve Article?"}
    L -->|Request Changes| F

    subgraph S4["4. DESIGN & PREPARE"]
        M["Prepare for Publishing"]
        N["Visual Layout Studio"]
        M --> N
    end

    L -->|Approve| M

    O{"Ready to Publish?"}
    N --> O
    O -->|Edit Design| N

    subgraph S5["5. PUBLISH OR EXPORT"]
        P["Publish to Multiple Platforms"]
        Q["Export & Save"]
    end

    O -->|Publish| P
    O -->|Export| Q

    P --> R(["🚀 ARTICLE LIVE"])
    Q --> T(["📁 ARTICLE SAVED"])

    DB[("Workflow State & Version History")]
    DB -.-> F
    DB -.-> N
    DB -.-> P
```

---

## How Each Human-in-the-Loop Gate Works

All workflow state is persisted to SQLite (`autoblog.db`) after every node, so you can pause, inspect, switch LLM models, or recover from a failed step without losing prior work.

### 1. Human Loop 1 — Outline & Strategy Gate (`awaiting_checkpoint_1`)
- **What ran before this gate:** `Researcher` (plans 2–3 queries, fetches & deduplicates Tavily web sources, synthesizes `[S#]`-cited findings) → `Source Validator` (scores credibility & relevance `1–10`) → `Planner` (defines angle, thesis, reader persona, and guardrails) → `Outline` (builds H2/H3 structure with word budgets and mapped sources).
- **What you review:** Verified sources, key findings, scope guardrails, and the proposed section-by-section outline.
- **Your choices:**
  - **Approve & Proceed:** Check the approval box, optionally switch the LLM model (e.g., from local Ollama to Gemini), and advance to Stage 2.
  - **Request Revision:** Provide feedback; the `Outline` skill regenerates the outline while preserving your research.

### 2. Human Loop 2 — Draft, Fact-Check & SEO Gate (`awaiting_checkpoint_2`)
- **What ran before this gate:** `Writer` (drafts the article obeying guardrails and `[S#]` citations) → `Fact-Checker` (verifies claims against source excerpts) → `Critic` (scores coherence, flow, and persona fit `1–10`, triggering at most 1 automatic revision on cloud models if needed) → `SEO` + `Visual` (run in parallel to generate SEO title, slug, meta description, hero prompt, and Mermaid diagrams).
- **What you review:** Full draft Markdown, Fact-Checker claim verdicts, Critic score & issues, and SEO metadata.
- **Your choices:**
  - **Approve & Proceed:** Advance to Stage 3 (`Publisher Prep`) and unlock the **Visual Layout Studio**.
  - **Request Revision:** Provide feedback; Stage 2 re-runs with your instructions and saves a new `revised_draft` version.

### 3. Human Loop 3 — Visual Layout, Final Review & Publish (`awaiting_checkpoint_3` → Post)
- **What happens here:**
  1. **Select Target Site:** Pick `Dev.to`, `Hashnode`, `Ghost`, `WordPress`, `HTML5 Newspaper Export`, or `Markdown Export`. The backend enforces each site's strict image & tag rules (e.g., Dev.to's `1000×420` cover, no CSS floats, max 4 alphanumeric tags `<= 30` chars).
  2. **Search & Score Images / Upload Own:** `ImageScorerAgent` searches Unsplash + Tavily images and scores each (`1–10`) on topic relevance and platform fit; you can also upload local images (`/api/v1/media/upload`).
  3. **Edit Text & Compose Layout:** Edit any paragraph/heading directly on the newspaper canvas, place/resize/crop image frames between blocks, and preview rendered HTML (plus an optional Three.js 3D page mockup).
  4. **Final Confirmation:** Explicit human confirmation is required before `POST /api/v1/publishing/{run_id}/post` publishes to the selected CMS or writes `exports/<slug>.html` & `exports/<slug>.md`.

---

## Skills Architecture (`skills/*/SKILL.md`)

Instead of hardcoding prompts inside 11 separate Python agent classes, AutoBlog AI separates **deterministic control** from **editorial intelligence**:

1. **Discovery (`SkillLoader.discover_skills`)**: Reads lightweight YAML frontmatter (`name`, `description`, `model_tier`, `temperature`, `references`) from `skills/*/SKILL.md` (`GET /api/v1/skills`).
2. **Activation (`SkillLoader.load_skill`)**: Loads the full Markdown instructions and bundled `references/` (such as `skills/writer/references/style-guide.md`) on demand, with `mtime`-based hot reloading so edits take effect immediately without restarting the server.
3. **Execution (`SkillRunner.run_skill`)**: Combines the loaded skill instructions with scoped context and Pydantic output schemas, using `BaseAgent`'s self-healing JSON parser (`_coerce_dict_for_schema` + 1 repair retry).
4. **Deterministic Python Boundaries**: LangGraph state transitions, SQLite persistence, Tavily/Unsplash HTTP calls, HTML/Markdown formatting, and CMS API payloads remain strictly in Python.

---

## Tech Stack

| Layer | Technologies |
| :--- | :--- |
| **Backend API** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, Pydantic-Settings, HTTPX |
| **Orchestration & Skills** | LangGraph (`StateGraph`), Custom `SkillLoader` + `SkillRunner` (`skills/*/SKILL.md`) |
| **LLM & Reliability** | LiteLLM (Gemini, OpenAI, Anthropic, local Ollama), Tenacity retries, `fallback_models`, `asyncio.Semaphore(1)` Ollama queue |
| **Database & Observability** | SQLite + SQLModel (`WorkflowRun`, `ArticleVersion`, `AgentExecutionLog`), LangSmith (`@traceable`) |
| **Search & Publishing** | Tavily Search API, Unsplash API, Dev.to / Hashnode / Ghost / WordPress clients, Markdown & HTML5 exporters |
| **Frontend (Primary)** | React 19, TypeScript, Vite, Three.js (`frontend/`) |
| **Frontend (Admin/MVP)** | Streamlit (`ui/`) |
| **Testing & Tooling** | pytest, pytest-asyncio, FastAPI `TestClient`, Ruff |

---

## Project Structure

```text
AUTO_BLOG/
├── skills/                          # Hot-reloadable SKILL.md editorial definitions
│   ├── researcher/SKILL.md          # Query Planning + Grounded Synthesis sections
│   ├── source-validator/SKILL.md
│   ├── planner/SKILL.md
│   ├── outline/SKILL.md
│   ├── writer/
│   │   ├── SKILL.md                 # Single Pass + Section Pass
│   │   └── references/style-guide.md
│   ├── fact-checker/SKILL.md
│   ├── critic/SKILL.md
│   ├── seo/SKILL.md
│   ├── visual/SKILL.md
│   ├── image-scorer/SKILL.md
│   └── publisher/SKILL.md
├── src/autoblog/
│   ├── config/                      # Settings (.env, LangSmith) & structured logging
│   ├── llm/                         # Unified LiteLLM client, fallbacks, Ollama queue, cost tracking
│   ├── skills/                      # SkillLoader & SkillRunner
│   ├── agents/                      # Thin Pydantic contracts & tool adapters calling SkillRunner
│   ├── models/                      # SQLModel tables (WorkflowRun, ArticleVersion, AgentExecutionLog)
│   ├── orchestrator/                # LangGraph 3-stage StateGraph & checkpoint recovery
│   ├── integrations/                # Tavily, Unsplash/Tavily images, exporters, CMS publishers
│   └── api/                         # FastAPI routers (agents, workflows, publishing, media, skills)
├── frontend/                        # Primary React + TypeScript + Vite + Three.js studio
├── ui/                              # Initial Streamlit dashboard
├── tests/                           # Pytest unit & API tests
├── docs/                            # ARCHITECTURE.md & IMPROVEMENT_PLAN.md
├── exports/                         # Saved .html and .md final outputs
└── media/uploads/                   # User-uploaded images served at /media/uploads/
```

---

## Quickstart

### 1. Backend Setup (FastAPI + LangGraph)
```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Configure `.env` with at least one LLM provider (e.g. `GEMINI_API_KEY` or local Ollama) and `TAVILY_API_KEY` for web research. Optional keys: `LANGSMITH_API_KEY`, `UNSPLASH_ACCESS_KEY`, `DEVTO_API_KEY`, `HASHNODE_API_KEY`, `GHOST_API_URL`/`GHOST_ADMIN_API_KEY`, `WORDPRESS_URL`/`WORDPRESS_APP_PASSWORD`.

Start the API server (Swagger UI at `http://127.0.0.1:8000/docs`):
```powershell
uvicorn autoblog.api.main:app --reload
```

### 2. Primary Frontend (React + Three.js)
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. Run Tests
```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
