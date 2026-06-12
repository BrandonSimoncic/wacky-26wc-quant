# wc26-top8 — 2026 World Cup Quarterfinalist Predictor

Predicts the **8 quarterfinalists ("top 8")** of the 2026 FIFA World Cup (June 11 – July 19,
2026), assigning each of the **48 qualified teams** a probability of reaching the quarterfinal.

> ⚠️ **Entertainment only.** This is an office prediction game. All data sources are
> read-only and public. No trading, no order placement, no authenticated endpoints,
> no credentials anywhere in this repo.

## Current Prediction

From the latest run (2026-06-11, pre-tournament), `P_final = 0.6·P_sim + 0.4·P_kalshi`:

| Rank | Team | P_sim | P_kalshi | P_final |
|------|------|-------|----------|---------|
| 1 | Spain | 0.563 | 0.595 | **0.576** |
| 2 | Argentina | 0.598 | 0.515 | **0.565** |
| 3 | France | 0.492 | 0.575 | **0.525** |
| 4 | England | 0.415 | 0.555 | **0.471** |
| 5 | Brazil | 0.409 | 0.475 | **0.436** |
| 6 | Portugal | 0.320 | 0.515 | **0.398** |
| 7 | Netherlands | 0.312 | 0.405 | **0.349** |
| 8 | Germany | 0.294 | 0.385 | **0.331** |

Full 48-team table, decision-tree rules, model-vs-market disagreements, and weather hot-takes:
[`output/top8.md`](output/top8.md). Bracket visualization: `output/bracket.png`.

## How It Works

Five data pipelines feed one model:

```
 martj42 results CSV ──► src/elo.py ───────► elo_current.csv, training_matches.parquet
 Kalshi public API ────► src/kalshi.py ────► kalshi/team_probs.csv
 Open-Meteo API ───────► src/weather.py ───► weather_features.csv
 Squad research ───────► (squad-researcher) ► squads.csv
 Wikipedia (official) ─► (bracket-engineer) ► groups.json, schedule.json
                                                      │
 alpha research CSVs ──► src/alpha.py ─────► alpha_features.csv (per-team Elo offsets)
                                                      │
                          src/model.py  ◄─────────────┘
                          1. Train W/D/L match model (GradientBoosting on Elo + squad
                             + weather features; must beat an Elo-only baseline in CV)
                          2. 20,000 Monte Carlo tournament simulations through the full
                             official bracket (src/tournament.py) → P_sim(reach QF)
                          3. Ensemble with Kalshi market prices → P_final
                          4. Write output/top8.md + output/bracket.png + results.csv
```

The tournament resolver (`src/tournament.py`) implements the real 2026 format: 12 groups of 4,
the official FIFA tiebreaker chain, third-place ranking, the 495-combination third-place slot
assignment table (Annex C), and R32 → R16 → QF progression. Played matches are fetched live
from Wikipedia and pinned in the simulation, so re-runs during the tournament condition on
actual results.

A second "alpha" layer (`src/alpha.py`) adds unconventional signals — travel/rest burden,
club-season fatigue, diaspora crowd support, referee/host bias — as a capped per-team Elo
offset (±50 Elo). Its impact is reported honestly: the current sensitivity analysis shows the
top-8 set is **unchanged** by alpha (see `docs/research/alpha-sensitivity.md`).

Detailed write-ups:

- [`docs/architecture.md`](docs/architecture.md) — pipeline stages, modules, subagent orchestration
- [`docs/methodology.md`](docs/methodology.md) — Elo system, match model, Monte Carlo, ensemble, alpha signals
- [`docs/data-dictionary.md`](docs/data-dictionary.md) — every data file and column
- [`SOURCES.md`](SOURCES.md) — squad-research citations
- [`STATUS.md`](STATUS.md) — append-only, dated build log

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.13 (pinned in `.python-version`).

```bash
uv sync                 # install dependencies
make update             # full refresh: Elo + Kalshi + weather + alpha → re-simulate → outputs
make test               # run the pytest suite (157 tests)
```

`make update` is the single entrypoint — it refreshes every data source, re-simulates, and
regenerates `output/top8.md` + `output/bracket.png`. The group stage runs June 11–27;
**re-run weekly during the tournament** so predictions condition on played matches.

Individual stages (each is an independent CLI):

| Command | Stage |
|---------|-------|
| `make elo` (`python -m src.elo refresh`) | Download martj42 results, recompute World Football Elo |
| `make kalshi` (`python -m src.kalshi pull`) | Pull Kalshi WC2026 market prices → team probabilities |
| `make weather` (`python -m src.weather refresh`) | Open-Meteo forecasts → per-fixture/per-team features |
| `make alpha` (`python -m src.alpha build`) | Build alpha signals → per-team Elo offsets |
| `make model` (`python -m src.model run`) | Train, simulate 20k tournaments, ensemble, write outputs |

## Configuration

All knobs live in [`config.yaml`](config.yaml):

```yaml
ensemble:                 # P_final = 0.6·P_sim + 0.4·P_kalshi
  sim_weight: 0.6
  kalshi_weight: 0.4
simulation:
  n_sims: 20000
knockout:                 # extra-time/shootout: Elo-weighted coin flip
  coin_flip_base: 0.5
  elo_scale: 4000
  clip: [0.35, 0.65]
alpha:                    # outlier signals, capped at ±50 Elo per team
  enabled: true
  cap_elo: 50
  weights: { fifa_political_edge: 10, ref_bias_edge: 10, fatigue: 15, travel: 10, diaspora: 15 }
```

If Kalshi has no usable price for a team, the model falls back to `P_sim` only for that team
(flagged in the output table). Setting `alpha.enabled: false` (or `--no-alpha`) reproduces the
baseline run.

## Repository Layout

```
├── CLAUDE.md             # agent conventions + canonical team-name table
├── Makefile              # single entrypoint: make update / make test
├── config.yaml           # ensemble weights, sim count, knockout + alpha params
├── src/                  # pipeline modules (see docs/architecture.md)
├── data/                 # generated datasets (see docs/data-dictionary.md)
│   ├── groups.json       #   AUTHORITATIVE 48-team roster + 12 groups
│   ├── schedule.json     #   104-match schedule with venues + UTC kickoffs
│   ├── kalshi/           #   market catalog, team probabilities, unmapped titles
│   └── raw/              #   downloaded source files (martj42 CSV, Wikipedia dumps)
├── output/               # top8.md, bracket.png, results.csv, results_no_alpha.csv
├── tests/                # pytest suite (157 tests, network-free units)
├── docs/                 # architecture, methodology, data dictionary, plans, research
├── scripts/              # one-off research scripts
└── SOURCES.md            # squad-research citations
```

## Development Notes

- **Canonical team names** are FIFA's official English short forms with diacritics
  (Türkiye, Côte d'Ivoire, Curaçao). `data/groups.json` is authoritative; the alias table
  in `CLAUDE.md` maps source-specific spellings. Joins in the modeler are **strict** —
  an unmatched team name raises rather than producing silent NaN rows.
- **Subagent-orchestrated build**: each pipeline stage is owned by a dedicated Claude Code
  agent defined in `.claude/agents/` (kalshi-scout, data-engineer, weather-scout,
  squad-researcher, bracket-engineer, modeler). See `docs/architecture.md`.
- **Timestamps**: every market/forecast snapshot records an ISO-8601 UTC timestamp so
  re-runs are auditable.
- Tests: `uv run pytest -q`. Lint: `uv run ruff check`.
