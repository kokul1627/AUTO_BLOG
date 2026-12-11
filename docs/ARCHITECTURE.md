# AutoBlog AI — Architecture, Requirements & Multi-Agent Blueprint

## 1. Tech Stack Overview

| Layer | Technology | Why |
| :--- | :--- | :--- |
| **Language** | Python 3.11+ | Rich AI/agent ecosystem, async support, strong typing (`pydantic`) |
| **Orchestration** | LangGraph (or custom state machine) | Built-in state persistence, conditional routing, and native **human-in-the-loop** interrupts |
| **LLM Abstraction** | LiteLLM or custom Provider Interface + Ollama | Single interface for Cloud (Gemini, OpenAI, Anthropic) & Local (Ollama) + token/cost tracking |
| **Backend API** | FastAPI + Uvicorn | Async REST/SSE endpoints for streaming agent progress to the UI |
| **Database** | SQLite (via SQLAlchemy / SQLModel) → Postgres-ready | Zero-setup local persistence for articles, versions, sources, and workflow runs |
| **Secrets** | `.env` + `python-dotenv` (dev) / OS Keyring (`keyring`) | Secure storage of API keys without committing secrets |
| **Frontend UI** | Streamlit (fast MVP) or Next.js/React (full control) | Single dashboard for topic input, live agent logs, and approval checkpoints |

---

## 2. Requirements & Initial API Keys

You do **not** need every key on day one—start with **1 LLM provider** + **1 Search provider**, and add others as you build each module.

### A. LLM Providers (Pick at least 1 to start)
1. **Local LLMs (Free, Private — Recommended for testing & drafting)**
   - **Ollama** (`http://localhost:11434`) — No API key required.
   - Suggested models: `llama3.1:8b` / `qwen2.5:14b` (drafting/SEO), `deepseek-r1:8b` (planning/reasoning).
2. **Cloud LLMs (Higher quality, pay-per-token)**
   - `GEMINI_API_KEY` — Google Gemini (`gemini-2.5-flash` for fast/cheap tasks, `gemini-2.5-pro` for deep reasoning/critique).
   - `OPENAI_API_KEY` *(optional)* — OpenAI (`gpt-4o-mini` / `gpt-4o`).
   - `ANTHROPIC_API_KEY` *(optional)* — Anthropic (`claude-3-5-sonnet` / `claude-3-7-sonnet` for high-quality writing).

### B. Research & Web Search (Needed for Module 3)
- `TAVILY_API_KEY` *(Recommended)* — Built specifically for AI agents; returns clean extracted text + URLs (generous free tier).
- Alternatives: `SERPER_API_KEY` (Google Search results) or `BRAVE_SEARCH_API_KEY`.

### C. Visual Assets (Needed for Module 6 — optional)
- `UNSPLASH_ACCESS_KEY` *(free tier)* — Stock photo search.
- Or use your existing `GEMINI_API_KEY` / `OPENAI_API_KEY` to generate image prompts or images.

### D. Publishing Platforms (Needed for Module 8 — optional, add later)
- `DEVTO_API_KEY` — Dev.to API
- `HASHNODE_API_KEY` — Hashnode GraphQL API
- `GHOST_ADMIN_API_KEY` + `GHOST_API_URL` — Ghost CMS
- `WORDPRESS_URL` + `WORDPRESS_APP_PASSWORD` — WordPress REST API

---

## 3. Recommended LLM Model Mapping (Per Agent Role)

A key benefit of multi-agent design is **model routing**—using fast/cheap/local models for structured tasks and stronger models for reasoning and critique:

| Agent | Task Type | Cloud Recommendation | Local (Ollama) Alternative |
| :--- | :--- | :--- | :--- |
| **Researcher** | Query generation & summarization | `gemini-2.5-flash` / `gpt-4o-mini` | `llama3.1:8b` |
| **Source Validator** | Credibility & relevance scoring | `gemini-2.5-flash` | `qwen2.5:7b` |
| **Planner** | Angle, audience, tone strategy | `gemini-2.5-pro` / `claude-sonnet` | `qwen2.5:14b` |
| **Outline Agent** | Structured H2/H3 hierarchy | `gemini-2.5-flash` | `qwen2.5:14b` |
| **Writer Agent(s)** | Section drafting (parallelizable) | `claude-sonnet` / `gemini-2.5-pro` | `llama3.1:8b` / `mistral` |
| **Fact-Checker** | Claim vs. source verification | `gemini-2.5-pro` / `gpt-4o` | `deepseek-r1:8b` |
| **Critic Agent** | Coherence, tone, quality review | `gemini-2.5-pro` / `claude-sonnet` | `qwen2.5:14b` |
| **SEO Agent** | Keywords, meta, slug, headings | `gemini-2.5-flash` | `llama3.1:8b` |
| **Visual Agent** | Image/diagram prompts & alt text | `gemini-2.5-flash` | `llama3.1:8b` |
| **Publisher Agent** | Platform formatting & metadata | Deterministic code + `flash` | `llama3.1:8b` |

---

## 4. Multi-Agent Orchestration & Human Checkpoints

The workflow runs as a **stateful directed graph**. Each agent reads from and writes to a shared `BlogWorkflowState` object.

```mermaid
flowchart TD
    Start(["User Submits Topic & Config"]) --> Research["1. Researcher Agent"]
    Research --> Validate["2. Source Validator Agent"]
    Validate --> Plan["3. Planner Agent"]
    Plan --> Outline["4. Outline Agent"]

    Outline --> CP1{"CHECKPOINT 1:<br/>Approve Research & Outline?"}
    CP1 -- "Revise" --> Outline
    CP1 -- "Approved" --> Writers["5. Writer Agents<br/>(Parallel Section Drafting)"]

    Writers --> FactCheck["6. Fact-Checker Agent"]
    FactCheck -- "Unsupported Claims" --> Writers
    FactCheck -- "Verified" --> Critic["7. Critic Agent"]
    Critic -- "Needs Polish" --> Writers
    Critic -- "Passed" --> SEO["8. SEO Agent"]

    SEO --> Visual["9. Visual Agent"]
    Visual --> CP2{"CHECKPOINT 2:<br/>Approve Draft, SEO & Visuals?"}
    CP2 -- "Edit / Regenerate" --> Writers
    CP2 -- "Approved" --> PublishPrep["10. Publishing Agent<br/>(Format & Export)"]

    PublishPrep --> CP3{"CHECKPOINT 3:<br/>Final Publish Approval?"}
    CP3 -- "Hold / Export Only" --> Done(["Saved & Exported"])
    CP3 -- "Publish" --> Live(["Published to Platform"])
```

### Key Orchestration Features
- **Retry & Error Handling**: Each agent node wraps LLM/API calls with exponential backoff and fallback model support.
- **State Persistence**: Every step snapshots `BlogWorkflowState` to SQLite so a paused or failed workflow can resume without losing progress.
- **Cost & Token Tracking**: Every LLM call logs `agent_name`, `provider`, `model`, `prompt_tokens`, `completion_tokens`, and `estimated_cost_usd`.

---

## 5. Proposed Folder Structure

```text
AUTO_BLOG/
├── README.md
├── .env.example                 # Template for API keys (never commit .env)
├── .gitignore
├── pyproject.toml               # Dependencies, Python version, tooling (ruff, pytest)
│
├── docs/
│   └── ARCHITECTURE.md          # This blueprint
│
├── src/
│   └── autoblog/
│       ├── __init__.py
│       ├── config/              # Module 0: Settings, env loading, model routing config
│       │   ├── settings.py
│       │   └── logging.py
│       │
│       ├── llm/                 # Module 1: Unified Local + Cloud LLM client & cost tracker
│       │   ├── base.py
│       │   ├── providers.py
│       │   └── tracker.py
│       │
│       ├── models/              # Module 2: Pydantic schemas & SQLite/SQLModel DB tables
│       │   ├── schemas.py       # Topic, Source, Outline, Draft, Version, WorkflowState
│       │   └── database.py
│       │
│       ├── agents/              # Modules 3–6 & 8: Specialized editorial agents
│       │   ├── base.py
│       │   ├── researcher.py
│       │   ├── source_validator.py
│       │   ├── planner.py
│       │   ├── outline.py
│       │   ├── writer.py
│       │   ├── fact_checker.py
│       │   ├── critic.py
│       │   ├── seo.py
│       │   ├── visual.py
│       │   └── publisher.py
│       │
│       ├── orchestrator/        # Module 7: LangGraph workflow, checkpoints & retries
│       │   ├── graph.py
│       │   └── checkpoints.py
│       │
│       ├── integrations/        # External tools (Search APIs, CMS publishers, Exporters)
│       │   ├── search/
│       │   ├── exporters/       # Markdown, HTML
│       │   └── publishers/      # Dev.to, Hashnode, Ghost, WordPress
│       │
│       └── api/                 # Module 9 (Backend): FastAPI routes & SSE progress stream
│           └── main.py
│
├── ui/                          # Module 9 (Frontend): Streamlit or React/Next.js app
│
└── tests/                       # Unit & integration tests per module
    ├── test_llm.py
    ├── test_models.py
    └── test_agents/
```
