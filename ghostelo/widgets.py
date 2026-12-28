"""Visual components for the Streamlit workspace."""

from __future__ import annotations

from html import escape
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from . import charts
from .evidence import movement, ratings
from .forward import Forward, Step
from .model import utc
from .service import Report

HERE = Path(__file__).parent
flow_component = st.components.v2.component(
    "ghostelo.flow",
    html='<div class="frame"></div>',
    css=".frame{font-family:Arial,sans-serif;font-variant-numeric:tabular-nums;width:100%}g:focus{outline:2px solid #188770}",
    js=(HERE / "flow.js").read_text(encoding="utf-8"),
)

LOGO = """<div class="brand"><svg viewBox="0 0 44 44" width="42" height="42" aria-hidden="true">
<rect width="44" height="44" rx="13" fill="#113e34"/>
<path fill="#bcf2cf" d="M10 34V19a12 12 0 0 1 24 0v15l-6-4-6 4-6-4z"/>
<path d="M18 16v4m8-4v4" stroke="#113e34" stroke-width="3.5" stroke-linecap="round"/>
</svg><div>Ghost<span>ELO</span></div></div>"""


def title(text: str, detail: str = "") -> None:
    st.html(f'<div class="hd">{escape(text)}</div><div class="hint">{escape(detail)}</div>')


def note(text: str) -> None:
    st.html(f'<div class="note">{escape(text)}</div>')


def header(r: Report) -> None:
    f = r.forward
    p = f.seed.root
    home = f.held[p]
    away = sum(v for person, v in f.held.items() if person != p)
    count = sum(p in s.game.players for s in f.steps)
    start = utc(f.seed.after[0])[:10]
    end = utc(f.reached[0] if f.stopped else f.until)[:10]
    st.html(f"""<div class="hero"><div>
    <div class="tiny">{escape(r.cfg.mode)} &nbsp; / &nbsp; {r.cfg.pool} &nbsp; / &nbsp; {count:,} games</div>
    <div class="name">{escape(p.name)}’s point trail</div>
    <div class="sub">{start} &nbsp;→&nbsp; {end} UTC &nbsp; · &nbsp; Opening {f.seed.rating:,} {"(assumed)" if f.seed.assumed else "(recorded)"} &nbsp; · &nbsp; Ending {f.ratings[p]:,}</div></div>
    <span class="badge"><b></b> {"Partial timeline" if f.stopped else "Ledger balanced"}</span></div>""")
    tiles = [
        ("Still with you", home, f"{100 * home / f.seed.rating:.2f}% of opening"),
        ("Other holders", away, f"{len(f.held) - 1:,} tracked players"),
        ("Burned", f.burned, "Excess losses"),
        ("Unresolved", f.unresolved, f"Cutoff ε = {r.cfg.epsilon:g}"),
    ]
    html = ""
    for i, (label, amount, desc) in enumerate(tiles):
        motif = (
            '<svg viewBox="0 0 100 60" preserveAspectRatio="none">'
            + "".join(
                f'<path d="M 0 {80 + z} Q 60 {z - 15},100 {z + 5}" stroke="#abfad0" stroke-width="1.4" fill="none"/>'
                for z in range(0, 60, 7)
            )
            + "</svg>"
            if i == 0
            else ""
        )
        html += f'<div class="tile {"main" if i == 0 else ""}"><div class="k">{label}</div><div class="v">{charts.fmt(amount)}</div><div class="d">{desc}</div>{motif}</div>'
    st.html('<div class="tiles">' + html + "</div>")
    if f.stopped:
        st.warning(
            f"Forward trace paused. Last committed state · {f.as_of}. {f.stopped}. Later holdings are unknown."
        )
    if f.gaps:
        st.warning(
            "Lost coverage for one or more holders. Their last balances moved to unresolved."
        )
    if r.notes:
        with st.expander(f"{len(r.notes)} data flags · review before interpreting"):
            for line in r.notes:
                st.text(line)


def table(rows: list[dict[str, Any]], key: str, export: bool = False) -> None:
    if not rows:
        st.caption("No matching games in the traced interval.")
        return
    df = pd.DataFrame(rows)
    cfg: dict[str, Any] = {
        col: st.column_config.LinkColumn(col, display_text="Open ↗", width="small")
        for col in ["Game", "Prior game"]
    }
    cfg.update(
        {
            col: st.column_config.NumberColumn(col, format="%.5f")
            for col in ["Sent", "Burned", "Unresolved", "Home", "Points", "Held", "Away"]
        }
    )
    for name in ("Game", "Prior game"):
        if name in df and df[name].isna().all():
            df = df.drop(columns=[name])
    st.dataframe(
        df, hide_index=True, width="stretch", column_config=cfg, height=min(372, len(df) * 35 + 40)
    )
    if export:
        st.download_button(
            "Export these rows",
            df.to_csv(index=False).encode("utf-8"),
            file_name="ghostelo-" + key + ".csv",
            mime="text/csv",
            key="download-" + key,
            icon=":material/download:",
        )


def drill(steps: list[Step], key: str, export: bool = False) -> None:
    st.caption(
        f"{len(steps):,} {'game' if len(steps) == 1 else 'games'} · Newest first. A dash means that side’s prior was unknown or unnecessary."
    )
    ordered = list(reversed(steps))
    table([movement(s) for s in ordered], key, export)
    if steps:
        with st.expander("Verify ratings, PGN tags and prior games"):
            table(ratings(ordered), key + "-proof", True)


def ribbons(items: dict[str, float], key: str, source: str, heading: str) -> tuple[str, list[str]]:
    rows, others = charts.flow_data(items)
    options = ["All"] + [k for k in sorted(items, key=lambda k: -items[k]) if items[k] > 0]
    if others:
        options.append("Other destinations")
    state_key = "focus-" + key
    if st.session_state.get(state_key) not in options:
        st.session_state[state_key] = "All"
    if rows:
        result = flow_component(
            key=key,
            data={
                "rows": rows,
                "title": source,
                "heading": heading,
                "selected": st.session_state[state_key],
            },
            on_picked_change=lambda: None,
        )
        if result.picked in options:
            st.session_state[state_key] = result.picked
        st.caption("Select a ribbon or row to inspect the games below. Width represents points.")
    else:
        note("No points in this group at the selected cutoff.")
    choice = st.selectbox("Inspect games for", options, key=state_key)
    return choice, others


def holder_steps(f: Forward, choice: str, others: list[str]) -> list[Step]:
    if choice == "All":
        return f.steps
    if choice == "Burned":
        return [s for s in f.steps if any(m.burned for m in s.moves)]
    if choice == "Unresolved":
        return [s for s in f.steps if any(m.unresolved for m in s.moves)]
    if choice == "Other destinations":
        matches = {s.game.url for name in others for s in holder_steps(f, name, [])}
        return [s for s in f.steps if s.game.url in matches]
    return [s for s in f.steps if any(p.name == choice for p in s.game.players)]


def plot(fig: Any, key: str, select: bool = False) -> list[dict[str, Any]]:
    event: Any = st.plotly_chart(
        fig,
        width="stretch",
        key=key,
        theme=None,
        config={"displayModeBar": False, "scrollZoom": False},
        on_select="rerun" if select else "ignore",
        selection_mode="points",
    )
    return event.selection.points if select else []
