"""Plotly figures and values for the accessible, selectable Sankey."""

from __future__ import annotations

from collections import defaultdict
from math import cos, pi, sin
from typing import Any

import plotly.graph_objects as go

from .analysis import Forecast, Point
from .backward import Part
from .forward import Forward
from .model import Player, utc

TEAL = "#0c8066"
INDIGO = "#6369bb"
COPPER = "#bf762b"
INK = "#183e35"
PALETTE = [TEAL, "#379b89", "#367e98", INDIGO, "#8981b5", "#799e48", "#c68d49", "#648077"]


def fmt(value: float) -> str:
    return "<0.01" if 0 < value < 0.005 else f"{value:,.2f}"


def flow_data(items: dict[str, float], n: int = 8) -> tuple[list[dict[str, Any]], list[str]]:
    ranked = sorted(((name, v) for name, v in items.items() if v > 0), key=lambda x: -x[1])
    grouped = []
    if len(ranked) > n:
        grouped = [label for label, _ in ranked[n - 1 :]]
        ranked = ranked[: n - 1] + [("Other destinations", sum(items[k] for k in grouped))]
    special = {
        "Unresolved": "#c78b39",
        "Burned": "#cc6353",
        "Unexplored": "#c78b39",
        "Minted": "#517daf",
    }
    return [
        {"label": label, "amount": v, "color": special.get(label, PALETTE[i % len(PALETTE)])}
        for i, (label, v) in enumerate(ranked)
    ], grouped


def categories(f: Forward) -> dict[str, float]:
    items = {p.name: v for p, v in f.held.items() if p != f.seed.root}
    items.update(Burned=f.burned, Unresolved=f.unresolved)
    return items


def part_name(part: Part) -> str:
    if part.kind == "Opponent":
        return part.owner.name
    if part.kind == "Starting":
        return part.owner.name + " · start"
    return part.kind


def breakdown(parts: list[Part]) -> dict[str, float]:
    values: dict[str, float] = defaultdict(float)
    for part in parts:
        values[part_name(part)] += part.amount
    return dict(values)


def base(height: int = 350) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        height=height,
        margin=dict(t=12, b=24, l=5, r=12),
        plot_bgcolor="white",
        paper_bgcolor="white",
        hovermode="x unified",
        font=dict(color="#43615a", size=12, family="Arial, sans-serif"),
        legend=dict(orientation="h", x=0, y=-0.18),
        hoverlabel=dict(bgcolor="white", font_size=13),
    )
    fig.update_yaxes(gridcolor="#e5ebe7", zeroline=False, automargin=True)
    fig.update_xaxes(showgrid=False, zeroline=False, automargin=True)
    return fig


def network(f: Forward) -> tuple[go.Figure, list[Player]]:
    fig = base(400)
    root = f.seed.root
    edges: dict[tuple[Player, Player], float] = defaultdict(float)
    for step in f.steps:
        for m in step.moves:
            if m.sent:
                edges[m.sender, m.recipient] += m.sent
    players = [root] + sorted((p for p in f.held if p != root), key=lambda p: -f.held[p])[:12]
    positions = {root: (0.0, 0.0)}
    for i, p in enumerate(players[1:]):
        angle = (i + 0.5) * 2 * pi / (len(players) - 1)
        positions[p] = (cos(angle), sin(angle))
    maximum = max(edges.values(), default=1)
    for (a, b), value in edges.items():
        if a not in positions or b not in positions:
            continue
        x, y = positions[a]
        u, v = positions[b]
        color = "#69bfa7" if a == root else "#969ad4"
        fig.add_trace(
            go.Scatter(
                x=[x, u],
                y=[y, v],
                mode="lines",
                line=dict(width=1 + 6 * value / maximum, color=color),
                showlegend=False,
                hovertemplate=f"{a.name} → {b.name} · {fmt(value)}<extra></extra>",
            )
        )
        fig.add_annotation(
            x=x + 0.72 * (u - x),
            y=y + 0.72 * (v - y),
            ax=x + 0.55 * (u - x),
            ay=y + 0.55 * (v - y),
            axref="x",
            ayref="y",
            xref="x",
            yref="y",
            text="",
            showarrow=True,
            arrowcolor="#287863" if a == root else INDIGO,
            arrowhead=2,
            arrowwidth=2,
        )
    fig.add_trace(
        go.Scatter(
            x=[positions[p][0] for p in players],
            y=[positions[p][1] for p in players],
            mode="markers+text",
            marker=dict(
                size=[
                    42 if p == root else 22 + 10 * (f.held[p] / f.seed.rating) ** 0.5
                    for p in players
                ],
                color=[INK] + [TEAL] * (len(players) - 1),
                line=dict(width=2, color="white"),
            ),
            customdata=[p.name for p in players],
            text=[
                (p.name if len(p.name) < 15 else p.name[:12] + "…") + "<br>" + fmt(f.held[p])
                for p in players
            ],
            textposition=[
                "bottom center" if positions[p][1] <= 0.01 else "top center" for p in players
            ],
            textfont=dict(size=12, color=INK),
            showlegend=False,
            hovertemplate="%{customdata}<br>%{text}<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[-1.55, 1.55], fixedrange=True)
    fig.update_yaxes(visible=False, range=[-1.4, 1.4], fixedrange=True)
    fig.update_layout(hovermode="closest", clickmode="event+select")
    return fig, players


def timeline(points: list[Point], policy: bool) -> go.Figure:
    fig = base()
    traces = (
        [("pro", "Pro-rata", TEAL), ("fifo", "FIFO", COPPER), ("lifo", "LIFO", INDIGO)]
        if policy
        else [
            ("home", "Originals held", TEAL),
            ("rating", "Rating", INDIGO),
            ("pro", "Never left", COPPER),
        ]
    )
    for key, title, color in traces:
        fig.add_trace(
            go.Scatter(
                x=[p.index for p in points],
                y=[getattr(p, key) for p in points],
                mode="lines+markers" if len(points) <= 80 else "lines",
                marker=dict(size=6),
                line=dict(
                    width=2.5, color=color, dash="dot" if key == "pro" and not policy else "solid"
                ),
                name=title,
                customdata=[utc(p.game.end) if p.game else "Opening" for p in points],
                hovertemplate="%{customdata} · %{y:.2f}<extra>" + title + "</extra>",
            )
        )
    fig.update_xaxes(title="Completed games")
    fig.update_yaxes(title="Points")
    return fig


def fan(fc: Forecast, threshold: float, half: float | None) -> go.Figure:
    fig = base()
    for seq, name, fill in [
        (fc.low, "5th percentile", None),
        (fc.high, "95th percentile", "tonexty"),
        (fc.median, "Median", None),
    ]:
        med = seq is fc.median
        fig.add_trace(
            go.Scatter(
                x=list(range(len(seq))),
                y=seq,
                mode="lines",
                name=name,
                line=dict(color=TEAL if med else "#93c9bd", width=3 if med else 1),
                fill=fill,
                fillcolor="rgba(25,151,118,.16)",
                hovertemplate="%{y:.2f}<extra>" + name + "</extra>",
            )
        )
    fig.add_hline(
        y=threshold,
        line_width=1.5,
        line_color=COPPER,
        line_dash="dash",
        annotation_text="Half of opening",
        annotation_position="top left",
    )
    if half is not None and 0 < half < len(fc.low):
        fig.add_vline(
            x=half,
            line_color=INDIGO,
            line_dash="dot",
            annotation_text="Fitted crossing",
            annotation_position="bottom left",
        )
    fig.update_xaxes(title="Future games")
    fig.update_yaxes(title="Continuously held points")
    return fig
