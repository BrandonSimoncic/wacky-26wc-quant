# Architecture

How the wc26-top8 pipeline is structured: the stages, the modules that implement them, the
files that connect them, and the subagent orchestration model used to build it.

## Design Principles

1. **Files are the interface.** Every stage reads from and writes to well-known paths under
   `data/` and `output/`. No stage calls another in-process; the Makefile wires them.
2. **Each stage is an independent CLI.** `python -m src.<module> <verb>` — runnable and
   testable in isolation, idempotent on re-run.
3. **Strict name discipline.** All keyed outputs use canonical FIFA team names (see the
   alias table in `CLAUDE.md`). The modeler's joins raise on any unmatched team — silent
   NaN rows are treated as bugs, not data quirks.
4. **Auditable snapshots.** Market pulls and weather forecasts embed ISO-8601 UTC
   timestamps so any output can be traced to the data it saw.

## Pipeline Stages

`make update` runs the stages in dependency order: `elo → kalshi → weather → alpha → model`.

### Stage 1 — Elo pipeline (`src/elo.py`)

`python -m src.elo refresh`

- Downloads the [martj42/international_results](https://github.com/martj42/international_results)
  CSV (~49,500 international matches since 1872) to `data/raw/results.csv`.
- Normalizes every team string to canonical form via the alias map; unmappable strings go
  to `data/raw/unmapped_elo.txt` (all are historical non-WC2026 nations).
- Computes World Football Elo ratings from a 1500 start in 1994 (see
  [methodology](methodology.md#elo-ratings)).
- Writes `data/elo_current.csv` (323 teams) and `data/training_matches.parquet`
  (15,812 matches from 2010+ with pre-match Elo columns for model training).

### Stage 2 — Kalshi market scout (`src/kalshi.py`)

`python -m src.kalshi pull`

- Pulls public market data from the Kalshi elections API
  (`https://api.elections.kalshi.com/trade-api/v2`) — read-only, unauthenticated, no orders.
- Discovers the six WC2026 events (champion, reach-QF/R16/semi/final, group winners;
  252 markets total) by full event enumeration plus a belt-and-suspenders list of known
  event tickers.
- Maps market titles to canonical teams with a word-boundary, longest-first matcher
  (so "DR Congo" never collapses to "Congo"); unmatched titles land in
  `data/kalshi/unmapped.txt` rather than being guessed.
- Extracts probabilities from bid/ask midpoints (falling back to last price), normalizes
  **only** mutually-exclusive market sets (champion sums to 1.0); independent reach-round
  markets keep their raw implied probabilities (reach-QF sums to ≈ 8 — eight teams reach
  the QF).
- Writes `data/kalshi/catalog.json`, `data/kalshi/team_probs.csv`, `data/kalshi/unmapped.txt`.

### Stage 3 — Weather features (`src/weather.py`)

`python -m src.weather refresh`

- Fetches Open-Meteo forecasts for all 16 host cities at each scheduled kickoff; dates
  beyond the ~16-day forecast horizon fall back to Open-Meteo climatology (2000–2020
  June/July averages), with a hardcoded table as a second backstop.
- Derives per-fixture features (heat index, afternoon-kickoff flag, altitude) and
  per-team aggregates (heat exposure, altitude games, climate mismatch vs. the team's
  home climate norm).
- Writes `data/weather_features.csv` (104 fixture rows + 48 team rows).

### Stage 4 — Alpha signals (`src/alpha.py`)

`python -m src.alpha build`

- Computes travel/rest burden per team from `data/schedule.json`: haversine distances
  between consecutive venues, rest days, and timezone shifts (via `zoneinfo`).
- Merges researched signals from `data/alpha_research_politics.csv` (FIFA political edge,
  referee bias) and `data/alpha_research_crowd.csv` (diaspora crowd share, club-season
  fatigue) — produced by the squad-researcher agent with citations in `docs/research/`.
- Scales each signal to [-1, 1], applies the weights from `config.yaml`, and caps the
  composite at ±50 Elo. Diaspora is forced to 0 for hosts (USA/Mexico/Canada).
- Writes `data/alpha_features.csv`. `src/alpha_report.py` renders the alpha section of
  `output/top8.md` and the sensitivity report.

### Stage 5 — Model + simulation (`src/model.py`)

`python -m src.model run` (plus `--no-alpha` for the baseline run)

1. **Train** a W/D/L GradientBoosting match model on `training_matches.parquet`, with
   strict-join features from squads and weather. It must beat an Elo-only baseline in
   5-fold CV log-loss or the run is flagged.
2. **Cache** pairwise win/draw/loss probabilities for all team pairs (with alpha Elo
   offsets applied), so the Monte Carlo loop never calls the GBM per-simulation.
3. **Simulate** 20,000 full tournaments through `src/tournament.py`. Played matches
   (fetched from Wikipedia via `src/results_fetcher.py`) are pinned; only unplayed
   matches are sampled.
4. **Ensemble** `P_final = 0.6·P_sim + 0.4·P_kalshi(reach QF)`, falling back to `P_sim`
   for any team without a usable Kalshi quote.
5. **Write** `output/top8.md`, `output/bracket.png`, `output/results.csv`
   (and `results_no_alpha.csv` from the baseline run).

The Makefile runs the `--no-alpha` baseline first with the same seed, so the alpha-on run
can render a matched "top movers vs. baseline" table.

### Tournament resolver (`src/tournament.py`)

Used by the simulation, not a standalone stage:

- Group standings with the **full official tiebreaker chain**: points → head-to-head
  points/GD/goals among tied teams → overall GD/goals → fair play → FIFA ranking → lots.
- Third-place ranking across the 12 groups, and R32 slot assignment using the official
  **495-combination table** (Annex C of the FIFA regulations, in
  `data/raw/third_place_combos.json`).
- Knockout progression R32 → R16 → QF. Knockout draws resolve via an Elo-weighted coin
  flip (`config.yaml: knockout`).

`src/results_fetcher.py` scrapes live Wikipedia group pages for confirmed scores;
`src/_constants.py` holds the FIFA 3-letter code → canonical name map.

## Module Map

| Module | Lines | Role | CLI |
|--------|-------|------|-----|
| `src/elo.py` | ~465 | martj42 download + World Football Elo | `python -m src.elo refresh` |
| `src/kalshi.py` | ~435 | Kalshi market pull + normalization | `python -m src.kalshi pull` |
| `src/weather.py` | ~500 | Open-Meteo features | `python -m src.weather refresh` |
| `src/alpha.py` | ~245 | Alpha-signal composite → Elo offsets | `python -m src.alpha build` |
| `src/alpha_report.py` | ~205 | Alpha markdown sections + sensitivity | `python -m src.alpha_report sensitivity` |
| `src/model.py` | ~955 | Train, simulate, ensemble, outputs | `python -m src.model run [--no-alpha]` |
| `src/tournament.py` | ~565 | Official bracket resolver | (library) |
| `src/results_fetcher.py` | ~85 | Live Wikipedia results | (library) |
| `src/_constants.py` | ~55 | FIFA code → canonical name map | (library) |

## Subagent Orchestration

This repo was built with a **lean-orchestrator** pattern: a coordinating Claude Code session
delegates all data pulls and heavy analysis to six specialized subagents defined in
`.claude/agents/`. The orchestrator reads only `STATUS.md` and ≤15-line agent reports —
never raw data.

| Agent | Owns | Outputs |
|-------|------|---------|
| `bracket-engineer` | Groups, schedule, tournament resolver | `groups.json`, `schedule.json`, `src/tournament.py` |
| `data-engineer` | Historical results + Elo pipeline | `elo_current.csv`, `training_matches.parquet` |
| `kalshi-scout` | Kalshi market prices | `data/kalshi/*` |
| `weather-scout` | Open-Meteo features | `weather_features.csv` |
| `squad-researcher` | Squad/injury/value research + alpha research | `squads.csv`, `alpha_research_*.csv`, `SOURCES.md` |
| `modeler` | Models, Monte Carlo, ensemble, outputs | `output/*`, `src/model.py` |

Shared agent rules (full text in `CLAUDE.md`): files are the interface; reports are ≤15
lines; every piece of work appends a dated entry to `STATUS.md`; all names normalize through
the canonical table. The built-in `WebFetch`/`WebSearch` tools are hook-blocked in this
environment, so agents fetch with `curl` (plus MCP web tools for the squad-researcher).

## Testing

157 pytest tests (`uv run pytest -q`), all network-free units:

| File | Covers |
|------|--------|
| `tests/test_tournament.py` | Tiebreakers, third-place ranking, bracket progression |
| `tests/test_elo.py` | K-factors, goal-diff multiplier, name normalization |
| `tests/test_kalshi.py` | Team matching, probability extraction, market classification |
| `tests/test_weather.py` | Heat index, local-hour approximation, afternoon flag |
| `tests/test_model.py` | Ensemble fallback, Kalshi coverage validation, scoreline sampling |
| `tests/test_alpha.py` | Travel math, signal scaling, cap/host-zeroing, report sections |
