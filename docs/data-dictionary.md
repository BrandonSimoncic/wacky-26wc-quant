# Data Dictionary

Every generated file under `data/` and `output/`, its producer, and its columns.
All team-keyed files use **canonical FIFA team names** (with diacritics: Türkiye,
Côte d'Ivoire, Curaçao) — see the alias table in `CLAUDE.md`.

## Authoritative Tournament Data (bracket-engineer)

### `data/groups.json`

The authoritative 48-team roster. **Never hand-edit** — sourced from the official
December 2025 draw (via Wikipedia).

```json
{ "groups": [ { "name": "A", "teams": ["Mexico", "South Africa", "Korea Republic", "Czechia"] }, ... ] }
```

12 groups × 4 teams. Every other team-keyed file in the repo must join against this list.

### `data/schedule.json`

All 104 matches (72 group + 16 R32 + 8 R16 + 4 QF + 2 SF + 1 third-place + 1 final).

```json
{ "matches": [ { "match_num": 1, "round": "group", "group": "A",
                 "home": "Mexico", "away": "South Africa",
                 "kickoff_utc": "2026-06-11T19:00:00Z",
                 "venue": "Estadio Azteca", "host_city": "Mexico City" }, ... ] }
```

`kickoff_utc` is converted from local time; no match is missing it. Knockout matches use
placeholder team labels until resolved.

### `data/raw/third_place_combos.json`

FIFA's official 495-combination table (Annex C): for each possible set of 8 advancing
third-placed groups, which R32 slot each one fills. Parsed from the Wikipedia template.

## Elo Pipeline (data-engineer — `src/elo.py`)

### `data/raw/results.csv`

Raw martj42 download: 49,472 international matches, 1872 – present. Columns are the
upstream schema (`date, home_team, away_team, home_score, away_score, tournament, city,
country, neutral`). Future fixtures without scores are dropped on load.

### `data/elo_current.csv`

| Column | Meaning |
|--------|---------|
| `team` | Canonical name (323 teams; all 48 WC2026 teams present) |
| `rating` | World Football Elo as of the last processed match |

### `data/training_matches.parquet`

15,812 matches from 2010+ for model training. Key columns: home/away teams (canonical),
scores, `elo_home`/`elo_away` (**pre-match** ratings), `neutral`, `tournament`,
`importance` (K-factor tier).

### `data/raw/unmapped_elo.txt`

Team strings that did not map to a canonical name (~286 entries — all historical or
non-qualified nations; zero WC2026 teams may ever appear here).

## Kalshi Markets (kalshi-scout — `src/kalshi.py`)

### `data/kalshi/team_probs.csv` (48 rows, one per team)

| Column | Meaning |
|--------|---------|
| `team` | Canonical name |
| `p_champion` | Implied P(win the tournament) — normalized so the column sums to 1.0 |
| `p_reach_qf` | Implied P(reach quarterfinal) — **raw, not normalized** (independent yes/no markets; column sums to ≈ 8) |
| `p_win_group` | Empty in current data (Kalshi lists group winners per group, not per team) |
| `p_advance` | Empty in current data (no advance-from-group markets in the primary events) |
| `timestamp` | ISO-8601 UTC snapshot time |
| `liquidity_flag` | `bid_ask` (midpoint of two-sided quote), `last_price` (fallback), or `none` |

### `data/kalshi/catalog.json`

Full audited event/market catalog from the pull (6 events, 252 markets).

### `data/kalshi/unmapped.txt`

Market titles that did not map to a canonical team. Currently 12 entries — all group-level
"Group X" titles from the group-winner event, correctly excluded as not per-team.

## Weather (weather-scout — `src/weather.py`)

### `data/weather_features.csv` (152 rows: 104 `fixture` + 48 `team`)

| Column | Rows | Meaning |
|--------|------|---------|
| `row_type` | both | `fixture` or `team` |
| `match_num`, `round`, `group`, `home`, `away`, `kickoff_utc`, `host_city`, `venue` | fixture | From schedule.json |
| `altitude_m` | fixture | Venue altitude (Mexico City 2240 m, Zapopan 1566 m, Guadalupe 538 m, rest < 700 m) |
| `temp_c`, `humidity`, `heat_index` | fixture | Forecast (or climatology) at kickoff; heat index per the NWS formula above 27 °C |
| `is_afternoon`, `local_hour` | fixture | Approximate local kickoff hour |
| `is_forecast` | fixture | `True` = real Open-Meteo forecast; `False` = 2000–2020 Jun/Jul climatology fallback |
| `fetched_at` | fixture | ISO-8601 UTC fetch time |
| `team` | team | Canonical name |
| `heat_exposure` | team | Aggregate heat-index burden across the team's group fixtures |
| `altitude_games` | team | Count of high-altitude group fixtures |
| `home_norm_c`, `home_norm_source` | team | Team's home-climate June norm and where it came from |
| `climate_mismatch` | team | Tournament conditions vs. home norm (feeds the match model) |

## Squads (squad-researcher)

### `data/squads.csv` (48 rows)

| Column | Meaning |
|--------|---------|
| `team` | Canonical name |
| `key_squad` | Headline players (free text) |
| `injuries_suspensions` | Known absences at research time (free text) |
| `squad_market_value_eur` | Total squad value, € millions (Transfermarkt-based) |
| `average_age` | Mean squad age, June 2026 |
| `top5_league_players` | Players in the top-5 European leagues (EPL/La Liga/Serie A/Bundesliga/Ligue 1) |
| `star_power_score` | Subjective 0–10, calibrated across all 48 teams |

Citations and methodology: `SOURCES.md`.

## Alpha Signals (`src/alpha.py` + squad-researcher)

### `data/alpha_research_politics.csv` / `data/alpha_research_crowd.csv` (48 rows each)

Research inputs with per-row `rationale` and `sources` columns:

| File | Signal columns | Notes |
|------|----------------|-------|
| politics | `fifa_political_edge` (all 0.0 — no claim met the evidence bar), `ref_bias_edge` (non-zero only for hosts) | `docs/research/alpha-politics-referee.md` |
| crowd | `diaspora_share` [0, 1], `fatigue_minutes_index` [-1, 1] | `docs/research/alpha-crowd-fatigue.md` |

### `data/alpha_features.csv` (48 rows)

| Column | Meaning |
|--------|---------|
| `team` | Canonical name |
| `travel_km`, `avg_rest_days`, `tz_shifts` | Raw travel burden computed from schedule.json |
| `s_travel`, `s_fatigue`, `s_fifa`, `s_ref`, `s_diaspora` | Scaled signals in [-1, 1] (diaspora [0, 1], zeroed for hosts) |
| `alpha_elo_offset` | `clip(Σ wᵢ·sᵢ, ±50)` — the per-team Elo offset applied in the simulation |
| `generated_at` | ISO-8601 UTC build time |

## Outputs (modeler — `src/model.py`)

### `output/results.csv` / `output/results_no_alpha.csv` (48 rows each)

| Column | Meaning |
|--------|---------|
| `team` | Canonical name |
| `p_sim` | P(reach QF) from the 20k Monte Carlo |
| `p_kalshi` | Market-implied P(reach QF) |
| `liquidity_flag` | Quote quality carried from team_probs.csv |
| `kalshi_used` | Whether the ensemble used the market price (False → P_sim-only fallback) |
| `p_final` | `0.6·p_sim + 0.4·p_kalshi` (or p_sim on fallback) |
| `rank` | Rank by p_final (top 8 = the prediction) |

`results_no_alpha.csv` is the matched same-seed baseline used for the alpha sensitivity
comparison.

### `output/top8.md`

The human-readable report: CV model comparison, full 48-team ranked table with the top 8
highlighted, decision-tree rules, top-5 model-vs-market disagreements, weather hot-takes,
and the alpha-signals section.

### `output/bracket.png`

Matplotlib bracket visualization of the most likely tournament path.

## Raw Scratch Files (`data/raw/wiki_*.json`, `wiki_draw.html`)

Intermediate Wikipedia dumps kept by bracket-engineer for auditability (draw page, group
pages A–L, knockout/final sections, third-place table). Not read by the pipeline at
runtime — safe to regenerate.
