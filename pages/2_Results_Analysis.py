"""
Results Analysis page.

Renders all benchmark charts and the full statistical summary table.
Requires a completed benchmark run stored in st.session_state["last_results"].
"""

import streamlit as st
import pandas as pd

st.set_page_config(page_title="Results Analysis", layout="wide")

st.markdown(
    """
    <style>
        .block-container { padding-top: 2rem; }
        hr { border-color: rgba(255,255,255,0.08); }
        .insight-box {
            background: rgba(37,99,235,0.1);
            border-left: 3px solid #2563EB;
            border-radius: 0 8px 8px 0;
            padding: 0.8rem 1.1rem;
            margin-bottom: 1rem;
            font-size: 0.88rem;
            color: #cbd5e1;
            line-height: 1.55;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Results Analysis")

results = st.session_state.get("last_results")

if not results:
    st.warning(
        "No benchmark results found. Run the benchmark on the **Benchmark Runner** page first."
    )
    st.stop()

from src.visualization.charts import (
    latency_bar_chart,
    speedup_chart,
    distribution_chart,
    radar_chart,
    heatmap_chart,
    p95_chart,
    summary_dataframe,
)
from src.benchmarks.runner import OPERATION_LABELS, OPERATION_CATEGORIES

scale_key  = st.session_state.get("last_scale_key", "unknown")
iterations = st.session_state.get("last_iterations", "?")

st.caption(f"Scale: **{scale_key}** | Iterations per operation: **{iterations}** (warm-up excluded)")
st.divider()

# ---------------------------------------------------------------------------
# Summary statistics table
# ---------------------------------------------------------------------------

st.subheader("Statistical Summary")

summary_df = summary_dataframe(results)

def _highlight_winner(val):
    if val == "SQL":
        return "background-color: rgba(37,99,235,0.15); color: #93c5fd; font-weight:600"
    elif val == "NoSQL":
        return "background-color: rgba(220,38,38,0.15); color: #fca5a5; font-weight:600"
    return ""

def _highlight_ratio(val):
    if isinstance(val, float):
        if val < 0.8:
            return "color: #fca5a5"
        elif val > 1.2:
            return "color: #86efac"
    return ""

styled = (
    summary_df.style
    .applymap(_highlight_winner, subset=["Faster Engine"])
    .applymap(_highlight_ratio,  subset=["Ratio (NoSQL/SQL)"])
    .format({
        "SQL mean (ms)":     "{:.3f}",
        "SQL p95 (ms)":      "{:.3f}",
        "NoSQL mean (ms)":   "{:.3f}",
        "NoSQL p95 (ms)":    "{:.3f}",
        "Ratio (NoSQL/SQL)": "{:.2f}",
    })
    .set_properties(**{"font-size": "0.83rem"})
)

st.dataframe(styled, use_container_width=True, hide_index=True)

# High-level tallies
sql_wins   = (summary_df["Faster Engine"] == "SQL").sum()
nosql_wins = (summary_df["Faster Engine"] == "NoSQL").sum()
ties       = len(summary_df) - sql_wins - nosql_wins

m1, m2, m3, m4 = st.columns(4)
m1.metric("Operations benchmarked", len(summary_df))
m2.metric("SQL wins",    sql_wins)
m3.metric("NoSQL wins",  nosql_wins)
m4.metric("Ties",        ties)

st.divider()

# ---------------------------------------------------------------------------
# Chart tabs
# ---------------------------------------------------------------------------

st.subheader("Visualisations")

tab_bar, tab_speedup, tab_dist, tab_radar, tab_heat, tab_p95 = st.tabs([
    "Mean Latency",
    "Speedup Ratio",
    "Distribution",
    "Performance Radar",
    "Heatmap",
    "P95 Tail Latency",
])

with tab_bar:
    st.plotly_chart(latency_bar_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> Each pair of bars represents one operation.
        Error bars show one standard deviation across iterations.
        A shorter bar indicates lower (better) average latency.
        Operations are sorted by SQL latency in ascending order.
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_speedup:
    st.plotly_chart(speedup_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> The ratio is computed as
        <em>NoSQL mean / SQL mean</em>. A value below 1 means NoSQL is faster;
        above 1 means SQL is faster. The dashed line at 1.0 marks equal performance.
        Blue bars favour SQL; red bars favour NoSQL.
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_dist:
    st.plotly_chart(distribution_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> Box plots show the interquartile range
        (25th–75th percentile) with whiskers extending to 1.5 IQR. Individual
        timing points are overlaid as dots. Wider boxes or longer whiskers indicate
        higher run-to-run variance, which may point to GC pauses or branch
        misprediction effects in the Python interpreter.
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_radar:
    st.plotly_chart(radar_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> Operations are grouped into three
        categories — Read, Write, and Analytical. The score is normalised so that
        a radius of 1.0 represents the best (lowest latency) engine for that category.
        A larger filled area indicates better overall performance in that category.
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_heat:
    st.plotly_chart(heatmap_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> Darker (blue) cells represent lower latency;
        brighter (red) cells represent higher latency. This view makes cross-engine
        hotspots immediately visible — look for cells in one row that are significantly
        warmer than the corresponding cell in the other row.
        </div>
        """,
        unsafe_allow_html=True,
    )

with tab_p95:
    st.plotly_chart(p95_chart(results), use_container_width=True)
    st.markdown(
        """
        <div class="insight-box">
        <strong>Reading this chart:</strong> The 95th-percentile latency is often more
        relevant than the mean in production systems, where 5 % of requests experiencing
        high tail latency can degrade user-facing SLOs. Operations with large gaps between
        mean (previous tab) and p95 deserve closer scrutiny.
        </div>
        """,
        unsafe_allow_html=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Per-category analysis
# ---------------------------------------------------------------------------

st.subheader("Category Breakdown")

df = summary_df.copy()
cat_summary = (
    df.groupby("Category")
    .agg(
        sql_mean_avg=("SQL mean (ms)", "mean"),
        nosql_mean_avg=("NoSQL mean (ms)", "mean"),
        sql_wins=("Faster Engine", lambda x: (x == "SQL").sum()),
        nosql_wins=("Faster Engine", lambda x: (x == "NoSQL").sum()),
    )
    .reset_index()
)

for _, row in cat_summary.iterrows():
    with st.expander(f"{row['Category']} — avg SQL {row['sql_mean_avg']:.3f} ms vs NoSQL {row['nosql_mean_avg']:.3f} ms"):
        c1, c2, c3 = st.columns(3)
        c1.metric("Avg SQL latency",   f"{row['sql_mean_avg']:.3f} ms")
        c2.metric("Avg NoSQL latency", f"{row['nosql_mean_avg']:.3f} ms")
        c3.metric(
            "Category winner",
            "SQL" if row["sql_mean_avg"] < row["nosql_mean_avg"] else "NoSQL",
        )

        ops_in_cat = df[df["Category"] == row["Category"]]
        st.dataframe(
            ops_in_cat[["Operation", "SQL mean (ms)", "NoSQL mean (ms)", "Ratio (NoSQL/SQL)", "Faster Engine"]],
            use_container_width=True,
            hide_index=True,
        )

st.divider()

# ---------------------------------------------------------------------------
# Raw data export
# ---------------------------------------------------------------------------

st.subheader("Raw Results")

raw_rows = [r.to_dict() for r in results]
raw_df   = pd.DataFrame(raw_rows)

with st.expander("Show raw timing data"):
    st.dataframe(raw_df, use_container_width=True, hide_index=True)

csv = raw_df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="Download results as CSV",
    data=csv,
    file_name="benchmark_results.csv",
    mime="text/csv",
)
