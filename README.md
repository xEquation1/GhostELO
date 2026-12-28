# GhostELO

[Open GhostELO in your browser](https://xequation1.github.io/GhostELO/)

The web edition runs the Python ledger in a dedicated Pyodide worker. Enter a username and choose **Entire history**. The default opening is the first published post. Set an assumed first rating in **Settings** to include the first game in the transfer calculation. **My ancestry → Recursive origins** follows earlier donors, largest surviving share first. **Practice world** demonstrates a complete recursive trace. The saved replay starts instantly from a ten-game window and covers direct donors only.

The selected player's archive loads first. Full personal history, rating timeline and dilution forecasts are separate from network coverage. The default budget is 100 new forward requests, 50 additional ancestry requests and 20 donor expansions. Adjust these under Settings. One third of a sufficiently large ancestry budget is reserved for deeper origins when expansion is requested. A budget is per run. If the archive alone exceeds it, repeat with cached pages or raise the limit. Continue from cache replays the same cutoff with another allowance. A partial holder balance applies only at the reported stopping date. With many opponents, complete network coverage can require impractically many pages.

Browser requests go directly to Chess.com, serially with retry and backoff. The browser manages the User-Agent and HTTP validators. IndexedDB holds reduced public records on this device for five minutes for active indexes and months and one day for past months. Settings can refresh or clear stored pages. Browser storage quotas, connectivity, memory and upstream policies can limit a run. Keep the tab open. Stop terminates the worker. The desktop app uses SQLite and a contact-bearing User-Agent. The web app uses jsDelivr for Pyodide 0.27.7 and loads NumPy only for forecasts.

For development, run `python web/build.py` to regenerate docs/core.py from the Python source, then `python -m web.example` for the preview and `python -m http.server 8000 -d docs` to serve locally. The build makes the archive call chain awaitable and replaces the HTTP transport. Run the tests before deploying the docs tree to gh-pages. The scoresheet design uses [Unslop by Damir Sokolovsky](https://github.com/heydamir/unslop), CC BY 4.0, as design guidance.

**Chess.com does not track individual points.** GhostELO models a rating as a wallet and traces hypothetical ownership through published rating changes. The estimates depend on the starting game, assumptions and coverage.

## Run locally

Use Python 3.11–3.13. Extract the project and open a terminal in the folder containing app.py. On Windows PowerShell run

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

On macOS or Linux run

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m streamlit run app.py
```

Visit http://127.0.0.1:8501. The dashboard starts with a saved public replay. No network or account access is needed after installation for this mode. The original downloadable Python package also includes a Git bundle.

## Using the dashboard

1. Open **Saved replay** to explore xEquation's 10 rapid games from [the 852 anchor](https://www.chess.com/game/live/190855511654) through [the 833 endpoint](https://www.chess.com/game/live/191011638222) on 27 December 2026 UTC. These are window points. They do not represent account-opening points.
2. **Chess.com** uses serial public GETs. Supply your real contact email or HTTPS contact page for the User-Agent, or set GHOSTELO_CONTACT. Select the class, cutoff date and recent or full history. First recorded game accepts an optional assumed pre-game rating. A blank value starts just after that game. Other opening assumptions accept one username=rating per line. They apply only if the full available index establishes no predecessor. Press **Trace points** to apply changes.
3. Set a forward request cap and a separate additional ancestry cap. On exhaustion read the exact last committed state. Larger limits and cached pages let a rerun get further. A full-career crawl at low epsilon can be very expensive. Start with a short window. A rate-limit pause calls for waiting before retrying.
4. **Flow** ranks destinations and defaults to points outside the wallet. Toggle the home balance to see the full partition. Click a ribbon or select a name. **Network** shows up to 12 other holders with gross transfer arrows, plus the full balance table. Expand rating evidence for game links, PGN and previous posts.
5. **My ancestry** separates direct donors and newly minted points from earlier origins. Increase donor branches for more depth in live mode. Each branch can involve many games. Ancestry uses the latest available post through the requested date, even when forward tracing stopped earlier. Compare like dates.
6. **Timeline** compares balances and loss policies. **Forecast** plots half-life and an empirical bootstrap with its input games. **Sensitivity** replays a grid from the local cache only. An absent page stops a trial. Compare runs that reach the same date. **Game log** has the source links, assumed ratings, request counts and CSV exports.
7. **Synthetic** provides a completely known four-player world. Re-run it with cutoff 4, then 0, to see a returning fraction disappear and reappear.

## Public replay results

The saved window was read from [the xEquation archive](https://api.chess.com/pub/player/xequation/games/2026/12) and counterparty archives. It includes 67 forward games after deduplication. At epsilon 1 the opening 852 divides into 802.87091 still held, 47.43105 traced to six other people, zero known burn and 1.69803 unresolved. Rounding is for display. The ending 833 consists of 802.87091 continuously held plus surviving contributions from ChongssPearlss (8), LearnableAdoration (7.92317), know193 (7.60956) and hmydjdhdh (6.59636). No direct mint was needed.

| Epsilon | Cold page cap | Pages read | Reached endpoint | Unresolved at endpoint |
|---:|---:|---:|:---|---:|
| 1 | 8 | 8 | No | — |
| 1 | 40 | 33 | Yes | 1.69803 |
| 8 | 40 | 8 | Yes | 31.44204 |
| 10 | 40 | 8 | Yes | 49.12909 |

The 36 monthly suffixes in ghostelo/rapid.json retain only required public game fields and subsequent same-class records through the fixed end. They contain 292 distinct games including prior evidence and later records. The offline case supports direct ancestry only. Finer cutoffs can reach the edge of the snapshot. To regenerate, populate the SQLite cache with the same window, cutoff 1798405361, epsilon 1 and direct ancestry, then run `python -m ghostelo.snapshot ghostelo.sqlite replay.json`. Public data can change.

## Audit and development

See [API verification](docs/verification.md) and [derivations and limitations](docs/model.md). Run these commands with the virtual environment's Python.

```bash
python -m pytest -q
python -m ruff check .
python -m mypy ghostelo app.py
python -m ghostelo.verify erik 2024/01 --contact "$GHOSTELO_CONTACT"
```

Only the final command accesses the live service. The local SQLite cache stores compressed public responses, including PGNs. Keep it private, choose its location with GHOSTELO_DB, or delete it after stopping the app to clear it. Live runs use freshness headers and revalidate stale entries with ETags when offered. The revalidate switch also checks fresh entries. No passwords or access tokens are needed. Run one local server process per cache. The client lock serializes attempts within a process.
