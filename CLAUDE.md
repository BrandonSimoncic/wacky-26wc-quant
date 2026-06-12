# wc26-top8 — Project Conventions

## Project Goal

Predict the **8 quarterfinalists ("top 8")** of the 2026 FIFA World Cup (June 11 – July 19, 2026),
with a probability for each of the **48 teams** of reaching the quarterfinal.

> **Entertainment only.** Read-only public data sources. No trading, no order placement, no
> authenticated endpoints, no credentials. This is an office prediction game.

## How This Project Is Built (read this first)

This project is **subagent-orchestrated** to keep the orchestrator's context lean.

> **Orchestrator rule:** **Delegate all data pulls and heavy analysis to subagents; the
> orchestrator only plans, reviews summaries, and integrates.** Never read raw data files
> directly — read only `STATUS.md` and the agents' ≤15-line reports. Re-delegate fixes to the
> owning agent rather than fixing inline.

The six subagents live in `.claude/agents/` (created in Phase 0; loaded at session start):

| Agent | Model | Tools | Responsibility |
|-------|-------|-------|----------------|
| `kalshi-scout` | haiku | Bash, Read, Write | Pull + normalize Kalshi market prices → team probabilities |
| `data-engineer` | sonnet | Bash, Read, Write | Historical results + World Football Elo pipeline |
| `weather-scout` | sonnet | Bash, Read, Write | Open-Meteo forecasts → per-fixture/per-team weather features |
| `squad-researcher` | haiku | Bash, Read, Write, MCP web | Squad / injury / value / star-power research |
| `bracket-engineer` | sonnet | Bash, Read, Write | Groups, schedule, official tiebreakers, R32→R16→QF resolver |
| `modeler` | sonnet | Bash, Read, Write | Train models, 20k Monte Carlo, ensemble, final outputs |

### Shared rules every agent follows

1. **Files are the interface.** Write all raw data, intermediate results, and detailed logs to
   disk under the assigned paths. NEVER paste raw API responses, CSVs, or long logs into a reply.
2. **Reports are ≤ 15 lines:** what was produced, file paths, row/record counts, validation
   checks passed/failed, and any blockers.
3. **Append a dated entry to `STATUS.md`.** If a concurrent append conflicts (Phase 1 runs four
   agents in parallel), write to `STATUS-<agentname>.md` instead; the orchestrator merges these.
4. **Read this `CLAUDE.md` before starting** — it holds conventions and canonical team names.

### Web access (environment constraint)

The built-in `WebFetch`/`WebSearch` tools are blocked by a hook in this environment. Agents pull
data with **`Bash` + `curl`** (Kalshi API, martj42 CSV, and Open-Meteo are all plain HTTPS GETs).
`squad-researcher` additionally has the **MCP web tools**
(`mcp__plugin_pilot_web-search__search`, `mcp__plugin_pilot_web-fetch__fetch_url`) for open-ended
research — discover them with `ToolSearch` if they are not preloaded.

## Directory Layout

```
wc26-top8/
├── CLAUDE.md                 # this file — conventions + canonical names
├── STATUS.md                 # append-only dated log (per-agent fallback: STATUS-<agent>.md)
├── Makefile                  # `make update` = full refresh + re-simulate + regenerate outputs
├── config.yaml               # ensemble weights (sim=0.6, kalshi=0.4), sim count (20000), etc.
├── pyproject.toml            # uv project `wc26-top8`
├── data/
│   ├── groups.json           # AUTHORITATIVE 48-team roster + 12 groups (bracket-engineer)
│   ├── schedule.json         # 104-match schedule, venues, UTC kickoffs (bracket-engineer)
│   ├── elo_current.csv       # team, rating as of today (data-engineer)
│   ├── training_matches.parquet  # historical rows + pre-match Elo (data-engineer)
│   ├── weather_features.csv  # per-fixture + per-team weather features (weather-scout)
│   ├── squads.csv            # per-team squad features (squad-researcher)
│   ├── alpha_features.csv    # Part-2 outlier alpha signals → per-team Elo offset (src/alpha.py)
│   ├── alpha_research_politics.csv  # FIFA politics + referee bias scores (squad-researcher)
│   ├── alpha_research_crowd.csv     # diaspora shares + club fatigue scores (squad-researcher)
│   ├── raw/                  # downloaded source files in data/raw/ (martj42 CSV, etc.)
│   └── kalshi/
│       ├── catalog.json      # full audited Kalshi event/market catalog
│       ├── team_probs.csv    # team probabilities from markets
│       └── unmapped.txt      # market titles that did not map to a canonical team
├── src/                      # tournament.py, elo.py, kalshi.py, alpha.py, alpha_report.py, model code
├── output/                   # top8.md, bracket.png, results.csv, results_no_alpha.csv
├── tests/                    # pytest suite
├── docs/plans/               # /spec plan files
└── docs/research/            # alpha-signals research + sensitivity docs (cited)
```

## Canonical Team Names

**The authoritative list of the 48 qualified teams and the 12 groups lives in `data/groups.json`**
(fetched from official FIFA sources by `bracket-engineer`). **Do not hand-fabricate the roster.**

This table is the **normalization reference**: it maps the alias forms used across sources
(martj42 results CSV, Kalshi market titles, news/squad sites) to the **canonical** name used
everywhere in this project. Canonical names follow FIFA's official English short form (which is
what `data/groups.json` uses). Every agent must normalize incoming names through this table before
writing keyed outputs. Any title that cannot be mapped goes to `data/kalshi/unmapped.txt` (for
Kalshi) and is flagged in the agent's report.

| Canonical (FIFA form) | Known aliases (normalize these → canonical) |
|-----------------------|---------------------------------------------|
| USA | United States, United States of America, U.S.A., US |
| Türkiye | Turkey, Turkiye |
| Korea Republic | South Korea, Korea, Republic of; S. Korea; Korea (Rep.) |
| Korea DPR | North Korea, DPR Korea, Korea, DPR |
| IR Iran | Iran, Islamic Republic of Iran |
| Republic of Ireland | Ireland, Ireland Republic, Eire, ROI |
| Côte d'Ivoire | Ivory Coast, Cote d'Ivoire, Cote dIvoire |
| Czechia | Czech Republic, Czech Rep. |
| Cabo Verde | Cape Verde, Cape Verde Islands |
| China PR | China, P.R. China, Chinese |
| DR Congo | Democratic Republic of the Congo, Congo DR, Congo-Kinshasa |
| Congo | Republic of the Congo, Congo-Brazzaville |
| North Macedonia | Macedonia, FYR Macedonia, FYROM |
| Bosnia and Herzegovina | Bosnia, Bosnia-Herzegovina, BiH |
| United Arab Emirates | UAE |
| Saudi Arabia | KSA, Saudi |
| Curaçao | Curacao |
| Trinidad and Tobago | Trinidad & Tobago, T&T |
| Antigua and Barbuda | Antigua & Barbuda |
| United States Virgin Islands | US Virgin Islands, U.S. Virgin Islands |

**Notes & rules:**

- The table above is **not exhaustive** — it covers the names known to differ across sources. When
  a source name is not in the left or right columns, first try a case-insensitive exact match
  against `data/groups.json`; if still unmatched, record it (e.g. `data/kalshi/unmapped.txt`) and
  flag it. Never silently drop or guess a non-trivial mapping.
- Diacritics: store canonical names **with** their official diacritics (Türkiye, Côte d'Ivoire,
  Curaçao). When matching incoming strings, compare case- and diacritic-insensitively, then write
  the canonical (diacritic-bearing) form.
- `data-engineer` must map every martj42 team string to canonical before writing `elo_current.csv`
  / `training_matches.parquet`. `modeler` performs joins on canonical names with a **strict check
  that raises on any unmatched team** (no silent NaN rows).

## Conventions

- **Python:** `uv` project; run with `uv run ...`. Tests with `uv run pytest -q`.
- **Single entrypoint:** `make update` refreshes results + Kalshi + weather, re-simulates, and
  regenerates `output/top8.md` + `output/bracket.png`. Group stage runs June 11–27; re-run weekly.
- **Config:** ensemble weights and the simulation count live in `config.yaml`
  (`P_final(reach QF) = 0.6·P_sim + 0.4·P_kalshi`; `n_sims = 20000`).
- **Timestamps:** record an ISO-8601 UTC timestamp in any market/forecast snapshot so re-runs are
  auditable.
