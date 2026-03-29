"""
NoSQL vs SQL Benchmark Suite
Homepage — overview and navigation guide.
"""

import streamlit as st

st.set_page_config(
    page_title="NoSQL vs SQL Benchmark",
    page_icon="assets/icon.svg" if False else None,
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS — tighten spacing, card styling, metric overrides
# ---------------------------------------------------------------------------

st.markdown(
    """
    <style>
        /* Remove top padding on main block */
        .block-container { padding-top: 2rem; }

        /* Section divider */
        hr { border-color: rgba(255,255,255,0.08); }

        /* Metric delta colour override */
        [data-testid="stMetricDelta"] { font-size: 0.78rem; }

        /* Card container */
        .bench-card {
            background: rgba(28, 30, 46, 0.7);
            border: 1px solid rgba(255,255,255,0.07);
            border-radius: 10px;
            padding: 1.4rem 1.6rem;
            margin-bottom: 1rem;
        }
        .bench-card h4 { margin: 0 0 0.5rem 0; font-size: 1.05rem; color: #93c5fd; }
        .bench-card p  { margin: 0; font-size: 0.88rem; color: #94a3b8; line-height: 1.55; }

        /* Pill badge */
        .badge {
            display: inline-block;
            padding: 0.18rem 0.65rem;
            border-radius: 9999px;
            font-size: 0.75rem;
            font-weight: 600;
            letter-spacing: 0.03em;
            margin-right: 0.4rem;
        }
        .badge-blue  { background: rgba(37,99,235,0.25);  color: #93c5fd; }
        .badge-red   { background: rgba(220,38,38,0.25);  color: #fca5a5; }
        .badge-green { background: rgba(22,163,74,0.25);  color: #86efac; }
        .badge-amber { background: rgba(217,119,6,0.25);  color: #fcd34d; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("NoSQL vs SQL Benchmark Suite")
st.markdown(
    """
    A systematic, in-process performance comparison between a **relational engine** (SQLite)
    and a **document-oriented engine** (custom in-memory store) across a realistic
    e-commerce workload.
    """
)

st.divider()

# ---------------------------------------------------------------------------
# Quick-stats row — populated from last benchmark run if available
# ---------------------------------------------------------------------------

col1, col2, col3, col4 = st.columns(4)

last = st.session_state.get("last_results")

def _get_metric(last, op, engine, field="mean_ms"):
    if last is None:
        return None
    for r in last:
        if r.operation == op and r.engine == engine:
            return getattr(r, field)
    return None


with col1:
    val = _get_metric(last, "point_query", "SQL")
    st.metric(
        label="Point Query — SQL",
        value=f"{val:.3f} ms" if val else "—",
        help="Average latency for a single-row lookup by primary key.",
    )

with col2:
    val = _get_metric(last, "point_query", "NoSQL")
    st.metric(
        label="Point Query — NoSQL",
        value=f"{val:.3f} ms" if val else "—",
        help="Average latency for a single-document lookup by indexed field.",
    )

with col3:
    val = _get_metric(last, "aggregation", "SQL")
    st.metric(
        label="Aggregation — SQL",
        value=f"{val:.3f} ms" if val else "—",
        help="Revenue-by-category GROUP BY across order_items JOIN products.",
    )

with col4:
    val = _get_metric(last, "aggregation", "NoSQL")
    st.metric(
        label="Aggregation — NoSQL",
        value=f"{val:.3f} ms" if val else "—",
        help="Equivalent aggregation pipeline with embedded item unwinding.",
    )

if last is None:
    st.info("Run a benchmark from the **Benchmark Runner** page to populate metrics.")

st.divider()

# ---------------------------------------------------------------------------
# Feature cards
# ---------------------------------------------------------------------------

st.subheader("What this project covers")

c1, c2, c3 = st.columns(3)

with c1:
    st.markdown(
        """
        <div class="bench-card">
        <h4>10 Operations Benchmarked</h4>
        <p>Bulk insert, point queries, range scans, filtered scans,
        category aggregation, JOIN/lookup, single and bulk updates,
        deletes, and substring search — covering the full CRUD spectrum.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c2:
    st.markdown(
        """
        <div class="bench-card">
        <h4>Statistically Rigorous</h4>
        <p>Each operation runs multiple iterations with a warm-up run
        discarded to eliminate cold-start effects. Reports mean, p95,
        standard deviation, min, and max latency.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c3:
    st.markdown(
        """
        <div class="bench-card">
        <h4>In-Process, No I/O Noise</h4>
        <p>Both engines operate entirely in memory. This isolates paradigm
        and algorithmic differences from storage hardware variance,
        network latency, and OS page-cache effects.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

c4, c5, c6 = st.columns(3)

with c4:
    st.markdown(
        """
        <div class="bench-card">
        <h4>Configurable Scale</h4>
        <p>Choose from four dataset presets ranging from 500 to 5 000 users
        and up to 20 000 orders, with a configurable number of iterations
        per operation.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c5:
    st.markdown(
        """
        <div class="bench-card">
        <h4>Rich Visualisations</h4>
        <p>Grouped bar charts, box plots, radar profiles, latency heatmaps,
        and p95 comparisons — all built with Plotly for interactive
        exploration.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

with c6:
    st.markdown(
        """
        <div class="bench-card">
        <h4>Live Query Explorer</h4>
        <p>Write and execute raw SQL against the SQLite engine, or compose
        JSON-based queries against the document store, and view results
        side-by-side with execution times.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Tech stack
# ---------------------------------------------------------------------------

st.subheader("Technology Stack")

st.markdown(
    """
    <span class="badge badge-blue">Python 3.11</span>
    <span class="badge badge-blue">Streamlit 1.32</span>
    <span class="badge badge-blue">SQLite (in-memory)</span>
    <span class="badge badge-red">Custom Document Store</span>
    <span class="badge badge-green">Plotly 5</span>
    <span class="badge badge-green">Pandas 2</span>
    <span class="badge badge-amber">Faker</span>
    <span class="badge badge-amber">NumPy</span>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <br>
    <p style="color:#64748b; font-size:0.82rem;">
    The document store engine is implemented from scratch in pure Python —
    supporting indexed lookups, MongoDB-style query operators, update operators,
    and a multi-stage aggregation pipeline — to ensure a transparent, auditable
    comparison without hidden optimisations introduced by third-party libraries.
    </p>
    """,
    unsafe_allow_html=True,
)

st.divider()

# ---------------------------------------------------------------------------
# Navigation guide
# ---------------------------------------------------------------------------

st.subheader("Getting Started")

nav_col1, nav_col2 = st.columns([1, 1])

with nav_col1:
    st.markdown(
        """
        1. **Benchmark Runner** — Configure dataset scale and iterations, select
           which operations to include, then run the full suite.
        2. **Results Analysis** — Explore all charts and the summary table once
           a benchmark run is complete.
        3. **Query Explorer** — Interactively run SQL and document-store queries
           on a pre-seeded in-memory dataset.
        4. **Methodology** — Read about the experimental design, database
           configuration, limitations, and interpretation guidance.
        """
    )

with nav_col2:
    st.markdown(
        """
        **Recommended workflow for first-time use:**

        - Open **Benchmark Runner** in the sidebar.
        - Select the *S* preset (1 000 users / 500 products / 2 000 orders).
        - Leave iterations at 5 and click **Run Benchmark**.
        - Navigate to **Results Analysis** to review charts.

        The full suite at the *S* preset typically completes in under 30 seconds
        on a modern laptop.
        """
    )
