"""
Plotly chart builders for the benchmark dashboard.

All functions accept a list of OperationResult objects and return
plotly.graph_objects.Figure instances. Colour palette is manually
specified to keep the dark theme consistent.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

from src.benchmarks.runner import OperationResult, OPERATION_LABELS, OPERATION_CATEGORIES

# ---------------------------------------------------------------------------
# Palette
# ---------------------------------------------------------------------------

SQL_COLOR   = "#2563EB"   # blue-600
NOSQL_COLOR = "#DC2626"   # red-600
GRID_COLOR  = "rgba(255,255,255,0.08)"
PAPER_BG    = "rgba(0,0,0,0)"
PLOT_BG     = "rgba(28,30,46,0.60)"
FONT_COLOR  = "#E2E8F0"
FONT_FAMILY = "Inter, system-ui, sans-serif"

_BASE_LAYOUT = dict(
    paper_bgcolor=PAPER_BG,
    plot_bgcolor=PLOT_BG,
    font=dict(family=FONT_FAMILY, color=FONT_COLOR, size=13),
    margin=dict(l=60, r=30, t=50, b=60),
    legend=dict(
        bgcolor="rgba(0,0,0,0.3)",
        bordercolor="rgba(255,255,255,0.1)",
        borderwidth=1,
    ),
    xaxis=dict(gridcolor=GRID_COLOR, linecolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
    yaxis=dict(gridcolor=GRID_COLOR, linecolor=GRID_COLOR, zerolinecolor=GRID_COLOR),
)


def _to_df(results: List[OperationResult]) -> pd.DataFrame:
    return pd.DataFrame([r.to_dict() for r in results])


def _label(op: str) -> str:
    return OPERATION_LABELS.get(op, op)


# ---------------------------------------------------------------------------
# Chart 1: Grouped bar — mean latency per operation
# ---------------------------------------------------------------------------

def latency_bar_chart(results: List[OperationResult]) -> go.Figure:
    df = _to_df(results)
    df["label"] = df["operation"].map(_label)

    ops_ordered = df[df["engine"] == "SQL"].sort_values("mean_ms")["label"].tolist()

    sql   = df[df["engine"] == "SQL"].set_index("label")
    nosql = df[df["engine"] == "NoSQL"].set_index("label")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        name="SQLite (Relational)",
        x=[ops_ordered],
        y=sql.loc[ops_ordered, "mean_ms"].values,
        error_y=dict(type="data", array=sql.loc[ops_ordered, "std_ms"].values, visible=True),
        marker_color=SQL_COLOR,
        marker_line_width=0,
    ))
    fig.add_trace(go.Bar(
        name="Document Store (NoSQL)",
        x=[ops_ordered],
        y=nosql.loc[ops_ordered, "mean_ms"].values,
        error_y=dict(type="data", array=nosql.loc[ops_ordered, "std_ms"].values, visible=True),
        marker_color=NOSQL_COLOR,
        marker_line_width=0,
    ))

    fig.update_layout(
        **_BASE_LAYOUT,
        title="Mean Latency by Operation (ms, lower is better)",
        barmode="group",
        yaxis_title="Latency (ms)",
        xaxis_title="",
        bargap=0.20,
        bargroupgap=0.05,
    )
    return fig


# ---------------------------------------------------------------------------
# Chart 2: Speedup ratio bar
# ---------------------------------------------------------------------------

def speedup_chart(results: List[OperationResult]) -> go.Figure:
    df = _to_df(results)
    sql   = df[df["engine"] == "SQL"].set_index("operation")["mean_ms"]
    nosql = df[df["engine"] == "NoSQL"].set_index("operation")["mean_ms"]

    ops = sql.index.intersection(nosql.index)
    ratio = (nosql[ops] / sql[ops]).reset_index()
    ratio.columns = ["operation", "ratio"]
    ratio["label"] = ratio["operation"].map(_label)
    ratio = ratio.sort_values("ratio")

    colors = [SQL_COLOR if r < 1 else NOSQL_COLOR for r in ratio["ratio"]]

    fig = go.Figure(go.Bar(
        x=ratio["label"],
        y=ratio["ratio"],
        marker_color=colors,
        marker_line_width=0,
        text=[f"{r:.2f}x" for r in ratio["ratio"]],
        textposition="outside",
        textfont=dict(size=11),
    ))
    fig.add_hline(y=1.0, line_dash="dash", line_color="rgba(255,255,255,0.4)")

    fig.update_layout(
        **_BASE_LAYOUT,
        title="NoSQL / SQL Latency Ratio (< 1 means NoSQL is faster)",
        yaxis_title="Ratio",
        xaxis_title="",
        showlegend=False,
    )
    return fig


# ---------------------------------------------------------------------------
# Chart 3: Box plot — latency distribution
# ---------------------------------------------------------------------------

def distribution_chart(results: List[OperationResult]) -> go.Figure:
    rows = []
    for r in results:
        for t in r.timings_ms:
            rows.append({
                "engine":    r.engine,
                "operation": _label(r.operation),
                "latency_ms": t,
            })
    df = pd.DataFrame(rows)

    fig = go.Figure()
    for engine, color in [("SQL", SQL_COLOR), ("NoSQL", NOSQL_COLOR)]:
        sub = df[df["engine"] == engine]
        fig.add_trace(go.Box(
            x=sub["operation"],
            y=sub["latency_ms"],
            name=f"{engine}",
            marker_color=color,
            line_color=color,
            fillcolor=color.replace(")", ",0.25)").replace("rgb", "rgba")
                if color.startswith("rgb") else color + "40",
            boxpoints="all",
            jitter=0.3,
            pointpos=-1.5,
            marker_size=4,
        ))

    fig.update_layout(
        **_BASE_LAYOUT,
        title="Latency Distribution per Operation",
        yaxis_title="Latency (ms)",
        xaxis_title="",
        boxmode="group",
    )
    return fig


# ---------------------------------------------------------------------------
# Chart 4: Radar / spider — normalised score per category
# ---------------------------------------------------------------------------

def radar_chart(results: List[OperationResult]) -> go.Figure:
    df = _to_df(results)
    df["category"] = df["operation"].map(OPERATION_CATEGORIES)
    df["label"]    = df["operation"].map(_label)

    # Average mean_ms per engine per category.
    cat_df = df.groupby(["engine", "category"])["mean_ms"].mean().reset_index()

    # Normalise so that max across both engines = 1, then invert (higher = better).
    categories = cat_df["category"].unique().tolist()

    def _scores(engine: str) -> List[float]:
        sub = cat_df[cat_df["engine"] == engine].set_index("category")
        scores = []
        for cat in categories:
            val = sub.loc[cat, "mean_ms"] if cat in sub.index else 0
            scores.append(val)
        max_val = max(scores) if scores else 1
        return [1 - s / max_val for s in scores]

    sql_scores   = _scores("SQL")
    nosql_scores = _scores("NoSQL")

    fig = go.Figure()
    for name, scores, color in [
        ("SQLite (Relational)",    sql_scores,   SQL_COLOR),
        ("Document Store (NoSQL)", nosql_scores, NOSQL_COLOR),
    ]:
        fig.add_trace(go.Scatterpolar(
            r=scores + [scores[0]],
            theta=categories + [categories[0]],
            fill="toself",
            fillcolor=color + "33",
            line_color=color,
            name=name,
        ))

    fig.update_layout(
        **_BASE_LAYOUT,
        title="Performance Profile by Category (higher = better)",
        polar=dict(
            bgcolor=PLOT_BG,
            radialaxis=dict(
                visible=True, range=[0, 1],
                gridcolor=GRID_COLOR, linecolor=GRID_COLOR,
                tickfont=dict(color=FONT_COLOR, size=10),
            ),
            angularaxis=dict(
                gridcolor=GRID_COLOR,
                linecolor=GRID_COLOR,
                tickfont=dict(color=FONT_COLOR, size=12),
            ),
        ),
    )
    return fig


# ---------------------------------------------------------------------------
# Chart 5: Heatmap — latency matrix
# ---------------------------------------------------------------------------

def heatmap_chart(results: List[OperationResult]) -> go.Figure:
    df = _to_df(results)
    df["label"] = df["operation"].map(_label)

    pivot = df.pivot(index="engine", columns="label", values="mean_ms")

    fig = go.Figure(go.Heatmap(
        z=pivot.values,
        x=pivot.columns.tolist(),
        y=pivot.index.tolist(),
        colorscale=[
            [0.0,  "#1e3a5f"],
            [0.33, "#2563EB"],
            [0.66, "#f59e0b"],
            [1.0,  "#DC2626"],
        ],
        text=[[f"{v:.2f}" for v in row] for row in pivot.values],
        texttemplate="%{text} ms",
        textfont=dict(size=11),
        showscale=True,
    ))

    fig.update_layout(
        **_BASE_LAYOUT,
        title="Latency Heatmap (ms)",
        xaxis_title="",
        yaxis_title="",
    )
    return fig


# ---------------------------------------------------------------------------
# Chart 6: p95 comparison
# ---------------------------------------------------------------------------

def p95_chart(results: List[OperationResult]) -> go.Figure:
    df = _to_df(results)
    df["label"] = df["operation"].map(_label)

    fig = go.Figure()
    for engine, color in [("SQL", SQL_COLOR), ("NoSQL", NOSQL_COLOR)]:
        sub = df[df["engine"] == engine].sort_values("p95_ms")
        fig.add_trace(go.Bar(
            name=engine,
            x=sub["label"],
            y=sub["p95_ms"],
            marker_color=color,
            marker_line_width=0,
        ))

    fig.update_layout(
        **_BASE_LAYOUT,
        title="P95 Tail Latency by Operation (ms)",
        yaxis_title="P95 Latency (ms)",
        xaxis_title="",
        barmode="group",
        bargap=0.20,
        bargroupgap=0.05,
    )
    return fig


# ---------------------------------------------------------------------------
# Summary table
# ---------------------------------------------------------------------------

def summary_dataframe(results: List[OperationResult]) -> pd.DataFrame:
    rows = []
    df = _to_df(results)
    sql_df   = df[df["engine"] == "SQL"].set_index("operation")
    nosql_df = df[df["engine"] == "NoSQL"].set_index("operation")

    for op in sql_df.index:
        if op not in nosql_df.index:
            continue
        s = sql_df.loc[op]
        n = nosql_df.loc[op]
        ratio = n["mean_ms"] / s["mean_ms"] if s["mean_ms"] > 0 else float("inf")
        winner = "SQL" if ratio > 1 else "NoSQL"
        rows.append({
            "Operation":          OPERATION_LABELS.get(op, op),
            "Category":           OPERATION_CATEGORIES.get(op, ""),
            "SQL mean (ms)":      round(s["mean_ms"], 3),
            "SQL p95 (ms)":       round(s["p95_ms"],  3),
            "NoSQL mean (ms)":    round(n["mean_ms"], 3),
            "NoSQL p95 (ms)":     round(n["p95_ms"],  3),
            "Ratio (NoSQL/SQL)":  round(ratio, 2),
            "Faster Engine":      winner,
        })

    return pd.DataFrame(rows)
