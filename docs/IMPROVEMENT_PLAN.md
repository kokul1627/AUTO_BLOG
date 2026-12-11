# AutoBlog AI Improvement Plan

**Status:** Active roadmap; Phase 1 implementation reported complete, visual QA pending  
**Scope:** Frontend quality, API and workflow reliability, generated-content quality, maintainability  
**Constraint:** No application code changes are part of this plan.

## Goal

Improve the product in small, reviewable changes while preserving the working workflow. Prioritize correctness and user trust before adding infrastructure. Keep the React application as the planned primary interface; decide the long-term role of the Streamlit UI before investing in both.

## Principles

- Preserve existing working behavior unless a change is explicitly accepted.
- Make backend and frontend changes in compatible slices.
- Keep expensive or external LLM and publishing calls out of routine automated checks.
- Require explicit user confirmation before live publishing.
- Add infrastructure only when a defined reliability or deployment need justifies it.
- For each phase, capture a baseline, make the change, and verify its acceptance criteria.

## Phase 0 — Baseline and product decisions

**Progress:** React is recorded as primary frontend; current workflow map and publishing boundary documented in [PRODUCT_BASELINE.md](PRODUCT_BASELINE.md). Phase 0 remains open for running-UI visual QA and a decision on checkpoint 3/completed semantics.

**Purpose:** Agree on current behavior and avoid redesigning around incorrect assumptions.

### Work

- Map the real workflow from article creation through all approval checkpoints, layout, export, and live publishing.
- Reconcile UI behavior with workflow statuses and the documented architecture.
- Choose React as primary UI or document why Streamlit remains primary; identify duplicate or stale flows.
- Record current frontend screenshots at desktop and narrow widths.
- Define initial targets for workflow success, provider failures, article review quality, and publishing safety.

### Acceptance

- One documented source of truth for supported workflow stages and checkpoint meanings.
- Clear decision on the supported UI entry point(s).
- Baseline and target metrics are recorded; no behavior change required in this phase.

## Phase 1 — Frontend foundation and workflow clarity

**Progress:** User reports implementation in `frontend/src/index.css`, `frontend/src/App.tsx`, and `frontend/src/components/LayoutStudio.tsx`. Desktop and narrow-width visual QA remains open.

**Purpose:** Make the interface coherent and make the next user action obvious.

### Work

- Establish design tokens for typography, spacing, color, borders, focus, and status states.
- Restructure the workspace around the selected article, current workflow stage, and next action.
- Give loading, empty, running, awaiting-approval, failed, offline, and completed states explicit UI treatments.
- Clarify the creation form: topic first; audience, tone, keywords, model, and word count grouped and explained.
- Rework review and publishing into clear stages; put approval decisions beside the content being approved.
- Simplify the layout studio progressively; preserve image search, uploads, layout editing, preview, and export.
- Ensure keyboard access, visible focus, readable contrast, accessible labels, and non-drag alternatives.
- Define narrow-screen behavior for history, navigation, review controls, and the layout editor.
- Keep 3D preview optional; assess whether it supports a real user task before further investment.

### Likely files

- `frontend/src/App.tsx`
- `frontend/src/index.css`
- `frontend/src/components/LayoutStudio.tsx`
- `frontend/src/components/ThreePreview.tsx`

### Acceptance

- A new user can identify current status and next action without interpreting raw stage names.
- Every major async action has visible loading, success, and error feedback.
- Core workflow is usable at desktop and mobile widths and by keyboard.
- Existing create, review, revise, preview, export, and publish paths remain available.

## Phase 2 — Typed API contracts and error handling

**Purpose:** Catch frontend/backend mismatches early and make failures understandable.

### Work

- Replace generic `Record<string, unknown>` requests with named request types.
- Replace broad `any` state access with typed models for research, outline, draft, SEO, fact check, visual, publish, and logs.
- Standardize API error response shape and map it to actionable UI messages.
- Add request timeout and cancellation behavior where appropriate; prevent stale responses from overwriting a newly selected workflow.
- Choose one contract maintenance approach: generate TypeScript types from FastAPI OpenAPI, or maintain and validate explicit shared contracts.
- Document compatibility expectations when API response fields change.

### Likely files

- `frontend/src/api.ts`
- `frontend/src/types.ts`
- `src/autoblog/orchestrator/state.py`
- `src/autoblog/api/`

### Acceptance

- No untyped API payloads remain in the main workflow paths.
- Invalid input and common backend/provider errors produce consistent, useful UI feedback.
- Contract changes are detectable before a user encounters a broken workflow.

## Phase 3 — Workflow reliability and safe retries

**Purpose:** Make failures recoverable and prevent duplicate side effects.

### Work

- Define stage transition rules and allowed checkpoint decisions in one explicit state model.
- Persist enough state to recover each workflow after an application restart.
- Make retries idempotent: repeated requests must not duplicate article versions or external publications.
- Add bounded retry and timeout policies for transient provider failures; distinguish retryable from permanent failures.
- Record structured failure context while keeping credentials and sensitive prompt data out of logs.
- Add cancellation and resume behavior only where product requirements define expected behavior.
- Assess durable background job processing if deployment needs work to survive process restarts or serve concurrent users. Keep the current local approach until this need is confirmed.

### Likely files

- `src/autoblog/api/workflows_router.py`
- `src/autoblog/orchestrator/graph.py`
- `src/autoblog/orchestrator/state.py`
- `src/autoblog/models/database.py`
- `src/autoblog/api/publishing_router.py`

### Acceptance

- Each valid and invalid checkpoint transition has defined behavior.
- A failed run can recover from its last persisted stage without starting over unnecessarily.
- Retrying an operation cannot silently publish twice or create duplicate versions.
- Restart behavior is documented and matches the chosen local or deployed operating model.

## Phase 4 — Automated quality checks

**Purpose:** Protect core behavior as the product changes.

### Work

- Add unit checks for agent input/output validation, formatting, and cost calculations.
- Add workflow tests for all checkpoints, revisions, failures, and recovery.
- Add API tests for valid requests, validation failures, missing runs, and provider errors.
- Add frontend tests for creation, status rendering, approval gating, error states, and live-publish confirmation.
- Add an end-to-end happy path using mocked LLM, search, image, and publishing services.
- Add static checks to CI: Python lint/type checks selected by the project, TypeScript build, and frontend linting if adopted.
- Keep external service credentials optional for routine checks; use deterministic fixtures or provider mocks.

### Acceptance

- Core workflow paths have repeatable automated coverage without real provider spend.
- CI catches type, lint, and build failures before changes are merged.
- Live publishing is tested with a mock and requires explicit confirmation in product behavior.

## Phase 5 — Content quality evaluation

**Purpose:** Measure whether generated articles improve, not just whether the pipeline completes.

### Work

- Define a versioned evaluation rubric: source quality, citation coverage, unsupported claims, completeness, readability, SEO metadata, and adherence to requested audience/tone.
- Create a small representative topic set with expected criteria; avoid treating one model's wording as the only correct answer.
- Track quality outcomes, human revisions, approval/rejection rates, cost, and latency by stage and model.
- Compare model or prompt changes against the same evaluation set before changing defaults.
- Keep human review authoritative for final publication.

### Acceptance

- Quality changes can be compared across prompt/model revisions using the same criteria.
- Each generated article retains enough source and workflow provenance for a reviewer to inspect key claims.
- Cost and latency are visible alongside quality when choosing model defaults.

## Phase 6 — Operations and data lifecycle

**Purpose:** Make the application understandable and maintainable as usage grows.

### Work

- Use structured logs with workflow ID, stage, provider/model, outcome, and duration.
- Add health/readiness behavior that distinguishes application availability from provider configuration.
- Add database migrations before changing persisted schema; document backup and restore steps.
- Review file upload constraints, secret handling, CORS, and publish credentials for the intended deployment model.
- Update setup and architecture docs to describe the actual supported UI, API, workflow states, and recovery behavior.

### Acceptance

- A failed workflow can be traced from user-visible error to safe operational logs.
- Database changes have a migration and recovery path.
- Setup documentation matches the shipped app and does not imply unsupported features.

## Priority and dependencies

| Order | Phase | Priority | Depends on |
|---|---|---|---|
| 1 | Baseline and product decisions | Must do first | None |
| 2 | Frontend foundation and workflow clarity | High | Phase 0 decisions |
| 3 | Typed API contracts and error handling | High | Phase 0 workflow map |
| 4 | Workflow reliability and safe retries | High | Phase 0 state map; coordinate with Phase 3 contracts |
| 5 | Automated quality checks | High | Add alongside Phases 2–4, before broad rollout |
| 6 | Content quality evaluation | Medium-high | Stable workflow and persisted evaluation data |
| 7 | Operations and data lifecycle | Medium; deployment-dependent | Deployment target and data requirements |

## Delivery method

For each implementation slice:

1. State the user-visible behavior and acceptance criteria.
2. Make one small change set with compatible API and UI updates.
3. Run the relevant automated checks and manual workflow review.
4. Review failures, accessibility, responsive layout, and publishing side effects.
5. Update this plan and architecture docs when a decision or workflow contract changes.

## Explicitly deferred

- Full frontend rewrite or framework migration.
- Durable queue, distributed tracing, or multi-user infrastructure before deployment requirements demand them.
- Automatic live publishing without a human approval gate.
- Adding more agents or model providers before the existing workflow has measurable quality and reliability.
