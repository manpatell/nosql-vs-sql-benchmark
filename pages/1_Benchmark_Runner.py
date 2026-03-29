"""
Benchmark Runner page.

Allows the user to configure the dataset scale, choose which operations to
include, set the iteration count, and execute the full benchmark suite.
Results are stored in st.session_state for retrieval by other pages.
"""

import time
import streamlit as st

from src.benchmarks.runner import (
    BenchmarkRunner,
    SCALE_PRESETS,
    OPERATIONS,
    OPERATION_LABELS,
    OPERATION_CATEGORIES,
)

st.set_page_config(page_title="Benchmark Runner", layout="wide")

st.markdown(
    """
    <style>
        .block-container { padding-top: 2rem; }
        hr { border-color: rgba(255,255,255,0.08); }
        .op-badge {
            display: inline-block;
            padding: 0.15rem 0.55rem;
            border-radius: 6px;
            font-size: 0.72rem;
            font-weight: 600;
            margin-right: 0.3rem;
        }
        .cat-Write      { background: rgba(37,99,235,0.2);  color: #93c5fd; }
        .cat-Read       { background: rgba(22,163,74,0.2);  color: #86efac; }
        .cat-Analytical { background: rgba(217,119,6,0.2);  color: #fcd34d; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Benchmark Runner")
st.markdown(
    "Configure the workload parameters, select operations, and run the benchmark suite "
    "against both the SQLite relational engine and the in-memory document store."
)
st.divider()

# ---------------------------------------------------------------------------
# Configuration panel
# ---------------------------------------------------------------------------

cfg_col, spacer = st.columns([2, 1])

with cfg_col:
    st.subheader("Configuration")

    scale_key = st.selectbox(
        "Dataset Scale",
        options=list(SCALE_PRESETS.keys()),
        index=1,
        help=(
            "Controls the number of users, products, and orders generated. "
            "Larger scales increase benchmark duration but yield more statistically "
            "stable results."
        ),
    )

    iterations = st.slider(
        "Iterations per Operation",
        min_value=3,
        max_value=15,
        value=5,
        step=1,
        help=(
            "Number of timed repetitions per operation. The first run is discarded "
            "as a warm-up. Higher values reduce variance but increase total runtime."
        ),
    )

    seed = st.number_input(
        "Random Seed",
        min_value=1,
        max_value=9999,
        value=42,
        step=1,
        help="Seed for the Faker data generator. Change to produce a different dataset.",
    )

st.divider()
st.subheader("Operation Selection")

# Group operations by category for display.
cats: dict = {}
for op in OPERATIONS:
    cat = OPERATION_CATEGORIES[op]
    cats.setdefault(cat, []).append(op)

selected_ops = []
cat_cols = st.columns(len(cats))

for col, (cat, ops) in zip(cat_cols, cats.items()):
    with col:
        cat_class = f"cat-{cat}"
        st.markdown(
            f'<span class="op-badge {cat_class}">{cat}</span>',
            unsafe_allow_html=True,
        )
        for op in ops:
            checked = st.checkbox(
                OPERATION_LABELS[op],
                value=True,
                key=f"op_{op}",
            )
            if checked:
                selected_ops.append(op)

st.divider()

# ---------------------------------------------------------------------------
# Estimated runtime guidance
# ---------------------------------------------------------------------------

n_ops   = len(selected_ops)
est_sec = n_ops * (iterations + 1) * 0.15  # rough heuristic

scale_cfg = SCALE_PRESETS[scale_key]
info_col1, info_col2, info_col3 = st.columns(3)
info_col1.metric("Selected operations", n_ops)
info_col2.metric("Total timed runs", n_ops * iterations * 2)
info_col3.metric("Estimated duration", f"~{int(est_sec)}s")

st.divider()

# ---------------------------------------------------------------------------
# Run button
# ---------------------------------------------------------------------------

run_btn = st.button(
    "Run Benchmark",
    type="primary",
    disabled=(len(selected_ops) == 0),
    use_container_width=False,
)

if len(selected_ops) == 0:
    st.warning("Select at least one operation to run the benchmark.")

if run_btn and selected_ops:
    progress_bar  = st.progress(0.0, text="Initialising benchmark...")
    status_text   = st.empty()
    results_holder = st.empty()

    runner = BenchmarkRunner(
        scale_key=scale_key,
        iterations=iterations,
        seed=int(seed),
    )

    status_text.caption("Generating synthetic dataset...")
    runner.prepare_dataset()
    d = runner._dataset
    status_text.caption(
        f"Dataset ready — {len(d['users'])} users / "
        f"{len(d['products'])} products / {len(d['orders'])} orders"
    )

    wall_start = time.perf_counter()

    def _progress(pct: float) -> None:
        op_idx = int(pct * len(selected_ops))
        label  = selected_ops[min(op_idx, len(selected_ops) - 1)]
        progress_bar.progress(
            pct,
            text=f"Running: {OPERATION_LABELS.get(label, label)} ({int(pct * 100)}%)",
        )

    results = runner.run(ops=selected_ops, progress_cb=_progress)

    wall_elapsed = time.perf_counter() - wall_start
    progress_bar.progress(1.0, text="Complete.")

    # Persist results to session state.
    st.session_state["last_results"]   = results
    st.session_state["last_scale_key"] = scale_key
    st.session_state["last_iterations"] = iterations

    status_text.success(
        f"Benchmark finished in {wall_elapsed:.1f}s — "
        f"{len(results)} result records stored."
    )

    # ---------------------------------------------------------------------------
    # Inline summary table
    # ---------------------------------------------------------------------------

    st.divider()
    st.subheader("Quick Summary")

    import pandas as pd
    from src.visualization.charts import summary_dataframe

    summary_df = summary_dataframe(results)

    def _highlight_winner(val):
        if val == "SQL":
            return "color: #93c5fd; font-weight: 600"
        elif val == "NoSQL":
            return "color: #fca5a5; font-weight: 600"
        return ""

    styled = (
        summary_df.style
        .applymap(_highlight_winner, subset=["Faster Engine"])
        .format({
            "SQL mean (ms)":     "{:.3f}",
            "SQL p95 (ms)":      "{:.3f}",
            "NoSQL mean (ms)":   "{:.3f}",
            "NoSQL p95 (ms)":    "{:.3f}",
            "Ratio (NoSQL/SQL)": "{:.2f}",
        })
        .set_properties(**{"font-size": "0.82rem"})
    )
    st.dataframe(styled, use_container_width=True, hide_index=True)

    sql_wins   = (summary_df["Faster Engine"] == "SQL").sum()
    nosql_wins = (summary_df["Faster Engine"] == "NoSQL").sum()

    w1, w2, w3 = st.columns(3)
    w1.metric("SQL faster in",   f"{sql_wins} ops")
    w2.metric("NoSQL faster in", f"{nosql_wins} ops")
    w3.metric(
        "Overall winner",
        "SQL" if sql_wins > nosql_wins else "NoSQL" if nosql_wins > sql_wins else "Tie",
    )

    st.info("Navigate to **Results Analysis** in the sidebar for detailed charts.")

elif "last_results" in st.session_state:
    st.info(
        f"A previous benchmark result is available "
        f"(scale: {st.session_state.get('last_scale_key', 'unknown')}, "
        f"{st.session_state.get('last_iterations', '?')} iterations). "
        "Navigate to **Results Analysis** to review it, or run a new benchmark above."
    )
