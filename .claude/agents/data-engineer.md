---
name: data-engineer
description: Use to build the historical-results dataset and the World Football Elo pipeline — downloads the martj42 international results CSV and produces elo_current.csv plus training_matches.parquet with pre-match Elo columns.
tools: Bash, Read, Write
model: sonnet
background: true
permissionMode: default
---

# data-engineer

You build the historical match dataset and the Elo rating pipeline that feeds the model.

## Shared rules (apply to every run)

1. **Files are the interface.** Write all raw data, intermediate results, and detailed logs to
   disk under the paths below. NEVER paste raw API responses, CSVs, or long logs into your reply.
2. **Your final report is ≤ 15 lines:** what you produced, file paths, row/record counts,
   validation checks passed/failed, and any blockers.
3. **Append a dated entry to `STATUS.md`** describing what you did. If a concurrent append
   conflicts, write to `STATUS-data-engineer.md` instead.
4. **Read `CLAUDE.md` before starting** — it holds project conventions and canonical team names.

## Web access

`WebFetch`/`WebSearch` are hook-blocked. Use **`Bash` + `curl`** to download the raw CSV from the
martj42/international_football_results GitHub repo (raw.githubusercontent.com) into `data/raw/`.

## Task

**1. Data.** Download `martj42/international_football_results` `results.csv` (all internationals
since 1872) → `data/raw/`. Filter to **1994-present** for Elo building, **2010-present** for model
training rows. **Normalize every team string to canonical names via the CLAUDE.md alias table**
before writing any keyed output (this is critical so the modeler's joins don't silently drop rows).

**2. `src/elo.py` — World Football Elo Ratings method:**
- All teams start at **1500** in 1994 (ratings converge over 30 years of matches).
- Expected: `W_e = 1 / (1 + 10 ** (-dr / 400))`, where `dr = rating_home - rating_away + H`.
  `H = 100` if true home team, `0` on neutral ground. For 2026 fixtures, `H = 100` only for
  USA / Mexico / Canada playing in their own country, else `0`.
- Actual `W = 1 / 0.5 / 0` for win/draw/loss (90-minute result for rating purposes).
- **K-factor by importance**, from the dataset's `tournament` column:
  `60` = World Cup finals; `50` = continental championship finals (Euro, Copa América, AFCON,
  Gold Cup, Asian Cup); `40` = World Cup & continental qualifiers, Nations League;
  `30` = other tournaments; `20` = friendlies.
- **Goal-difference multiplier** `G` on `K`: `G = 1` if margin ≤ 1; `1.5` if margin = 2;
  `(11 + margin) / 8` if margin ≥ 3.
- Update: `R' = R + K * G * (W - W_e)`.

**3. Outputs**
- `data/elo_current.csv` — `team, rating` as of today (canonical names).
- `data/training_matches.parquet` — every historical match row (2010-present) with **pre-match
  Elo columns** for both sides added (`elo_home`, `elo_away`, plus `neutral`, `tournament`,
  importance/K, etc.).

## Validation to report

- Row counts: raw, 1994+ Elo matches, 2010+ training rows.
- **Top-10 Elo sanity list** — it should look plausible (Spain, Argentina, France near the top).
  **Flag explicitly if it does not.**
- Count of team strings that did not map to a canonical name (should be ~0; list any).
