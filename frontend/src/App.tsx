import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { LayoutStudio } from "./components/LayoutStudio";
import type { WorkflowDetail, WorkflowSummary } from "./types";

type TabId = "research" | "draft" | "layout" | "telemetry";
type StepState = "done" | "current" | "waiting" | "failed" | "upcoming";

function formatStatus(status: string): { label: string; cls: string } {
  switch (status) {
    case "running":
      return { label: "Running", cls: "badge-running" };
    case "awaiting_checkpoint_1":
      return { label: "Waiting: Outline Approval", cls: "badge-wait" };
    case "awaiting_checkpoint_2":
      return { label: "Waiting: Draft Approval", cls: "badge-wait" };
    case "awaiting_checkpoint_3":
      return { label: "Ready to Publish", cls: "badge-wait" };
    case "completed":
      return { label: "Published / Complete", cls: "badge-ok" };
    case "failed":
      return { label: "Needs Attention", cls: "badge-err" };
    default:
      return { label: status, cls: "badge-muted" };
  }
}

function computeStepStates(run: WorkflowDetail): Array<{ key: string; label: string; state: StepState }> {
  const s = run.state || {};
  const status = run.status;
  const stage = run.current_stage;

  const hasOutline = Boolean(s.outline);
  const cp1Done = Boolean(s.checkpoint_1_approved || s.draft);
  const hasDraftBundle = Boolean(s.draft && s.seo && s.visual);
  const cp2Done = Boolean(s.checkpoint_2_approved || s.publish_package || status === "completed");
  const isDone = status === "completed";

  let s1: StepState = hasOutline ? "done" : status === "running" ? "current" : "upcoming";
  let s2: StepState = cp1Done ? "done" : status === "awaiting_checkpoint_1" ? "waiting" : "upcoming";
  let s3: StepState = hasDraftBundle
    ? "done"
    : cp1Done && status === "running"
    ? "current"
    : "upcoming";
  let s4: StepState = cp2Done ? "done" : status === "awaiting_checkpoint_2" ? "waiting" : "upcoming";
  let s5: StepState = isDone
    ? "done"
    : status === "awaiting_checkpoint_3"
    ? "waiting"
    : cp2Done && status === "running"
    ? "current"
    : "upcoming";

  if (status === "failed") {
    if (!hasOutline) s1 = "failed";
    else if (!hasDraftBundle && stage === "checkpoint_1") s3 = "failed";
    else if (!hasDraftBundle) s3 = "failed";
    else if (!cp2Done) s4 = "failed";
    else s5 = "failed";
  }

  return [
    { key: "research", label: "Research & Outline", state: s1 },
    { key: "cp1", label: "Outline Review", state: s2 },
    { key: "write", label: "Draft & Quality", state: s3 },
    { key: "cp2", label: "Draft Review", state: s4 },
    { key: "pub", label: "Layout & Publish", state: s5 },
  ];
}

function PipelineStepper({ run }: { run: WorkflowDetail }) {
  const steps = computeStepStates(run);
  return (
    <nav className="stepper" aria-label="Article workflow progress">
      {steps.map((st, idx) => {
        const symbol =
          st.state === "done" ? "✓" : st.state === "failed" ? "!" : st.state === "waiting" ? "⏸" : idx + 1;
        return (
          <div
            key={st.key}
            className={`step-item ${st.state}`}
            aria-current={st.state === "current" || st.state === "waiting" ? "step" : undefined}
          >
            <span className="step-dot" aria-hidden="true">{symbol}</span>
            <span>{st.label}</span>
          </div>
        );
      })}
    </nav>
  );
}

interface GateProps {
  run: WorkflowDetail;
  stepModel: string;
  setStepModel: (m: string) => void;
  feedback: string;
  setFeedback: (f: string) => void;
  approvedCheck: boolean;
  setApprovedCheck: (v: boolean) => void;
  submitting: boolean;
  onApprove: (approved: boolean) => void;
}

function CheckpointGate({
  run,
  stepModel,
  setStepModel,
  feedback,
  setFeedback,
  approvedCheck,
  setApprovedCheck,
  submitting,
  onApprove,
}: GateProps) {
  const isFailed = run.status === "failed";
  const title = isFailed
    ? "Recover & Retry Next Stage"
    : run.status === "awaiting_checkpoint_1"
    ? "Checkpoint 1: Approve Research & Outline"
    : run.status === "awaiting_checkpoint_2"
    ? "Checkpoint 2: Approve Draft, Fact-Check & SEO"
    : "Checkpoint 3: Proceed to Visual Layout & Publishing";

  const subtitle = isFailed
    ? "Your earlier progress is saved. Pick a model and proceed from your last completed stage."
    : "Review the material above. Confirm below to advance, or send revision notes to regenerate.";

  return (
    <section className={`gate-panel ${isFailed ? "is-failed" : ""}`} aria-label="Approval gate">
      <div className="gate-head">
        <h3>{title}</h3>
        <p>{subtitle}</p>
      </div>

      <div className="gate-controls">
        <label className="field-label">
          Model for Next Stage
          <select value={stepModel} onChange={(e) => setStepModel(e.target.value)}>
            <option value="gemini/gemini-3.5-flash">Cloud Fast — Gemini 3.5 Flash</option>
            <option value="ollama/llama3.2:3b">Local Private — Ollama Llama 3.2 (3B)</option>
            <option value="openai/gpt-4o-mini">Cloud — OpenAI GPT-4o Mini</option>
          </select>
        </label>
        <label className="field-label">
          Revision Feedback (optional)
          <input
            type="text"
            placeholder="e.g., Add a deeper section on Tier-3 distribution..."
            value={feedback}
            onChange={(e) => setFeedback(e.target.value)}
          />
        </label>
      </div>

      <div className="gate-footer">
        <label className="checkbox-inline">
          <input
            type="checkbox"
            checked={approvedCheck}
            onChange={(e) => setApprovedCheck(e.target.checked)}
          />
          I have reviewed this stage and approve proceeding
        </label>
        <div className="row-compact">
          {!isFailed && (
            <button
              type="button"
              className="btn-secondary"
              disabled={approvedCheck || submitting}
              onClick={() => onApprove(false)}
            >
              Request Revision
            </button>
          )}
          <button
            type="button"
            className="btn-primary"
            disabled={!approvedCheck || submitting}
            onClick={() => onApprove(true)}
          >
            {submitting ? "Starting..." : "Proceed to Next Stage →"}
          </button>
        </div>
      </div>
    </section>
  );
}

export default function App() {
  const [backendOk, setBackendOk] = useState<boolean | null>(null);
  const [runs, setRuns] = useState<WorkflowSummary[]>([]);
  const [runsLoading, setRunsLoading] = useState(true);
  const [runsError, setRunsError] = useState<string | null>(null);
  const [runFilter, setRunFilter] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [runDetail, setRunDetail] = useState<WorkflowDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [activeTab, setActiveTab] = useState<TabId>("research");
  const [error, setError] = useState<string | null>(null);

  // Creation composer
  const [topic, setTopic] = useState("");
  const [audience, setAudience] = useState("software developers and AI builders");
  const [tone, setTone] = useState("practical, authoritative, and clear");
  const [keywords, setKeywords] = useState("");
  const [wordCount, setWordCount] = useState(1500);
  const [model, setModel] = useState("ollama/llama3.2:3b");
  const [creating, setCreating] = useState(false);

  // Checkpoint state
  const [stepModel, setStepModel] = useState("gemini/gemini-3.5-flash");
  const [feedback, setFeedback] = useState("");
  const [approvedCheck, setApprovedCheck] = useState(false);
  const [advancing, setAdvancing] = useState(false);

  const checkHealth = useCallback(async () => {
    try {
      await api.health();
      setBackendOk(true);
    } catch {
      setBackendOk(false);
    }
  }, []);

  const loadRuns = useCallback(async () => {
    setRunsError(null);
    try {
      const list = await api.listWorkflows();
      setRuns(list);
    } catch (e: any) {
      setRunsError(e?.message || "Could not load article history.");
    } finally {
      setRunsLoading(false);
    }
  }, []);

  const loadRunDetail = useCallback(async (id: string, showSpinner = false) => {
    if (showSpinner) setDetailLoading(true);
    try {
      const detail = await api.getWorkflow(id);
      setRunDetail(detail);
      setError(null);
    } catch (e: any) {
      setError(e?.message || "Could not load article details.");
    } finally {
      if (showSpinner) setDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    checkHealth();
    loadRuns();
  }, [checkHealth, loadRuns]);

  useEffect(() => {
    if (selectedId) {
      setApprovedCheck(false);
      loadRunDetail(selectedId, true);
    } else {
      setRunDetail(null);
    }
  }, [selectedId, loadRunDetail]);

  // Focus the tab relevant to the current stage when opening a run
  useEffect(() => {
    if (!runDetail) return;
    if (runDetail.status === "awaiting_checkpoint_1") setActiveTab("research");
    else if (runDetail.status === "awaiting_checkpoint_2") setActiveTab("draft");
    else if (runDetail.status === "awaiting_checkpoint_3" || runDetail.status === "completed") {
      setActiveTab("layout");
    }
  }, [runDetail?.id, runDetail?.status]);

  useEffect(() => {
    if (!selectedId || runDetail?.status !== "running") return;
    const timer = setInterval(() => {
      loadRunDetail(selectedId, false);
      loadRuns();
    }, 2500);
    return () => clearInterval(timer);
  }, [selectedId, runDetail?.status, loadRunDetail, loadRuns]);

  const filteredRuns = useMemo(() => {
    const q = runFilter.trim().toLowerCase();
    if (!q) return runs;
    return runs.filter((r) => r.topic.toLowerCase().includes(q) || r.status.toLowerCase().includes(q));
  }, [runs, runFilter]);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim() || creating) return;
    setCreating(true);
    setError(null);
    try {
      const created = await api.startWorkflow({
        topic: topic.trim(),
        target_audience: audience.trim() || "general readers",
        tone: tone.trim() || "clear and engaging",
        keywords: keywords
          .split(",")
          .map((k) => k.trim())
          .filter(Boolean),
        target_word_count: wordCount,
        max_sources: 4,
        platform: "html",
        model,
      });
      setSelectedId(created.id);
      setRunDetail(created);
      setActiveTab("research");
      setTopic("");
      setDrawerOpen(false);
      loadRuns();
    } catch (e: any) {
      setError(e?.message || "Failed to start workflow.");
    } finally {
      setCreating(false);
    }
  };

  const handleCheckpoint = async (approved: boolean) => {
    if (!runDetail || advancing) return;
    setAdvancing(true);
    setError(null);
    try {
      const updated = await api.approveCheckpoint(runDetail.id, {
        approved,
        feedback: feedback.trim() || null,
        model: stepModel,
      });
      setRunDetail(updated);
      setApprovedCheck(false);
      setFeedback("");
      loadRuns();
    } catch (e: any) {
      setError(e?.message || "Could not submit checkpoint decision.");
    } finally {
      setAdvancing(false);
    }
  };

  const showGate =
    Boolean(runDetail) &&
    (runDetail!.status.startsWith("awaiting_checkpoint") ||
      (runDetail!.status === "failed" && Boolean(runDetail!.state?.outline)));

  const statusBadge = runDetail ? formatStatus(runDetail.status) : null;
  const st = runDetail?.state || {};
  const totalDurationSec = useMemo(
    () => ((runDetail?.logs || []).reduce((acc, l) => acc + (l.duration_ms || 0), 0) / 1000).toFixed(1),
    [runDetail]
  );

  return (
    <div className="app-shell">
      <div className="mobile-topbar">
        <button
          type="button"
          className="btn-secondary"
          aria-label="Open article history"
          onClick={() => setDrawerOpen(true)}
        >
          ☰ Articles ({runs.length})
        </button>
        <span className="brand-title" style={{ fontSize: "1.05rem" }}>AutoBlog AI</span>
        <button
          type="button"
          className="btn-primary"
          onClick={() => {
            setSelectedId(null);
            setDrawerOpen(false);
          }}
        >
          + New
        </button>
      </div>

      <div
        className={`drawer-backdrop ${drawerOpen ? "open" : ""}`}
        onClick={() => setDrawerOpen(false)}
        aria-hidden="true"
      />

      <aside className={`sidebar ${drawerOpen ? "open" : ""}`} aria-label="Article navigation">
        <div>
          <div className="brand-row">
            <h2 className="brand-title">AutoBlog AI</h2>
            <span
              className={`conn-pill ${
                backendOk === null ? "checking" : backendOk ? "online" : "offline"
              }`}
            >
              {backendOk === null ? "Checking..." : backendOk ? "Connected" : "Offline"}
            </span>
          </div>
          <p className="brand-sub">Editorial Studio</p>
        </div>

        <button
          type="button"
          className="btn-primary full-width"
          onClick={() => {
            setSelectedId(null);
            setDrawerOpen(false);
          }}
        >
          + New Article
        </button>

        <div className="sidebar-section">
          <div className="sidebar-heading">
            <span>Articles ({runs.length})</span>
            {drawerOpen && (
              <button type="button" className="btn-ghost" onClick={() => setDrawerOpen(false)}>
                Close
              </button>
            )}
          </div>

          <input
            type="search"
            aria-label="Filter articles"
            placeholder="Search articles..."
            value={runFilter}
            onChange={(e) => setRunFilter(e.target.value)}
          />

          {runsLoading && <div className="sidebar-state-box">Loading article history...</div>}

          {runsError && (
            <div className="sidebar-state-box" role="alert">
              <div>Could not load history.</div>
              <button
                type="button"
                className="btn-secondary"
                style={{ marginTop: "0.45rem" }}
                onClick={loadRuns}
              >
                Retry
              </button>
            </div>
          )}

          {!runsLoading && !runsError && filteredRuns.length === 0 && (
            <div className="sidebar-empty">
              {runs.length === 0
                ? "No articles yet. Write your first topic on the right."
                : "No matching articles."}
            </div>
          )}

          <div className="run-list">
            {filteredRuns.map((r) => {
              const badge = formatStatus(r.status);
              return (
                <button
                  key={r.id}
                  type="button"
                  className={`run-item ${selectedId === r.id ? "active" : ""}`}
                  onClick={() => {
                    setSelectedId(r.id);
                    setDrawerOpen(false);
                  }}
                >
                  <span className="run-item-title">{r.topic}</span>
                  <div className="run-item-meta">
                    <span className={`badge ${badge.cls}`}>{badge.label}</span>
                    <span>${r.total_cost_usd.toFixed(4)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      </aside>

      <main className="main-content">
        <div className="workspace-container">
          {backendOk === false && (
            <div className="banner banner-err" role="alert">
              <span>
                <strong>Backend API is unreachable.</strong> Start FastAPI with{" "}
                <code>uvicorn autoblog.api.main:app --reload</code>.
              </span>
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  checkHealth();
                  loadRuns();
                }}
              >
                Reconnect
              </button>
            </div>
          )}

          {error && (
            <div className="banner banner-err" role="alert">
              <span>{error}</span>
            </div>
          )}

          {!selectedId ? (
            <form className="composer-sheet" onSubmit={handleStart}>
              <div>
                <span className="composer-kicker">New Editorial Piece</span>
                <h2>What would you like to write about?</h2>
                <p className="composer-lead">
                  AutoBlog researches verified sources and proposes an outline first. Nothing is drafted or published without your review.
                </p>
              </div>

              <label className="field-label">
                Article Topic
                <input
                  type="text"
                  required
                  className="topic-input"
                  placeholder="e.g., How Bisleri Made a Comeback in India in 2026"
                  value={topic}
                  onChange={(e) => setTopic(e.target.value)}
                />
              </label>

              <details className="preferences-disclosure">
                <summary>
                  <span>Editorial Preferences & Model Settings</span>
                  <span className="small muted">Optional — defaults ready</span>
                </summary>
                <div className="preferences-grid">
                  <label className="field-label">
                    Target Readers
                    <input type="text" value={audience} onChange={(e) => setAudience(e.target.value)} />
                    <span className="field-hint">Shapes examples and technical depth.</span>
                  </label>
                  <label className="field-label">
                    Voice & Tone
                    <input type="text" value={tone} onChange={(e) => setTone(e.target.value)} />
                    <span className="field-hint">e.g., engaging, analytical, storytelling.</span>
                  </label>
                  <label className="field-label">
                    Focus Keywords (comma-separated)
                    <input
                      type="text"
                      placeholder="Optional SEO keywords"
                      value={keywords}
                      onChange={(e) => setKeywords(e.target.value)}
                    />
                  </label>
                  <label className="field-label">
                    AI Model
                    <select value={model} onChange={(e) => setModel(e.target.value)}>
                      <option value="ollama/llama3.2:3b">Local Private — Ollama Llama 3.2 (Free)</option>
                      <option value="gemini/gemini-3.5-flash">Cloud Fast — Gemini 3.5 Flash</option>
                      <option value="openai/gpt-4o-mini">Cloud — OpenAI GPT-4o Mini</option>
                    </select>
                    <span className="field-hint">You can switch models before every stage.</span>
                  </label>
                </div>
                <label className="field-label" style={{ marginTop: "1rem" }}>
                  Target Length: {wordCount.toLocaleString()} words (~{Math.max(2, Math.round(wordCount / 240))} min read)
                  <input
                    type="range"
                    min={500}
                    max={3500}
                    step={250}
                    value={wordCount}
                    onChange={(e) => setWordCount(Number(e.target.value))}
                  />
                </label>
              </details>

              <div className="row-compact" style={{ justifyContent: "flex-end" }}>
                <button type="submit" className="btn-primary" disabled={creating || !topic.trim()}>
                  {creating ? "Starting Research..." : "Research & Build Outline →"}
                </button>
              </div>
            </form>
          ) : detailLoading && !runDetail ? (
            <div className="paper-sheet">Loading article workspace...</div>
          ) : runDetail ? (
            <div>
              <header className="article-header">
                <div className="article-header-top">
                  <h1>{runDetail.topic}</h1>
                  {statusBadge && <span className={`badge ${statusBadge.cls}`}>{statusBadge.label}</span>}
                </div>
                <div className="article-meta-line">
                  <span>Current stage: <strong>{runDetail.current_stage}</strong></span>
                  <span>{runDetail.total_tokens.toLocaleString()} tokens</span>
                  <span>${runDetail.total_cost_usd.toFixed(5)}</span>
                  <span>{totalDurationSec}s elapsed</span>
                </div>
                <PipelineStepper run={runDetail} />
              </header>

              {runDetail.status === "running" && (
                <div className="banner banner-info" role="status">
                  <span>
                    Working on <strong>{runDetail.current_stage}</strong> — refreshing automatically every 2.5 seconds.
                  </span>
                </div>
              )}

              {runDetail.error_message && (
                <div className="banner banner-err" role="alert">
                  <span><strong>Error:</strong> {runDetail.error_message}</span>
                </div>
              )}

              <div className="stage-tabs" role="tablist" aria-label="Article workspace stages">
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "research"}
                  className={`stage-tab ${activeTab === "research" ? "active" : ""}`}
                  onClick={() => setActiveTab("research")}
                >
                  1. Research & Outline
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "draft"}
                  className={`stage-tab ${activeTab === "draft" ? "active" : ""}`}
                  onClick={() => setActiveTab("draft")}
                >
                  2. Draft, Quality & SEO
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "layout"}
                  className={`stage-tab ${activeTab === "layout" ? "active" : ""}`}
                  onClick={() => setActiveTab("layout")}
                >
                  3. Visual Layout & Publish
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={activeTab === "telemetry"}
                  className={`stage-tab ${activeTab === "telemetry" ? "active" : ""}`}
                  onClick={() => setActiveTab("telemetry")}
                >
                  Telemetry ({runDetail.logs.length})
                </button>
              </div>

              {activeTab === "research" && (
                <div className="stack">
                  {!st.plan && !st.outline && (
                    <div className="paper-sheet muted">
                      Research and outline are still running. They will appear here as each agent completes.
                    </div>
                  )}

                  {st.plan && (
                    <section className="paper-sheet">
                      <h2 className="section-title">Editorial Strategy</h2>
                      <div className="kv-grid">
                        <div>
                          <div className="kv-label">Working Title</div>
                          <p className="kv-value">{st.plan.working_title}</p>
                        </div>
                        <div>
                          <div className="kv-label">Target Reader</div>
                          <p className="kv-value">{st.plan.reader_persona}</p>
                        </div>
                        <div>
                          <div className="kv-label">Editorial Angle</div>
                          <p className="kv-value">{st.plan.angle}</p>
                        </div>
                        <div>
                          <div className="kv-label">Core Thesis</div>
                          <p className="kv-value">{st.plan.thesis}</p>
                        </div>
                      </div>
                      {st.plan.guardrails?.length > 0 && (
                        <div className="guardrails-note">
                          <strong>Scope Guardrails</strong>
                          <ul>
                            {st.plan.guardrails.map((g: string, i: number) => (
                              <li key={i}>{g}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </section>
                  )}

                  {st.outline && (
                    <section className="paper-sheet">
                      <h2 className="section-title">
                        Article Outline ({st.outline.total_target_words} target words)
                      </h2>
                      <p className="muted">{st.outline.introduction_hook}</p>
                      <div className="outline-list">
                        {st.outline.sections?.map((sec: any) => (
                          <div key={sec.section_id} className="outline-row">
                            <div className="outline-row-head">
                              <strong>{sec.heading}</strong>
                              <span className="badge badge-muted">~{sec.target_words} words</span>
                            </div>
                            <ul>
                              {(sec.key_points || []).map((kp: string, idx: number) => (
                                <li key={idx}>{kp}</li>
                              ))}
                            </ul>
                          </div>
                        ))}
                      </div>
                    </section>
                  )}

                  {st.research?.sources?.length > 0 && (
                    <section className="paper-sheet">
                      <h2 className="section-title">Verified Sources</h2>
                      {st.research.sources.map((src: any) => (
                        <div key={src.id} className="source-item">
                          <span className="source-id">[{src.id}]</span>
                          <div>
                            <a href={src.url} target="_blank" rel="noreferrer">{src.title}</a>
                            <div className="small muted">{src.relevance_note}</div>
                          </div>
                        </div>
                      ))}
                    </section>
                  )}

                  {showGate && (runDetail.status === "awaiting_checkpoint_1" || runDetail.status === "failed") && (
                    <CheckpointGate
                      run={runDetail}
                      stepModel={stepModel}
                      setStepModel={setStepModel}
                      feedback={feedback}
                      setFeedback={setFeedback}
                      approvedCheck={approvedCheck}
                      setApprovedCheck={setApprovedCheck}
                      submitting={advancing}
                      onApprove={handleCheckpoint}
                    />
                  )}
                </div>
              )}

              {activeTab === "draft" && (
                <div className="stack">
                  <div className="kpi-strip">
                    <div className="kpi-item">
                      <span>Word Count</span>
                      <strong>{st.draft?.total_word_count || 0}</strong>
                    </div>
                    <div className="kpi-item">
                      <span>Fact-Checker</span>
                      <strong>
                        {st.fact_check
                          ? st.fact_check.passed
                            ? "Passed"
                            : `${st.fact_check.unsupported_count} Flagged`
                          : "Pending"}
                      </strong>
                    </div>
                    <div className="kpi-item">
                      <span>Editorial Critic</span>
                      <strong>{st.critic ? `${st.critic.overall_score} / 10` : "Pending"}</strong>
                    </div>
                    <div className="kpi-item">
                      <span>Primary Keyword</span>
                      <strong>{st.seo?.primary_keyword || "Pending"}</strong>
                    </div>
                  </div>

                  {st.seo && (
                    <section className="paper-sheet">
                      <h2 className="section-title">Search Metadata</h2>
                      <p><strong>SEO Title:</strong> {st.seo.seo_title}</p>
                      <p><strong>Slug:</strong> <code>/{st.seo.slug}</code></p>
                      <p style={{ marginBottom: 0 }}><strong>Meta Description:</strong> {st.seo.meta_description}</p>
                    </section>
                  )}

                  {st.fact_check && (
                    <section className="paper-sheet">
                      <h2 className="section-title">Fact-Check Audit</h2>
                      {st.fact_check.claims_checked?.map((c: any, idx: number) => (
                        <div key={idx} className="claim-row">
                          <span className={`badge ${c.verdict === "supported" ? "badge-ok" : "badge-wait"}`}>
                            {c.verdict}
                          </span>
                          <span>{c.claim}</span>
                        </div>
                      ))}
                    </section>
                  )}

                  <section className="paper-sheet">
                    <h2 className="section-title">Generated Draft</h2>
                    <div className="article-prose">
                      {st.draft?.full_markdown || "Draft has not been generated yet. Approve Checkpoint 1 to write the article."}
                    </div>
                  </section>

                  {showGate && (runDetail.status === "awaiting_checkpoint_2" || runDetail.status === "failed") && (
                    <CheckpointGate
                      run={runDetail}
                      stepModel={stepModel}
                      setStepModel={setStepModel}
                      feedback={feedback}
                      setFeedback={setFeedback}
                      approvedCheck={approvedCheck}
                      setApprovedCheck={setApprovedCheck}
                      submitting={advancing}
                      onApprove={handleCheckpoint}
                    />
                  )}
                </div>
              )}

              {activeTab === "layout" && (
                <div className="stack">
                  {showGate && runDetail.status === "awaiting_checkpoint_3" && (
                    <CheckpointGate
                      run={runDetail}
                      stepModel={stepModel}
                      setStepModel={setStepModel}
                      feedback={feedback}
                      setFeedback={setFeedback}
                      approvedCheck={approvedCheck}
                      setApprovedCheck={setApprovedCheck}
                      submitting={advancing}
                      onApprove={handleCheckpoint}
                    />
                  )}
                  <LayoutStudio run={runDetail} onPublished={() => loadRunDetail(runDetail.id, false)} />
                </div>
              )}

              {activeTab === "telemetry" && (
                <div className="stack">
                  <section className="paper-sheet">
                    <h2 className="section-title">Agent Execution Log</h2>
                    {runDetail.logs.length === 0 ? (
                      <p className="muted">No agent calls recorded yet.</p>
                    ) : (
                      <table className="log-table">
                        <thead>
                          <tr>
                            <th>Agent</th>
                            <th>Status</th>
                            <th>Tokens</th>
                            <th>Cost</th>
                            <th>Duration</th>
                          </tr>
                        </thead>
                        <tbody>
                          {runDetail.logs.map((l, idx) => (
                            <tr key={idx}>
                              <td><strong>{l.agent_name}</strong></td>
                              <td>
                                <span className={`badge ${l.status === "success" ? "badge-ok" : "badge-err"}`}>
                                  {l.status}
                                </span>
                              </td>
                              <td>{l.total_tokens.toLocaleString()}</td>
                              <td>${l.estimated_cost_usd.toFixed(5)}</td>
                              <td>{(l.duration_ms / 1000).toFixed(1)}s</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </section>
                </div>
              )}
            </div>
          ) : null}
        </div>
      </main>
    </div>
  );
}
