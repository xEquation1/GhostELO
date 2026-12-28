"""GhostELO local Streamlit application. Launch with streamlit run app.py."""

from __future__ import annotations

import os
import time
from collections import Counter
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import streamlit as st

from ghostelo import charts
from ghostelo.analysis import forecast, half_life, retention
from ghostelo.api import Exhausted, Gap
from ghostelo.evidence import evidence, link, ratings
from ghostelo.model import CLASSES, utc
from ghostelo.service import Config, Report, launch, sensitivity
from ghostelo.widgets import (
    HERE,
    LOGO,
    drill,
    header,
    holder_steps,
    note,
    plot,
    ribbons,
    table,
    title,
)

DB = Path(os.environ.get("GHOSTELO_DB", "ghostelo.sqlite"))
st.set_page_config(page_title="GhostELO · Point trail", page_icon="♟️", layout="wide")
st.html("<style>" + (HERE / "looks.css").read_text(encoding="utf-8") + "</style>")


def sidebar() -> None:
    st.html(LOGO)
    st.html('<div class="tiny">Trace settings</div>')
    mode = st.selectbox("Data source", ["Saved replay", "Chess.com", "Synthetic"])
    saved = mode == "Saved replay"
    live = mode == "Chess.com"
    cfg = Config.demo() if mode == "Synthetic" else Config()
    contact = ""
    refresh = False
    assumptions = {}
    if saved:
        st.caption(
            "Offline · xEquation’s last 10 rapid games through 27 Dec 2026, plus subsequent games of traced holders through that cutoff."
        )
    if mode == "Synthetic":
        st.caption(
            "Four fictional players. All four start at 100. Includes a burn, new points and a return transfer."
        )
    if live:
        user = st.text_input("Chess.com username", "xEquation").strip()
        contact = st.text_input(
            "Contact email or HTTPS page",
            value=os.environ.get("GHOSTELO_CONTACT", ""),
            help="Included in the public API User-Agent. Use your own contact. No account password.",
        )
        pool = st.selectbox("Time class", list(CLASSES))
        window = st.selectbox("Starting point", ["Recent games", "First recorded game"])
        recent = (
            st.number_input("Number of games", 1, 50000, 10) if window == "Recent games" else None
        )
        if recent is None:
            assume = st.number_input(
                "Assumed first rating",
                min_value=1,
                max_value=10000,
                value=None,
                placeholder="Unknown",
                help="Leave blank to begin after the first game.",
            )
            if assume is not None:
                assumptions[user] = int(assume)
        else:
            st.caption(
                "Starts after the preceding game. Shorter archives start after the first known post."
            )
        now = int(time.time())
        day = st.date_input(
            "Through date · UTC", value=datetime.now(UTC).date(), max_value=datetime.now(UTC).date()
        )
        until = min(int(datetime.combine(day, datetime.max.time(), tzinfo=UTC).timestamp()), now)
        cfg = Config(mode, user, pool, until, recent, assumptions, 1, 40, 20, 5)
        refresh = st.checkbox("Revalidate fresh cache entries")
    eps = st.number_input(
        "Transfer cutoff ε",
        0.0,
        10000.0,
        float(cfg.epsilon),
        0.25,
        format="%.4f",
        key="ep" + mode,
        help="Only new holders must clear this many tagged points. Lower cutoffs need more archive requests.",
    )
    with st.expander("Request limits", expanded=not live):
        n = st.number_input("Forward requests", 1, 10000, cfg.forward_limit, key="f" + mode)
        m = st.number_input("Extra ancestry requests", 0, 10000, cfg.backward_limit, key="b" + mode)
        k = st.number_input("Donor branches", 0, 5000, cfg.branches, key="k" + mode, disabled=saved)
        st.caption(
            "Each uncached attempt counts, including retries."
            if live
            else "Offline limits count distinct pages. The saved replay covers direct donors."
            if saved
            else "Offline limits count distinct pages."
        )
    if live:
        with st.expander("Other opening assumptions"):
            overrides = st.text_area("One player per line", placeholder="username=rating")
    if st.button("Trace points", type="primary", width="stretch", icon=":material/route:"):
        try:
            if live:
                for line in overrides.splitlines():
                    if not line.strip():
                        continue
                    name, value = line.split("=")
                    if name.strip().lower() == user.lower() or not name.strip():
                        raise ValueError("Set your own first rating under First recorded game.")
                    assumptions[name.strip()] = int(value.strip())
            cfg = replace(cfg, epsilon=eps, forward_limit=n, backward_limit=m, branches=k)
            with st.spinner("Reading archives in order…" if live else "Replaying…"):
                report = launch(cfg, DB, contact, refresh)
            st.session_state.run = report
            for key in list(st.session_state):
                if str(key).startswith("focus-") or key in (
                    "trials",
                    "net-choice",
                    "last-node",
                    "nav",
                ):
                    del st.session_state[key]
        except (ValueError, Gap, Exhausted, OSError) as err:
            st.error(f"No new start could be verified. {err}. The previous report remains visible.")
    st.divider()
    st.caption(
        "GhostELO is an accounting model. Chess.com does not track the origin or ownership of rating points."
    )
    st.link_button(
        "Published-Data API ↗",
        "https://www.chess.com/news/view/published-data-api",
        width="stretch",
    )


def flow(r: Report) -> None:
    f = r.forward
    with st.container(key="panel-flow"):
        whole = st.toggle("Include your own balance", key="own")
        title(
            "Where your points are" if whole else "Points outside your wallet",
            "The Sankey shows the distribution at the trace cutoff. Other holders are ranked by their tracked balances.",
        )
        items = charts.categories(f)
        if whole:
            items[f.seed.root.name] = f.held[f.seed.root]
        choice, others = ribbons(
            items, "outside" + str(whole), "Opening" if whole else "Outside", "DESTINATION"
        )
        st.html(
            f'<div class="ledger"><strong>{f.seed.rating:,} opening</strong> = {sum(f.held.values()):,.4f} held + {f.burned:,.4f} burned + {f.unresolved:,.4f} unresolved</div>'
        )
        if f.gaps:
            table(
                [
                    {"UTC": utc(t), "Holder": p.name, "Unresolved": v, "Reason": why}
                    for t, p, v, why in f.gaps
                ],
                "gaps",
            )
        drill(holder_steps(f, choice, others), "flow", True)


def network(r: Report) -> None:
    f = r.forward
    with st.container(key="panel-net"):
        title(
            "Holder network",
            "Arrows aggregate actual tagged credits. Labels show balances at the cutoff. Select a node to see its games.",
        )
        fig, people = charts.network(f)
        chosen = plot(fig, "network", True)
        options = ["All"] + [p.name for p in sorted(f.held, key=lambda p: -f.held[p])]
        if chosen:
            selected = chosen[-1].get("customdata")
            if selected in options and selected != st.session_state.get("last-node"):
                st.session_state["net-choice"] = selected
                st.session_state["last-node"] = selected
        if len(people) < len(f.held):
            st.caption(
                "Diagram limited to the root and 12 largest other holders. The table includes everyone."
            )
        choice = st.selectbox("Inspect holder", options, key="net-choice")
        table(
            [
                {
                    "Holder": p.name,
                    "Points": v,
                    "Opening share": f"{v / f.seed.rating:.3%}",
                    "Rating": f.ratings[p],
                    "Tagged share of wallet": f"{v / f.ratings[p]:.3%}",
                }
                for p, v in sorted(f.held.items(), key=lambda item: -item[1])
            ],
            "holders",
            True,
        )
        drill(holder_steps(f, choice, []), "net")


def ancestry_view(r: Report) -> None:
    b = r.backward
    if b is None:
        st.warning("Ancestry unavailable. " + r.back_error)
        return
    with st.container(key="panel-ancestry"):
        title(
            "My ancestry",
            f"Latest recorded {r.cfg.pool} rating · {b.current:,} at {utc(b.latest.end) if b.latest else 'unknown time'} UTC. The backward query uses the chosen end date even if the forward run stopped early.",
        )
        if b.stopped:
            st.warning(b.stopped + ". Remaining shares stay unexplored.")
        deep = (
            st.radio(
                "View",
                ["Direct sources", "Earlier origins"],
                horizontal=True,
                label_visibility="collapsed",
            )
            == "Earlier origins"
        )
        parts = b.origins if deep else b.direct
        st.caption(
            f"{len(b.expanded)} donor branches explored. Unknown portions include any unresolved minting."
            if deep
            else "Each gain is reduced by later losses. Direct sources identify who gave you points, including any returns."
        )
        if deep and r.cfg.mode == "Saved replay":
            note(
                "This offline case stops at direct donors. Use Chess.com or the synthetic world to expand earlier origins."
            )
        items = charts.breakdown(parts)
        choice, others = ribbons(items, "ancestry" + str(deep), "Wallet", "SOURCE")
        selected = [
            p
            for p in parts
            if choice == "All"
            or charts.part_name(p) == choice
            or (choice == "Other destinations" and charts.part_name(p) in others)
        ]
        table(
            [
                {
                    "Type": p.kind,
                    "Player": p.owner.name,
                    "Points": p.amount,
                    "Game": link(p.path[-1].url) if p.path else link(b.seed.after[1]),
                    "Transfers / lookups": len(p.path),
                    "Reason": p.reason,
                    "Game path · newest first": " → ".join(g.url.split("/")[-1] for g in p.path),
                }
                for p in sorted(selected, key=lambda x: -x.amount)
            ],
            "ancestry",
            True,
        )
        with st.expander("Source games and rating evidence", expanded=choice != "All"):
            table(evidence(b, selected), "origins", True)


def timeline_view(r: Report) -> None:
    f = r.forward
    points = retention(f)
    with st.container(key="panel-timeline"):
        title(
            "Wallet timeline", "Select a point to see the underlying game. The opening is game 0."
        )
        policy = (
            st.radio(
                "Timeline metric",
                ["Rating & original points", "Pro-rata vs FIFO vs LIFO"],
                horizontal=True,
                label_visibility="collapsed",
            )
            != "Rating & original points"
        )
        selected = plot(charts.timeline(points, policy), "line" + str(policy), True)
        if policy:
            note(
                "FIFO spends the oldest points first. LIFO spends the newest first. All three series follow the opening lot continuously. Any points that return count as new arrivals here."
            )
        else:
            note(
                "Originals held include points that came back. The dotted line tracks only the originals that never left."
            )
        idx = int(selected[-1]["x"]) if selected else None
        rows = [s for s in f.steps if f.seed.root in s.game.players]
        if idx == 0:
            st.caption(f.seed.label)
        elif idx is not None and idx <= len(rows):
            drill(rows[idx - 1 : idx], "selected")
        else:
            drill(rows, "timeline")


def dilution(r: Report) -> None:
    f = r.forward
    pts = retention(f)
    if len(pts) < 2:
        st.info("The trace needs at least one completed game for a dilution forecast.")
        return
    half = half_life(pts)
    with st.container(key="panel-forecast"):
        title(
            "How long until half has left?",
            "Uninterrupted survival uses the fraction retained in each game. Returned points are excluded.",
        )
        cols = st.columns(3)
        cols[0].metric("Never left", f"{pts[-1].pro / f.seed.rating:.2%}")
        cols[1].metric(
            "Observed half-life", f"{half.observed} games" if half.observed else "Not reached"
        )
        cols[2].metric(
            "Fitted half-life",
            f"{half.geometric:.1f} games" if half.geometric is not None else "No decay",
        )
        horizon = st.slider("Future games", 10, 500, 150, 10)
        seed = st.number_input("Random seed", 0, 2147483647, 42)
        fc = forecast(pts, horizon, 4000, seed)
        plot(
            charts.fan(
                fc, f.seed.rating / 2, half.geometric - (len(pts) - 1) if half.geometric else None
            ),
            "fan",
        )
        note(
            f"At game +{horizon} the median is {fc.median[-1]:.2f} points. The middle 90% of 4,000 simulated paths span {fc.low[-1]:.2f}–{fc.high[-1]:.2f}. This resamples {len(pts) - 1} past retention factors independently. It assumes stable play and opponents. The range excludes model uncertainty."
        )
        if len(pts) < 31:
            st.warning(
                "Small sample. This is a conditional scenario with limited information about future losses."
            )
        with st.expander("Games used for the forecast and half-life", expanded=True):
            table(
                [
                    {
                        "Game": link(p.game.url),
                        "Index": p.index,
                        "Post": p.rating,
                        "Retained factor": p.factor,
                        "Pro-rata": p.pro,
                        "FIFO": p.fifo,
                        "LIFO": p.lifo,
                        "UTC": utc(p.game.end),
                    }
                    for p in pts
                    if p.game
                ],
                "factors",
                True,
            )


def study_view(r: Report) -> None:
    with st.container(key="panel-study"):
        title(
            "Epsilon and request budget",
            "Replay the same starting point from cached pages. Each distinct URL costs one simulated request. No network traffic.",
        )
        cfg = r.cfg
        a, b = st.columns(2)
        eps = a.text_input(
            "Cutoffs",
            "0.25, 1, 8, 10" if cfg.mode != "Synthetic" else "0, 4, 16",
            key="eps-grid" + cfg.mode,
        )
        budgets = b.text_input(
            "Page limits",
            "4, 8, 40" if cfg.mode != "Synthetic" else "2, 4, 10",
            key="lim-grid" + cfg.mode,
        )
        if st.button("Compare scenarios", type="primary"):
            try:
                values = [float(v) for v in eps.split(",")]
                limits = [int(n) for n in budgets.split(",")]
                if len(values) * len(limits) > 20 or min(limits) < 1:
                    raise ValueError("Use up to 20 combinations, with positive page limits")
                with st.spinner("Replaying cold caches…"):
                    st.session_state.trials = sensitivity(cfg, values, limits, DB)
            except ValueError as err:
                st.error(str(err))
        if "trials" not in st.session_state:
            st.caption(
                "Compare complete runs at the same date. A smaller budget can stop before any losses occur."
            )
            return
        trials = st.session_state.trials
        rows = []
        for t in trials:
            x = t.result
            rows.append(
                {
                    "ε": t.epsilon,
                    "Limit": t.limit,
                    "Status": "Partial" if t.error else "Complete",
                    "Reached UTC": x.as_of if x else "No seed",
                    "Pages": x.requests if x else None,
                    "Holders": len(x.held) if x else None,
                    "Held": sum(x.held.values()) if x else None,
                    "Away": sum(v for p, v in x.held.items() if p != x.seed.root) if x else None,
                    "Burned": x.burned if x else None,
                    "Unresolved": x.unresolved if x else None,
                    "Reason": t.error,
                }
            )
        table(rows, "trials", True)
        i = st.selectbox(
            "Inspect scenario",
            range(len(trials)),
            format_func=lambda j: f"ε {trials[j].epsilon:g}  ·  {trials[j].limit} pages",
        )
        chosen = trials[i]
        if chosen.result:
            drill(chosen.result.steps, "trial", True)
        if chosen.error:
            st.caption(chosen.error)


def audit(r: Report) -> None:
    f = r.forward
    with st.container(key="panel-audit"):
        title(
            "Game log",
            f"{len(f.steps):,} unique games in strict completion order. Forward cutoff · {f.as_of}.",
        )
        st.write(f"**{f.seed.rating} opening points** · {f.seed.label}")
        if url := link(f.seed.after[1]):
            st.link_button("Open starting game ↗", url)
        st.caption(
            f"Forward {f.requests}/{r.cfg.forward_limit} · Extra ancestry {r.backward_used}/{r.cfg.backward_limit} · "
            + (
                f"HTTP statuses {dict(Counter(r.statuses))} · {r.cache_hits} cache reads"
                if r.cfg.mode == "Chess.com"
                else "Offline · no HTTP requests"
            )
        )
        if r.assumptions:
            st.warning(
                "Assumed first ratings · " + ", ".join(f"{p} = {v}" for p, v in r.assumptions)
            )
        counts = Counter(row["Matches"] for row in ratings(f.steps) if row["Pre"] is not None)
        st.caption(
            "PGN Elo checks across known changes · "
            + " · ".join(f"{k} {v}" for k, v in sorted(counts.items()))
        )
        query = st.text_input("Search a player or game ID").strip().lower()
        steps = [
            s
            for s in f.steps
            if query in s.game.url.lower() or any(query in p.name.lower() for p in s.game.players)
        ]
        drill(steps, "games", True)


with st.sidebar:
    sidebar()
if "run" not in st.session_state:
    st.session_state.run = launch(Config(), DB)
report = st.session_state.run
header(report)
views = {
    "Flow": flow,
    "Network": network,
    "My ancestry": ancestry_view,
    "Timeline": timeline_view,
    "Forecast": dilution,
    "Sensitivity": study_view,
    "Game log": audit,
}
view = st.radio("Report", list(views), horizontal=True, label_visibility="collapsed", key="nav")
views[view](report)
st.caption(
    "Holdings are lower bounds under the stated ledger assumptions. Unresolved points never re-enter the trace. Chess.com does not track point ownership."
)
