"""Streamlit dashboard for Amar's AI Assistant."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import streamlit as st
import pandas as pd

# ── Paths ────────────────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
DB_PATH = PROJECT_ROOT / "data" / "activities.db"
REPORTS_DIR = PROJECT_ROOT / "data" / "reports"


# ── Database helpers ─────────────────────────────────────────────────────────

@st.cache_resource
def get_connection():
    """Return a shared read-only SQLite connection."""
    if not DB_PATH.exists():
        return None
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def query_df(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Run a query and return a DataFrame."""
    conn = get_connection()
    if conn is None:
        return pd.DataFrame()
    return pd.read_sql_query(sql, conn, params=params)


# ── Page config ──────────────────────────────────────────────────────────────

st.set_page_config(
    page_title="Amar's AI Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar ──────────────────────────────────────────────────────────────────

st.sidebar.title("🤖 Amar's AI Assistant")
page = st.sidebar.radio(
    "Navigate",
    ["📊 Overview", "📈 Activity Timeline", "🔍 Activity Explorer", "🧩 Patterns", "🤖 Agents", "📝 Reports", "🔎 Search", "💬 Chat"],
)

st.sidebar.markdown("---")

# Time range filter
range_options = {
    "Last hour": timedelta(hours=1),
    "Today": timedelta(hours=datetime.now().hour, minutes=datetime.now().minute),
    "Last 24 hours": timedelta(days=1),
    "Last 7 days": timedelta(days=7),
    "Last 30 days": timedelta(days=30),
    "All time": None,
}
selected_range = st.sidebar.selectbox("Time range", list(range_options.keys()), index=2)
delta = range_options[selected_range]
since = (datetime.now() - delta).isoformat() if delta else "2000-01-01"

# Auto-refresh
auto_refresh = st.sidebar.checkbox("Auto-refresh (30s)", value=False)
if auto_refresh:
    st.cache_resource.clear()
    import time
    st.sidebar.caption(f"Last refreshed: {datetime.now().strftime('%H:%M:%S')}")

st.sidebar.markdown("---")
if st.sidebar.button("🔄 Refresh now"):
    st.cache_resource.clear()
    st.rerun()

# ── Guard: no DB ─────────────────────────────────────────────────────────────

if get_connection() is None:
    st.error("Database not found. Start the assistant first: `amar-assist start`")
    st.stop()


# ══════════════════════════════════════════════════════════════════════════════
# PAGES
# ══════════════════════════════════════════════════════════════════════════════

if page == "📊 Overview":
    st.title("📊 Overview")

    # ── KPI row ──────────────────────────────────────────────────────────────
    today_start = datetime.now().replace(hour=0, minute=0, second=0).isoformat()
    week_start = (datetime.now() - timedelta(days=7)).isoformat()

    kpi = query_df("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN timestamp >= ? THEN 1 ELSE 0 END) as today,
            SUM(CASE WHEN timestamp >= ? THEN 1 ELSE 0 END) as week
        FROM activities
    """, (today_start, week_start))

    col1, col2, col3, col4 = st.columns(4)
    total = int(kpi["total"].iloc[0]) if not kpi.empty else 0
    today_count = int(kpi["today"].iloc[0]) if not kpi.empty else 0
    week_count = int(kpi["week"].iloc[0]) if not kpi.empty else 0

    col1.metric("Today", f"{today_count:,}")
    col2.metric("This Week", f"{week_count:,}")
    col3.metric("Total Activities", f"{total:,}")

    # Session count
    sessions = query_df("SELECT COUNT(*) as cnt FROM sessions")
    col4.metric("Sessions", int(sessions["cnt"].iloc[0]) if not sessions.empty else 0)

    st.markdown("---")

    # ── Category breakdown ───────────────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Activity by Category")
        by_type = query_df("""
            SELECT type as Category, COUNT(*) as Count
            FROM activities WHERE timestamp >= ?
            GROUP BY type ORDER BY Count DESC
        """, (since,))
        if not by_type.empty:
            st.bar_chart(by_type.set_index("Category"))
        else:
            st.info("No activities yet.")

    with col_right:
        st.subheader("Activity by Source")
        by_source = query_df("""
            SELECT source as Source, COUNT(*) as Count
            FROM activities WHERE timestamp >= ?
            GROUP BY source ORDER BY Count DESC LIMIT 15
        """, (since,))
        if not by_source.empty:
            st.bar_chart(by_source.set_index("Source"))
        else:
            st.info("No activities yet.")

    # ── Recent activities ────────────────────────────────────────────────────
    st.subheader("Recent Activities")
    recent = query_df("""
        SELECT timestamp as Time, type as Category, source as Source, title as Title
        FROM activities ORDER BY timestamp DESC LIMIT 20
    """)
    if not recent.empty:
        recent["Time"] = pd.to_datetime(recent["Time"]).dt.strftime("%H:%M:%S")
        st.dataframe(recent, use_container_width=True, hide_index=True)
    else:
        st.info("No activities recorded yet. Run `amar-assist start` to begin tracking.")


elif page == "📈 Activity Timeline":
    st.title("📈 Activity Timeline")

    # ── Hourly histogram ─────────────────────────────────────────────────────
    st.subheader("Activities per Hour")
    hourly = query_df("""
        SELECT
            CAST(strftime('%H', timestamp) AS INTEGER) as Hour,
            COUNT(*) as Count
        FROM activities WHERE timestamp >= ?
        GROUP BY Hour ORDER BY Hour
    """, (since,))
    if not hourly.empty:
        st.bar_chart(hourly.set_index("Hour"))
    else:
        st.info("No data for this time range.")

    # ── Category over time ───────────────────────────────────────────────────
    st.subheader("Categories Over Time")
    cat_time = query_df("""
        SELECT
            strftime('%Y-%m-%d %H:00', timestamp) as Hour,
            type as Category,
            COUNT(*) as Count
        FROM activities WHERE timestamp >= ?
        GROUP BY Hour, Category ORDER BY Hour
    """, (since,))
    if not cat_time.empty:
        pivot = cat_time.pivot_table(index="Hour", columns="Category", values="Count", fill_value=0)
        st.area_chart(pivot)

    # ── Daily summary ────────────────────────────────────────────────────────
    st.subheader("Daily Activity Count")
    daily = query_df("""
        SELECT
            strftime('%Y-%m-%d', timestamp) as Date,
            COUNT(*) as Count
        FROM activities WHERE timestamp >= ?
        GROUP BY Date ORDER BY Date
    """, (since,))
    if not daily.empty:
        st.bar_chart(daily.set_index("Date"))


elif page == "🔍 Activity Explorer":
    st.title("🔍 Activity Explorer")

    # ── Filters ──────────────────────────────────────────────────────────────
    col_f1, col_f2, col_f3 = st.columns(3)

    categories = query_df("SELECT DISTINCT type FROM activities ORDER BY type")
    cat_list = ["All"] + categories["type"].tolist() if not categories.empty else ["All"]
    selected_cat = col_f1.selectbox("Category", cat_list)

    sources = query_df("SELECT DISTINCT source FROM activities ORDER BY source")
    src_list = ["All"] + sources["source"].tolist() if not sources.empty else ["All"]
    selected_src = col_f2.selectbox("Source", src_list)

    search_text = col_f3.text_input("Search title", "")

    # ── Build query ──────────────────────────────────────────────────────────
    conditions = ["timestamp >= ?"]
    params: list = [since]

    if selected_cat != "All":
        conditions.append("type = ?")
        params.append(selected_cat)
    if selected_src != "All":
        conditions.append("source = ?")
        params.append(selected_src)
    if search_text:
        conditions.append("title LIKE ?")
        params.append(f"%{search_text}%")

    where = " AND ".join(conditions)
    count_df = query_df(f"SELECT COUNT(*) as cnt FROM activities WHERE {where}", tuple(params))
    result_count = int(count_df["cnt"].iloc[0]) if not count_df.empty else 0

    st.caption(f"Found {result_count:,} activities")

    activities = query_df(f"""
        SELECT timestamp as Time, type as Category, source as Source, title as Title, content as Details
        FROM activities WHERE {where}
        ORDER BY timestamp DESC LIMIT 200
    """, tuple(params))

    if not activities.empty:
        activities["Time"] = pd.to_datetime(activities["Time"]).dt.strftime("%Y-%m-%d %H:%M:%S")
        st.dataframe(activities, use_container_width=True, hide_index=True, height=600)
    else:
        st.info("No activities match your filters.")


elif page == "🧩 Patterns":
    st.title("🧩 Detected Patterns")

    patterns = query_df("""
        SELECT detected_at as Detected, pattern_type as Type, description as Description,
               frequency as Frequency, confidence as Confidence, status as Status
        FROM patterns ORDER BY detected_at DESC
    """)

    if not patterns.empty:
        patterns["Detected"] = pd.to_datetime(patterns["Detected"]).dt.strftime("%Y-%m-%d %H:%M")
        st.dataframe(patterns, use_container_width=True, hide_index=True)
    else:
        st.info("No patterns detected yet. Run `amar-assist analyze` to detect patterns.")

    st.markdown("---")

    # ── Recommendations ──────────────────────────────────────────────────────
    st.subheader("💡 Recommendations")
    recs = query_df("""
        SELECT created_at as Created, title as Title, description as Description,
               category as Category, confidence as Confidence, estimated_savings as Savings,
               status as Status
        FROM recommendations ORDER BY created_at DESC
    """)

    if not recs.empty:
        recs["Created"] = pd.to_datetime(recs["Created"]).dt.strftime("%Y-%m-%d %H:%M")
        for idx, row in recs.iterrows():
            status_icon = {"accepted": "✅", "dismissed": "❌", "pending": "⏳"}.get(row["Status"], "❓")
            with st.expander(f"{status_icon} {row['Title']} ({row['Category']})"):
                st.write(row["Description"])
                c1, c2, c3 = st.columns(3)
                c1.metric("Confidence", f"{row['Confidence']:.0%}")
                c2.write(f"**Savings:** {row['Savings'] or 'N/A'}")
                c3.write(f"**Status:** {row['Status']}")

                # Interactive approve/dismiss buttons for pending recommendations
                if row["Status"] == "pending":
                    rec_id_result = query_df(
                        "SELECT id FROM recommendations WHERE title = ? AND created_at LIKE ? LIMIT 1",
                        (row["Title"], f"%{row['Created'][:10]}%"),
                    )
                    if not rec_id_result.empty:
                        rec_id = int(rec_id_result["id"].iloc[0])
                        btn_col1, btn_col2, _ = st.columns([1, 1, 4])
                        if btn_col1.button("✅ Accept", key=f"accept_{idx}"):
                            conn = get_connection()
                            if conn:
                                conn.execute(
                                    "UPDATE recommendations SET status = 'accepted' WHERE id = ?",
                                    (rec_id,),
                                )
                                conn.commit()
                                st.rerun()
                        if btn_col2.button("❌ Dismiss", key=f"dismiss_{idx}"):
                            conn = get_connection()
                            if conn:
                                conn.execute(
                                    "UPDATE recommendations SET status = 'dismissed' WHERE id = ?",
                                    (rec_id,),
                                )
                                conn.commit()
                                st.rerun()
    else:
        st.info("No recommendations yet. The assistant needs more data and an LLM connection to generate these.")


elif page == "🤖 Agents":
    st.title("🤖 Agent Executions")

    # ── Recent Executions ────────────────────────────────────────────────────
    st.subheader("Recent Agent Runs")
    execs = query_df("""
        SELECT agent_name as Agent, started_at as Started, completed_at as Completed,
               status as Status, error as Error
        FROM agent_executions ORDER BY started_at DESC LIMIT 20
    """)

    if not execs.empty:
        execs["Started"] = pd.to_datetime(execs["Started"]).dt.strftime("%Y-%m-%d %H:%M")
        execs["Completed"] = pd.to_datetime(execs["Completed"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M")
        for _, row in execs.iterrows():
            status_icon = {"completed": "✅", "running": "⏳", "failed": "❌"}.get(row["Status"], "❓")
            with st.expander(f"{status_icon} {row['Agent']} — {row['Started']}"):
                col1, col2 = st.columns(2)
                col1.write(f"**Status:** {row['Status']}")
                col2.write(f"**Completed:** {row['Completed'] or 'N/A'}")
                if row["Error"]:
                    st.error(f"Error: {row['Error']}")
    else:
        st.info("No agent executions yet. Run `amar-assist agent <name>` to execute an agent.")

    st.markdown("---")

    # ── Available Templates ──────────────────────────────────────────────────
    st.subheader("Available Agent Templates")
    templates_data = [
        {"Name": "pr_description_writer", "Description": "Generates PR descriptions from git diffs", "Trigger": "git_commit"},
        {"Name": "standup_summary", "Description": "Daily standup summaries from activities", "Trigger": "daily_morning"},
        {"Name": "code_review_first_pass", "Description": "Initial code review pass on changes", "Trigger": "git_commit"},
        {"Name": "morning_briefing", "Description": "Morning briefing with priorities", "Trigger": "daily_morning"},
        {"Name": "weekly_report_generator", "Description": "Weekly productivity reports", "Trigger": "weekly_friday"},
        {"Name": "meeting_notes_processor", "Description": "Process and summarize meeting notes", "Trigger": "manual"},
        {"Name": "documentation_updater", "Description": "Find stale docs needing updates", "Trigger": "manual"},
        {"Name": "test_generator", "Description": "Generate test cases for code changes", "Trigger": "file_change"},
    ]
    st.dataframe(pd.DataFrame(templates_data), use_container_width=True, hide_index=True)


elif page == "📝 Reports":
    st.title("📝 Weekly Reports")

    if REPORTS_DIR.exists():
        reports = sorted(REPORTS_DIR.glob("*.md"), reverse=True)
        if reports:
            selected_report = st.selectbox(
                "Select report",
                reports,
                format_func=lambda p: p.stem,
            )
            if selected_report:
                content = selected_report.read_text(encoding="utf-8")
                st.markdown(content)
        else:
            st.info("No reports generated yet. Run `amar-assist analyze` to create one.")
    else:
        st.info("Reports directory not found. Run `amar-assist analyze` first.")


elif page == "🔎 Search":
    st.title("🔎 Semantic Search")
    st.caption("Search your work history using natural language. Requires ChromaDB index.")

    search_query = st.text_input("What are you looking for?", placeholder="e.g. code review last week")

    if search_query:
        try:
            from pathlib import Path as _Path
            vdb_path = _Path(__file__).parent.parent.parent.parent / "data" / "chromadb"
            if vdb_path.exists():
                import chromadb
                client = chromadb.PersistentClient(path=str(vdb_path))
                try:
                    collection = client.get_collection("activities")
                    results = collection.query(query_texts=[search_query], n_results=15)

                    if results and results["documents"] and results["documents"][0]:
                        st.success(f"Found {len(results['documents'][0])} results")
                        for i, (doc, meta, dist) in enumerate(
                            zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
                        ):
                            score = f"{1 - dist:.2f}"
                            with st.expander(f"#{i + 1} [{meta.get('type', '')}] ({meta.get('source', '')}) — Relevance: {score}"):
                                st.write(doc)
                                st.caption(f"Timestamp: {meta.get('timestamp', 'N/A')}")
                    else:
                        st.info("No results found.")
                except Exception:
                    st.warning("No activities indexed yet. Run the assistant to build the index.")
            else:
                st.warning("ChromaDB not initialised. Run `amar-assist start` to begin indexing activities.")
        except ImportError:
            st.error("ChromaDB is not installed. Install with: `uv pip install chromadb`")


elif page == "💬 Chat":
    st.title("💬 Chat with Your Assistant")
    st.caption("Ask questions about your work patterns, productivity, and activities.")

    # Session state for chat history
    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    # Display chat history
    for msg in st.session_state.chat_history:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    # Chat input
    user_input = st.chat_input("Ask about your work...")

    if user_input:
        st.session_state.chat_history.append({"role": "user", "content": user_input})
        with st.chat_message("user"):
            st.write(user_input)

        # Build context from DB
        from datetime import datetime as _dt, timedelta as _td
        _since = (_dt.now() - _td(days=7)).isoformat()
        summary = query_df("""
            SELECT type, COUNT(*) as cnt FROM activities
            WHERE timestamp >= ? GROUP BY type ORDER BY cnt DESC
        """, (_since,))

        recent = query_df("""
            SELECT type, source, title FROM activities
            WHERE timestamp >= ? ORDER BY timestamp DESC LIMIT 10
        """, (_since,))

        context_lines = []
        if not summary.empty:
            context_lines.append("Activity summary (7 days):")
            for _, r in summary.iterrows():
                context_lines.append(f"  {r['type']}: {r['cnt']}")
        if not recent.empty:
            context_lines.append("\nRecent activities:")
            for _, r in recent.iterrows():
                context_lines.append(f"  [{r['type']}] {r['source']}: {r['title'] or ''}")

        context_text = "\n".join(context_lines) if context_lines else "No activity data available."

        system_prompt = (
            "You are Amar's AI Assistant, a personal work assistant. "
            "Answer questions about the user's work patterns and activities. "
            "Be concise and helpful.\n\n"
            f"{context_text}"
        )

        try:
            from openai import OpenAI
            import yaml

            config_path = PROJECT_ROOT / "config" / "settings.yaml"
            if config_path.exists():
                with open(config_path, encoding="utf-8") as f:
                    cfg = yaml.safe_load(f) or {}
                llm_cfg = cfg.get("llm", {}).get("primary", {})
                provider = llm_cfg.get("provider", "ollama")
                model = llm_cfg.get("model", "llama3.1:8b")
                base_url = llm_cfg.get("base_url", "http://localhost:11434")

                if provider == "ollama":
                    api_key = "ollama"
                    if not base_url.endswith("/v1"):
                        base_url = base_url.rstrip("/") + "/v1"
                else:
                    import os
                    api_key = os.environ.get("OPENAI_API_KEY", "")

                client = OpenAI(api_key=api_key, base_url=base_url)
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        *[{"role": m["role"], "content": m["content"]} for m in st.session_state.chat_history[-6:]],
                    ],
                    temperature=0.3,
                    max_tokens=1000,
                )
                reply = response.choices[0].message.content or "No response."
            else:
                reply = "Configuration not found. Please ensure config/settings.yaml exists."
        except Exception as e:
            reply = f"LLM unavailable: {e}. Make sure Ollama is running."

        st.session_state.chat_history.append({"role": "assistant", "content": reply})
        with st.chat_message("assistant"):
            st.write(reply)

    if st.sidebar.button("🗑️ Clear Chat"):
        st.session_state.chat_history = []
        st.rerun()


# ── Footer ───────────────────────────────────────────────────────────────────
st.sidebar.markdown("---")
st.sidebar.caption(f"DB: {DB_PATH.name} ({'exists' if DB_PATH.exists() else 'missing'})")
db_size = DB_PATH.stat().st_size / 1024 if DB_PATH.exists() else 0
st.sidebar.caption(f"Size: {db_size:.0f} KB")

# Auto-refresh via rerun
if auto_refresh:
    import time as _time
    _time.sleep(30)
    st.rerun()
