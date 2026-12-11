"""AutoBlog AI — Initial Streamlit Editorial Dashboard."""

import os
import time

import httpx
import streamlit as st

from api_client import AutoBlogAPIClient

st.set_page_config(
    page_title="AutoBlog AI — Editorial Studio",
    page_icon="✍️",
    layout="wide",
)

DEFAULT_API_URL = os.getenv("AUTOBLOG_API_URL", "http://127.0.0.1:8000")

if "selected_run_id" not in st.session_state:
    st.session_state.selected_run_id = None


def _get_client() -> AutoBlogAPIClient:
    api_url = st.session_state.get("api_url", DEFAULT_API_URL)
    return AutoBlogAPIClient(base_url=api_url)


def _render_sidebar(client: AutoBlogAPIClient) -> None:
    with st.sidebar:
        st.title("✍️ AutoBlog AI")
        st.caption("Multi-Agent Editorial Studio")

        st.text_input("Backend API URL", value=DEFAULT_API_URL, key="api_url")

        try:
            health = client.health()
            st.success(f"Backend Online ({health.get('environment', 'dev')})")
            providers = health.get("providers", {})
            active = [k for k, v in providers.items() if v]
            st.caption(f"Configured: {', '.join(active) if active else 'None'}")
        except Exception as exc:
            st.error(f"Backend Offline: {exc}")
            return

        st.divider()
        if st.button("➕ New Blog Post", use_container_width=True, type="primary"):
            st.session_state.selected_run_id = None
            st.rerun()

        st.subheader("Workflow History")
        try:
            runs = client.list_workflows()
        except Exception as exc:
            st.warning(f"Could not load runs: {exc}")
            return

        if not runs:
            st.info("No workflow runs yet.")
            return

        for run in runs[:15]:
            label = f"{run['topic'][:34]}...\n[{run['status']}]" if len(run["topic"]) > 34 else f"{run['topic']}\n[{run['status']}]"
            if st.button(label, key=f"run_{run['id']}", use_container_width=True):
                st.session_state.selected_run_id = run["id"]
                st.rerun()


def _render_new_workflow_form(client: AutoBlogAPIClient) -> None:
    st.header("Start a New Blog Workflow")
    st.write("Stage 1 runs **Researcher → Source Validator → Planner → Outline**, then pauses for your approval at **Checkpoint 1**.")

    with st.form("start_workflow_form"):
        topic = st.text_input("Blog Topic", placeholder="e.g., Multi-Agent AI Workflows in Production")
        col1, col2 = st.columns(2)
        with col1:
            target_audience = st.text_input("Target Audience", value="software developers and AI builders")
            keywords_raw = st.text_input("Keywords (comma-separated)", value="LangGraph, context engineering, human-in-the-loop")
            model_choice = st.selectbox(
                "LLM Model",
                options=["ollama/llama3.2:3b", "gemini/gemini-3.5-flash", "openai/gpt-4o-mini", "Custom..."],
                index=0,
            )
        with col2:
            tone = st.text_input("Tone", value="practical, authoritative, and engineering-focused")
            target_word_count = st.slider("Target Word Count", min_value=500, max_value=4000, value=1500, step=250)
            max_sources = st.slider("Max Research Sources", min_value=2, max_value=10, value=4)
            platform = st.selectbox("Target Export / Platform", options=["markdown", "html", "devto", "hashnode", "ghost", "wordpress"])

        custom_model = st.text_input("Custom Model (only if 'Custom...' selected)", value="")
        submitted = st.form_submit_button("🚀 Start Workflow", type="primary")

    if submitted:
        if not topic.strip():
            st.error("Please enter a blog topic.")
            return
        chosen_model = custom_model.strip() if model_choice == "Custom..." else model_choice
        payload = {
            "topic": topic.strip(),
            "target_audience": target_audience.strip(),
            "tone": tone.strip(),
            "keywords": [k.strip() for k in keywords_raw.split(",") if k.strip()],
            "target_word_count": target_word_count,
            "max_sources": max_sources,
            "platform": platform,
            "model": chosen_model or None,
        }
        with st.spinner("Running Stage 1 (Research → Validate → Plan → Outline)..."):
            try:
                result = client.start_workflow(payload)
                st.session_state.selected_run_id = result["id"]
                st.rerun()
            except httpx.HTTPStatusError as exc:
                st.error(f"API Error ({exc.response.status_code}): {exc.response.text}")
            except Exception as exc:
                st.error(f"Request failed: {exc}")


def _render_checkpoint_controls(client: AutoBlogAPIClient, run: dict) -> None:
    status = run["status"]
    state = run.get("state", {})
    checkpoint_labels = {
        "awaiting_checkpoint_1": ("Checkpoint 1: Approve Research & Outline", "Approve & Draft Article"),
        "awaiting_checkpoint_2": ("Checkpoint 2: Approve Draft, Fact-Check, SEO & Visuals", "Approve & Prepare Export"),
        "awaiting_checkpoint_3": ("Checkpoint 3: Final Publish / Export Approval", "Final Approve & Complete"),
    }

    can_retry_failed = status == "failed" and bool(state.get("outline") or state.get("visual") or state.get("publish_package"))
    if status not in checkpoint_labels and not can_retry_failed:
        return

    if can_retry_failed:
        title, approve_btn_text = ("Retry Failed Stage from Last Checkpoint", "Retry Next Stage")
    else:
        title, approve_btn_text = checkpoint_labels[status]

    st.warning(f"⏸️ **{title}**")

    model_options = ["gemini/gemini-3.5-flash", "ollama/llama3.2:3b", "openai/gpt-4o-mini", "Custom..."]
    current_model = state.get("model") or "gemini/gemini-3.5-flash"
    default_idx = model_options.index(current_model) if current_model in model_options else 0
    selected_model = st.selectbox(
        "LLM Model for Next Step",
        options=model_options,
        index=default_idx,
        key=f"model_{run['id']}",
    )
    custom_step_model = ""
    if selected_model == "Custom...":
        custom_step_model = st.text_input("Custom Model Name", value=current_model, key=f"custom_model_{run['id']}")
    chosen_model = custom_step_model.strip() if selected_model == "Custom..." else selected_model

    feedback = st.text_area("Optional revision feedback (used if you click Request Revision)", key=f"fb_{run['id']}")
    approved_checked = st.checkbox(
        "I have reviewed this stage's output and approve proceeding to the next stage.",
        key=f"approve_chk_{run['id']}_{status}",
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        proceed_label = "Proceed to Next Stage" if not can_retry_failed else "Proceed (Retry Next Stage)"
        if st.button(
            f"➡️ {proceed_label}",
            type="primary",
            use_container_width=True,
            disabled=not approved_checked,
        ):
            with st.spinner(f"Starting next stage with {chosen_model}..."):
                try:
                    client.approve_checkpoint(run["id"], approved=True, model=chosen_model)
                    st.rerun()
                except httpx.ReadTimeout:
                    st.warning("Still processing in the backend — click the run in the sidebar in a minute to refresh.")
                except httpx.HTTPStatusError as exc:
                    st.error(f"Approval failed ({exc.response.status_code}): {exc.response.text}")
    with col2:
        if not can_retry_failed and st.button(
            "🔄 Request Revision",
            use_container_width=True,
            disabled=approved_checked,
        ):
            with st.spinner(f"Re-running stage with {chosen_model}..."):
                try:
                    client.approve_checkpoint(
                        run["id"],
                        approved=False,
                        feedback=feedback.strip() or None,
                        model=chosen_model,
                    )
                    st.rerun()
                except httpx.ReadTimeout:
                    st.warning("Still processing in the backend — click the run in the sidebar in a minute to refresh.")
                except httpx.HTTPStatusError as exc:
                    st.error(f"Revision failed ({exc.response.status_code}): {exc.response.text}")


def _render_research_outline_tab(state: dict) -> None:
    research = state.get("research")
    plan = state.get("plan")
    outline = state.get("outline")

    if plan:
        st.subheader("Editorial Plan")
        st.markdown(f"**Working Title:** {plan.get('working_title')}")
        st.markdown(f"**Angle:** {plan.get('angle')}")
        st.markdown(f"**Thesis:** {plan.get('thesis')}")
        with st.expander("Key Takeaways & Guardrails"):
            st.markdown("**Key Takeaways:**")
            for t in plan.get("key_takeaways", []):
                st.markdown(f"- {t}")
            st.markdown("**Guardrails:**")
            for g in plan.get("guardrails", []):
                st.markdown(f"- {g}")

    if outline:
        st.subheader(f"Article Outline ({outline.get('total_target_words', 0)} target words)")
        st.caption(f"Hook: {outline.get('introduction_hook', '')}")
        for sec in outline.get("sections", []):
            with st.expander(f"## {sec['heading']} (~{sec['target_words']} words) | Sources: {sec.get('assigned_sources', [])}"):
                for p in sec.get("key_points", []):
                    st.markdown(f"- {p}")

    if research:
        st.subheader("Grounded Sources")
        for s in research.get("sources", []):
            st.markdown(f"- **[{s['id']}]** [{s['title']}]({s['url']}) — *{s.get('relevance_note', '')}*")


def _render_draft_quality_tab(state: dict) -> None:
    draft = state.get("draft")
    fact_check = state.get("fact_check")
    critic = state.get("critic")

    if not draft:
        st.info("Draft not generated yet. Approve Checkpoint 1 to run Stage 2.")
        return

    col1, col2 = st.columns(2)
    with col1:
        if fact_check:
            badge = "PASSED" if fact_check.get("passed") else "ISSUES FOUND"
            st.metric("Fact-Checker", badge, f"{fact_check.get('unsupported_count', 0)} unsupported")
    with col2:
        if critic:
            st.metric("Critic Score", f"{critic.get('overall_score', '-')}/10", "Passed" if critic.get("passed") else "Needs Polish")

    if fact_check:
        with st.expander("Fact-Check Details"):
            for c in fact_check.get("claims_checked", []):
                st.markdown(f"- **[{c['verdict']}]** {c['claim']} *(Source: {c.get('cited_source_id')})*")

    if critic:
        with st.expander("Critic Review Details"):
            st.write(critic.get("revision_instructions", ""))
            for issue in critic.get("issues", []):
                st.markdown(f"- **[{issue['severity']}] {issue['section']}**: {issue['issue']} → *{issue['recommendation']}*")

    st.divider()
    st.subheader(f"Article Draft ({draft.get('total_word_count', 0)} words)")
    st.markdown(draft.get("full_markdown", ""))


def _render_seo_visual_export_tab(state: dict) -> None:
    seo = state.get("seo")
    visual = state.get("visual")
    pkg = state.get("publish_package")

    if seo:
        st.subheader("SEO Metadata")
        st.markdown(f"- **SEO Title:** {seo.get('seo_title')}")
        st.markdown(f"- **Slug:** `{seo.get('slug')}`")
        st.markdown(f"- **Meta Description:** {seo.get('meta_description')}")
        st.markdown(f"- **Primary Keyword:** `{seo.get('primary_keyword')}` | **Secondary:** {', '.join(seo.get('secondary_keywords', []))}")

    if visual:
        st.subheader("Visual Assets & Diagrams")
        st.markdown(f"**Hero Image Prompt:** {visual.get('hero_image_prompt')}")
        st.markdown(f"**Alt Text:** {visual.get('hero_alt_text')}")
        for diag in visual.get("section_diagrams", []):
            with st.expander(f"Diagram: {diag.get('section_heading')} — {diag.get('caption')}"):
                st.code(diag.get("mermaid_code", ""), language="mermaid")

    if pkg:
        st.subheader("Export Package")
        st.markdown(f"**Social Teaser:** {pkg.get('social_teaser')}")
        st.download_button(
            label=f"⬇️ Download {pkg.get('filename', 'article.md')}",
            data=pkg.get("formatted_content", ""),
            file_name=pkg.get("filename", "article.md"),
            mime="text/markdown" if pkg.get("filename", "").endswith(".md") else "text/html",
            type="primary",
        )
        with st.expander("Preview Formatted Export"):
            st.code(pkg.get("formatted_content", ""), language="markdown")


def _render_telemetry_tab(client: AutoBlogAPIClient, run: dict) -> None:
    st.subheader("Agent Execution Logs")
    logs = run.get("logs", [])
    if logs:
        st.dataframe(logs, use_container_width=True)
    else:
        st.info("No agent logs recorded yet.")

    st.subheader("Saved Article Versions")
    try:
        versions = client.get_versions(run["id"])
        for v in versions:
            with st.expander(f"v{v['version_number']} — {v['stage']} | {v['title']}"):
                st.markdown(v["markdown"])
    except Exception as exc:
        st.warning(f"Could not load versions: {exc}")


def _render_run_detail(client: AutoBlogAPIClient, run_id: str) -> None:
    try:
        run = client.get_workflow(run_id)
    except Exception as exc:
        st.error(f"Could not load workflow {run_id}: {exc}")
        return

    st.header(run["topic"])
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Status", run["status"])
    c2.metric("Stage", run["current_stage"])
    c3.metric("Total Tokens", f"{run['total_tokens']:,}")
    c4.metric("Total Cost", f"${run['total_cost_usd']:.5f}")

    if run.get("error_message"):
        st.error(f"Workflow Error: {run['error_message']}")

    if run["status"] == "running":
        st.info(f"🔄 **Workflow is running** — last completed stage: `{run['current_stage']}`. Auto-refreshing...")

    _render_checkpoint_controls(client, run)

    state = run.get("state", {})
    tab1, tab2, tab3, tab4 = st.tabs([
        "📚 Research & Outline",
        "📝 Draft & Quality",
        "🚀 SEO, Visuals & Export",
        "📊 Telemetry & Versions",
    ])
    with tab1:
        _render_research_outline_tab(state)
    with tab2:
        _render_draft_quality_tab(state)
    with tab3:
        _render_seo_visual_export_tab(state)
    with tab4:
        _render_telemetry_tab(client, run)

    if run["status"] == "running":
        time.sleep(2.5)
        st.rerun()


def main() -> None:
    client = _get_client()
    _render_sidebar(client)

    if st.session_state.selected_run_id:
        _render_run_detail(client, st.session_state.selected_run_id)
    else:
        _render_new_workflow_form(client)


if __name__ == "__main__":
    main()
