# Product Baseline and Decisions

**Status:** Baseline recorded  
**Last updated:** 2026-12-04  
**Purpose:** Capture primary UI choice and current workflow behavior before quality work.

## Product decisions

### Primary frontend

- **React (`frontend/`) is the primary product UI.** New frontend work, visual QA, and user-facing workflow improvements target React.
- **Streamlit (`ui/`) is a legacy/prototype interface for now.** Keep it available during transition, but do not add new feature work or promise parity. Decide separately when it can be retired.
- FastAPI remains the backend API used by React. Keep request and response contracts explicit and versioned under `/api/v1`.

### Publishing approval

- Human review remains required before external publication.
- Exporting a local HTML/Markdown artifact and publishing to a connected platform are different outcomes; UI language and workflow status must keep them distinct.
- The final publish endpoint requires `confirm_publish=true`. Continue treating the explicit user confirmation as a safety gate.

## Current canonical workflow map

This table records current implementation behavior, not a claim that every status name is ideal.

| Current status | Current stage | Entry or trigger | User action / next transition |
|---|---|---|---|
| `running` | Research, validation, planning, outline, writing, quality, or publish preparation | Start workflow, or approve/request revision at checkpoint 1 or 2 | UI polls while running. Successful stage execution persists progress and ends at the next checkpoint. |
| `awaiting_checkpoint_1` | `checkpoint_1` | Research and outline complete | Approve → run writer, fact-checker, critic, SEO, and visual stages → `awaiting_checkpoint_2`. Request revision → regenerate outline and remain at checkpoint 1. |
| `awaiting_checkpoint_2` | `checkpoint_2` | Draft and quality package complete | Approve → generate publisher preparation package → `awaiting_checkpoint_3`. Request revision → rerun stage 2 and return to checkpoint 2. |
| `awaiting_checkpoint_3` | `checkpoint_3` | Publisher preparation package complete | Approve through workflow endpoint → mark workflow `completed`; reject → return to `awaiting_checkpoint_2`. |
| `failed` | Last persisted stage | An agent or workflow operation raises an error | UI can offer checkpoint recovery when an outline, visual output, or publish package exists. Recovery stage inferred from persisted state. |
| `completed` | `completed` | Checkpoint 3 approval or successful layout `/post` request | Terminal in current UI; layout publishing also stores a publish result and final article version. |

## State transition sketch

```text
Start
  → running (research → source validation → plan → outline)
  → awaiting_checkpoint_1
      ├─ revise → running (outline regeneration) → awaiting_checkpoint_1
      └─ approve → running (draft → fact check → critic → SEO/visual)
                   → awaiting_checkpoint_2
                       ├─ revise → running (stage 2 again) → awaiting_checkpoint_2
                       └─ approve → running (publisher preparation)
                                    → awaiting_checkpoint_3
                                        ├─ reject → awaiting_checkpoint_2
                                        └─ approve → completed

Layout flow after draft:
  Save/preview layout → persists edited article/layout and writes local exports
  Post → requires confirm_publish → calls selected platform → completed
```

## Baseline gaps to resolve in Phase 2/3

1. **Checkpoint 3 meaning is ambiguous.** The workflow approval endpoint marks a run completed and records a final version, while the separate layout `/post` endpoint performs the actual platform publish or draft save. Decide whether checkpoint 3 means final editorial approval, approval to enter the layout studio, or approval to publish. Then align status labels, API behavior, and UI copy.
2. **`completed` currently has multiple meanings.** It can mean checkpoint approval without a platform call, or successful `/post` completion. Add distinct outcomes such as `approved_for_layout`, `exported`, `saved_as_draft`, and `published` only after defining product semantics and migration compatibility.
3. **Failure recovery infers checkpoint from state presence.** Define explicit resumable stage and transition invariants before implementing retries.
4. **Poll-based progress is current behavior.** Architecture documentation mentions streaming progress, but current React UI polls workflow detail while status is `running`. Keep polling until a streaming requirement is justified; update docs so they describe shipped behavior.
5. **Workflow start defaults differ across layers.** React supplies defaults such as platform/model/source count while Pydantic defines its own defaults. Phase 2 should make the API contract the single source of truth or explicitly document UI overrides.

## Phase 0 completion criteria

- React primary and Streamlit role recorded. **Complete.**
- Current checkpoint/status transitions mapped from implementation. **Recorded; product semantics still need confirmation during Phase 3.**
- Publishing approval boundary recorded. **Complete.**
- UI visual baseline captured at desktop and narrow widths. **Pending visual QA of the running app.**
- User-facing status terms reconciled with checkpoint 3 and publish behavior. **Pending product decision.**
