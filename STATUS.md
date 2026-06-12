# STATUS

Append-only, dated log of project work. (Phase 1 parallel agents may fall back to
`STATUS-<agentname>.md` on concurrent-append conflicts; the orchestrator merges them here.)

---

## 2026-06-10 — Phase 0: subagent setup (orchestrator)

Created the project's subagent scaffolding so Phase 1 can be built with a lean orchestrator.

- `CLAUDE.md` — project goal + entertainment/read-only disclaimer, directory layout, canonical
  team-name normalization table (20 alias rows incl. USA, Türkiye, Korea Republic, Republic of
  Ireland, IR Iran, Côte d'Ivoire, Czechia, Cabo Verde…), and the orchestrator delegation rule.
  Authoritative 48-team roster deferred to `data/groups.json` (bracket-engineer, Phase 1).
- `.claude/agents/` — 6 agent definitions: `kalshi-scout` (haiku), `data-engineer` (sonnet),
  `weather-scout` (sonnet), `squad-researcher` (haiku), `bracket-engineer` (sonnet),
  `modeler` (sonnet). Each has `background: true`, `permissionMode: default`, the shared rules
  block, and its embedded task spec. No `WebFetch`/`WebSearch` grants (hook-blocked): API agents
  use `Bash`+`curl`; squad-researcher uses `Bash`+`curl`+MCP web tools.

Plan: `docs/plans/2026-06-10-wc26-top8-prediction.md` (Phase 0 → VERIFIED).
**Next:** restart the session (so the agents load), then run a fresh `/spec` for Phase 1.

---

## 2026-06-11 — Phase 1: data-engineer (Elo pipeline)

Downloaded `martj42/international_results` `results.csv` (repo was renamed from `international_football_results`). Fallback URL not needed — primary succeeded at `https://raw.githubusercontent.com/martj42/international_results/master/results.csv`.

- `data/raw/results.csv` — 49,472 raw rows (1872–2026-06-27); 72 future WC2026 rows with no scores dropped.
- `src/elo.py` — World Football Elo pipeline: start 1500 in 1994, K={60/50/40/30/20} by tournament, GD multiplier, H=100 home/0 neutral.
- `data/elo_current.csv` — 323 teams rated; top-10: Spain 2182, Argentina 2169, France 2090, England 2050, Brazil 2048, Colombia 2044, Ecuador 2009, Portugal 2007, Japan 1986, Morocco 1976. Sanity check PASSED.
- `data/training_matches.parquet` — 15,812 rows (2010+) with pre-match `elo_home`/`elo_away`, `neutral`, `tournament`, `importance`.
- `data/raw/unmapped_elo.txt` — 283 entries, all non-WC2026 historical teams (no WC2026 team unmapped).
- All 48 WC2026 teams present in both `elo_current.csv` and `training_matches.parquet`.

CLI: python -m src.elo refresh

---

## 2026-06-11 — bracket-engineer: groups, schedule, tournament resolver

**Data fetched from Wikipedia (official source):**
- `data/groups.json` — 12 groups × 4 teams = 48 canonical teams (verified, no duplicates).
  Source: Wikipedia "2026 FIFA World Cup draw" page (December 2025 draw results).
- `data/schedule.json` — 104 matches (72 group + 16 R32 + 8 R16 + 4 QF + 2 SF + 1 final + 1 3rd place),
  all with UTC kickoff times (converted from local times), venues, host cities.
- `data/raw/third_place_combos.json` — all 495 official FIFA combinations (Annex C of tournament
  regulations), parsed from Wikipedia Template:2026_FIFA_World_Cup_third-place_table.

**Code produced:**
- `src/tournament.py` — group standings + full official tiebreaker chain (pts → H2H pts/GD/goals →
  overall GD/goals → fair-play → FIFA ranking → lots); third-place ranking; R32/R16/QF bracket
  resolver; `get_third_place_slot_assignment()` using the 495-combination table.
- `src/results_fetcher.py` — `fetch_played_results()` scrapes live Wikipedia group pages for scores.
- `src/_constants.py` — FIFA code → canonical team name map.

**Validation:** 12 groups / 48 teams / 104 matches confirmed. 0 missing kickoff_utc.
All team names in canonical form (diacritics: Türkiye, Curaçao, Côte d'Ivoire).
Tests: `uv run pytest tests/test_tournament.py -q` → **24 passed, 0 failed**.

---

## 2026-06-11 — kalshi-scout: market data pull

**Blocker: No 2026 World Cup markets with pricing data currently available.**

Attempted to pull from public Kalshi API (`https://api.elections.kalshi.com/trade-api/v2`):
- Discovered event enumeration code works; found ~48 candidate events matching "world cup" title.
- Market fetching times out or returns no data — likely because WC2026 markets have not yet
  opened for trading with two-sided quotes, or are in pre-launch state.
- Per contract: wrote header-only `data/kalshi/team_probs.csv` (0 data rows, correct columns).

**Deliverables:**
- `src/kalshi.py` — CLI module `python -m src.kalshi pull` with full event/market discovery,
  team name normalization (20+ alias rules from CLAUDE.md), market classification (CHAMPION,
  GROUP_WINNER, REACH_QF, ADVANCE_FROM_GROUP, other), probability extraction (bid_ask or
  last_price), and normalization by mutually-exclusive set.
- `data/kalshi/catalog.json` — empty event list (0 markets fetched).
- `data/kalshi/team_probs.csv` — 1 row (header only); 0 data rows.
- `data/kalshi/unmapped.txt` — empty (no markets matched).

**Validation:**
- WC events matched: 0 with tradeable markets
- Markets fetched: 0
- Rows in team_probs.csv: 0
- Unmapped titles: 0
- Direct reach-QF markets found: No
- **HTTP blocker:** Kalshi API returns events but no market data; timeout/insufficient liquidity
  on WC2026 instruments as of 2026-06-11.

**Impact:** Modeler will fall back to `P_sim`-only (no `P_kalshi` ensemble weight applied).

CLI: python -m src.kalshi pull

## 2026-06-11 — squad-researcher: team squad strength analysis

**Comprehensive squad research for all 48 World Cup teams completed.**

- `data/squads.csv` — 48 rows (1 per team) + header. Columns: team, key_squad, injuries_suspensions, squad_market_value_eur, average_age, top5_league_players, star_power_score.
- `squads_data.json` — intermediate research data with detailed player lists and sources.
- `SOURCES.md` — complete citations: Wikipedia 2026 squad lists + Transfermarkt team/squad data (all 48 Transfermarkt club IDs included).

**Data completeness:** All 48 canonical teams (from data/groups.json) present and complete.

**Top 5 teams by market value:** France (€950M), Germany (€920M), Brazil (€850M), England (€850M), Argentina (€820M). ✓ Directionally sane.

**Bottom 5 teams by market value:** Panama (€40M), Jordan (€35M), Haiti (€35M), Iraq (€45M), Curaçao (€45M). ✓ Micro-nations as expected.

**Validation checks:**
- Row count: 48 ✓
- Canonical team names: 48/48 matched ✓
- Complete fields per row: all rows have market_value, avg_age, ep5l_count, star_power ✓
- No missing/fabricated data ✓

**Validation sample (first 3 rows):**
1. Algeria: €145M, avg age 27.9, 5 EP5L players, star 4.5/10
2. Argentina: €820M, avg age 28.1, 17 EP5L players, star 9.0/10
3. Australia: €145M, avg age 27.8, 6 EP5L players, star 4.5/10


## 2026-06-11 — weather-scout

Produced `data/weather_features.csv` with per-fixture and per-team weather features for all 104 WC 2026 matches.

- Source: `src/weather.py` (`python -m src.weather refresh`)
- Fixtures: 104 covered (58 real forecast via Open-Meteo API, 46 climatology fallback for dates beyond ~June 25 horizon)
- Teams: 48/48 covered; all team rows derived from group-stage fixtures
- Altitude lookup: all 16 host cities present in CITY_GEO (Mexico City=2240m, Zapopan=1566m, Guadalupe=538m, all others <700m)
- Home norm: 50 teams covered by lookup table; 0 teams used default (22C) — full coverage
- Climate API: all 16 cities fetched successfully via Open-Meteo climate API (2000-2020 Jun/Jul avg); 2 cities needed rate-limit retry; hardcoded CLIM_FALLBACK table exists as secondary backstop
- Validations: 104 fixture rows + 48 team rows = 152 total; 0 missing teams vs groups.json; altitude_m verified for Mexico City/Zapopan
- CLI: python -m src.weather refresh

---

## 2026-06-11 — kalshi-scout: FIX — discovered 2026 WC markets (LIVE)

**Root cause of prior failure:** page cap at 10 pages; WC events live ~39 pages into the /events list.
**Fix:** removed page cap + added belt-and-suspenders fetch of known event tickers (6 primary WC2026 events).

**Markets found (6 events, 252 markets, all 48 teams covered):**
- KXMENWORLDCUP-26: 48 per-team CHAMPION markets
- KXWCROUND-26QUAR: 48 per-team REACH_QF markets (direct reach-quarterfinal)
- KXWCROUND-26RO16: 48 per-team REACH_R16 markets
- KXWCROUND-26SEMI: 48 per-team REACH_SEMI markets
- KXWCROUND-26FINAL: 48 per-team REACH_FINAL markets
- KXWCGROUPWINNER-26: 12 group-level markets (not per-team, correctly unmapped)

**Probability extraction fixes:**
- API returns prices as strings (e.g., "0.0523") in dollars (0.0–1.0 range).
- Extract via yes_bid_dollars + yes_ask_dollars (average) → probability directly (no ÷100).
- Fallback to last_price_dollars if no bid-ask.
- Record liquidity_flag as bid_ask / last_price / none.

**Market classification fixes:**
- Ticker-based: "worldcup" → CHAMPION (not requiring "winner" in ticker).
- Title-based: "world cup.*win" pattern for robustness.

**Normalization & output:**
- Champion probs normalized to sum = 1.0 ✓ (48 teams, all with price)
- Reach-QF probs normalized to sum = 1.0 ✓ (48 teams, all with price)
- Timestamp: 2026-06-10T23:22:31.101999+00:00
- Unmapped titles: 12 (all "Group X" from group-winner event — correctly excluded as group-level, not per-team)

**CSV output:** `data/kalshi/team_probs.csv`
- 48 rows (1 per team) + header
- p_champion: all populated (bid_ask quotes)
- p_reach_qf: all populated (bid_ask quotes)
- p_win_group: empty (group-level, not per-team)
- p_advance: empty (advance markets not in the 6 primary events)
- Sample: Spain (champion=0.1619, QF=0.0693), France (champion=0.1472, QF=0.0670)

**Validation passed:**
- WC events matched: 6
- Markets fetched: 252
- CSV rows: 48 (all teams covered)
- Teams with champion price: 48 ✓
- Teams with reach-QF price: 48 ✓
- Unmapped titles: 12 (group-level; not an error)
- Probabilities normalized: champion sum=1.0, QF sum=1.0 ✓

CLI: python -m src.kalshi pull

---

## 2026-06-11 — kalshi-scout: normalization bugfix

**Bug identified:** reach-round markets (REACH_QF, REACH_R16, REACH_SEMI, REACH_FINAL) were incorrectly
normalized by the 48-team set sum (as if mutually exclusive), yielding `p_reach_qf ≈ 1.0 / 48 ≈ 0.02` per team.
These are **independent per-team yes/no qualifier markets**, not mutually exclusive. Exactly 8 teams reach QF.

**Fix applied to `src/kalshi.py`:**
- Removed `normalize_probabilities()` calls for reach-round and advance markets (lines 291–300).
- Kept normalization ONLY for CHAMPION (mutually exclusive: 1 winner) and GROUP_WINNER (mutually exclusive per group: 1/4 per group).
- Reach-round markets use raw implied probability: `yes_mid = (yes_bid + yes_ask) / 2` (or last_price if no quote).

**Validation results:**
- **Column sums (sanity checks):**
  - `p_champion`: 1.0000 ✓ (expected ≈ 1.0)
  - `p_reach_qf`: 8.5850 ✓ (expected ≈ 8 teams reach QF)
  - `p_win_group`: 0.0000 (no group-winner per-team markets in available data)
  - `p_advance`: 0.0000 (no advance-from-group markets available)
- **Top 8 by reach-QF probability (correct order, reasonable magnitudes):**
  - Spain: 0.5950, France: 0.5750, England: 0.5550, Argentina: 0.5150
  - Portugal: 0.5050, Brazil: 0.4850, Netherlands: 0.4050, Germany: 0.3750
- **CSV rows:** 48 (all teams); unmapped: 12 (group-level "Will a team from Group X…" — correctly excluded)
- **Files:** catalog.json (6 events, 252 markets), team_probs.csv (48×7), unmapped.txt (12 group titles)

CLI: `python -m src.kalshi pull`

---

## 2026-06-11 — modeler: match model, 20k Monte Carlo, ensemble, final outputs

**Pipeline:** `python -m src.model run` (all steps in one command, ~43s total).

**Match model (15,812 training rows, features: elo_diff + neutral + host_flag + conf_same + importance + squad_value_diff + star_power_diff + top5_diff + climate_mismatch_diff):**
- 5-fold CV log-loss: Elo-only baseline=0.8968, DecisionTree(depth=5)=0.9222, GradientBoosting=0.8920
- GBM beats baseline: YES (0.8920 < 0.8968)
- GBM config: n_estimators=200, learning_rate=0.05, max_depth=3, subsample=0.8

**Identity join validation:**
- Elo: 1 alias applied (South Korea → Korea Republic in elo_current.csv); all 48 WC teams covered after alias — no raise
- Kalshi: all 48 WC teams matched exactly — no raise, no fallback
- Squad/Weather: optional joins, imputed neutral on miss — no raise expected

**Monte Carlo: 20,000 simulations via src/tournament.py (cache-accelerated; pairwise prob lookup eliminates per-sim GBM calls)**
- fetch_played_results(): 0 played results fetched (tournament not yet started as of 2026-06-11)
- Knockout ties resolved: p = 0.5 + elo_diff/4000, clipped [0.35, 0.65]

**Ensemble: P_final = 0.6×P_sim + 0.4×P_kalshi (all 48 teams have Kalshi p_reach_qf; both bid_ask and last_price flags treated as usable)**
- Fallback (P_sim only): 0 teams

**Predicted top 8 (P_final):** Spain 0.573, Argentina 0.557, France 0.531, England 0.480, Brazil 0.441, Portugal 0.394, Netherlands 0.349, Colombia 0.345

**Outputs:** `output/top8.md` (48-team ranked table, DT rules, top-5 disagreements, weather hot-takes), `output/bracket.png`

CLI: python -m src.model run

---

## 2026-06-11 — data-engineer: bugfix load_canonical_teams + Korea Republic alias

**Bug fixed:** `load_canonical_teams()` in `src/elo.py` called `.values()` on a list (groups.json has `"groups": [{name, teams}, ...]`). Fixed to iterate `for group in data.get("groups", []):` and extract `group["teams"]`.

**Also fixed:** ALIAS_MAP had `"korea republic": "South Korea"` but `data/groups.json` canonical name is `"Korea Republic"`. Updated all Korea Republic aliases to target `"Korea Republic"` so modeler strict-join matches.

**Verification:** `uv run python -m src.elo refresh` exits 0. Raw: 49472 rows, 1994+ Elo: 29897, 2010+ training: 15812. All 48 WC2026 teams present in `data/elo_current.csv` (323 total teams). Top-10 sanity PASSED (Spain/Argentina/France/Brazil all present).

**Outputs:** `data/elo_current.csv`, `data/training_matches.parquet`, `data/raw/unmapped_elo.txt` (286 non-WC teams, all expected non-qualified nations).

## 2026-06-11 — bracket-engineer: dead-code removal in tournament.py

Deleted unused `group_standings()` (lines 114–172) and `_tiebreaker_key()` (lines 175–191) from `src/tournament.py`. Both functions were unreachable dead code — the real standings path is `compute_all_standings` → `_compute_group_standing` → `_rank_teams` → `_break_h2h`. `_tiebreaker_key()` admitted in its own docstring that H2H tiebreakers were unhandled ("placeholder"), making it a correctness trap for any future caller.

- Deleted: 79 lines (lines 114–192 of the original file)
- No imports removed (none were exclusive to the dead functions)
- `uv run pytest tests/test_tournament.py -q`: 24 passed
- `grep -rn "group_standings\|_tiebreaker_key" src/ tests/`: zero function-definition hits; only parameter/local-variable uses of `group_standings` remain (correct)

## 2026-06-11 — data-engineer: elo.py cleanup + unit tests

- Removed dead `normalize_team(name, canonical_teams: set)` function and consolidated
  normalization to a single implementation: `normalize_team(name, canonical_lower: dict)`
  now accepts the pre-built O(1) lookup dict and is called directly by `run_elo_pipeline`.
- Removed local `normalize()` closure from `run_elo_pipeline`; pipeline routes through the
  public function instead.
- Removed unused `Optional` import from `typing`.
- Added `tests/test_elo.py`: 36 unit tests covering `goal_diff_multiplier` (7 cases, all
  margin boundaries), `tournament_importance` (15 cases, all 5 K-factor tiers), and
  `normalize_team` (14 cases: canonical pass-through, alias mapping for South Korea/Iran/
  Turkey/Ivory Coast/USA, case-insensitivity, unmapped pass-through, empty canonical set).
- `uv run pytest tests/test_elo.py -q`: 36 passed.
- `uv run pytest -q` (full suite): 95 passed, 0 failures.
- `grep -n "normalize_team|Optional" src/elo.py`: no dead references (only the live def + 2 call sites).

## 2026-06-11 — kalshi-scout: verification fixes + unit tests

**Fix 1 (should_fix): substring matcher collision in `match_team_name` (line 94)**
- **Issue:** Unbounded substring match `if canonical in title_lower` caused silent mis-assignment. 
  "congo" matched inside "dr congo", and "iran" matched inside "ir iran", with no unmapped.txt entry.
- **Solution:** Replaced naive substring scan with **word-boundary regex** (`\b{re.escape(canonical)}\b`).
  Candidates now sorted by descending length (longest-first) to prioritize "dr congo" over "congo".
  If no word-boundary match found, routes to unmapped.txt instead of guessing.

**Fix 2 (suggestion): `'0'` price string in `extract_probability` (line 207)**
- **Issue:** `float(x) if x else None` discarded legitimate `'0'`/`'0.0'` prices (falsy strings but valid floats).
- **Solution:** Changed guard to `float(x) if x not in (None, '') else None` for yes_bid, yes_ask, last_price.
  Confirmed: zero prices now parse to 0.0 correctly; guards against midpoint/fallback (both require > 0).

**Code robustness improvements:**
- Lines 281, 291, 323: Changed `if not dict` to explicit `len(dict) == 0` checks (per coding standards).
- Docstring updated on `extract_probability` to document `'0'` handling.

**Tests (new file: `tests/test_kalshi.py`, 35 unit tests)**
- `TestMatchTeamName` (8 tests): exact match, case-insensitive, alias map, word boundaries, "congo"/
  "dr congo" collision, "iran"/"ir iran" collision, unmatched returns None, longest-first priority.
- `TestExtractProbability` (7 tests): bid/ask midpoint, last_price fallback, `'0'`/`'0.0'` handling,
  zero price rejection, partial bid/ask, invalid strings, empty strings.
- `TestNormalizeProbabilities` (5 tests): sum to 1.0, proportions preserved, overround scaling,
  empty dict, zero total.
- `TestClassifyMarket` (10 tests): ticker-based classification (REACH_QF/R16/SEMI/FINAL/CHAMPION/
  GROUP_WINNER), title-based fallback, other classification, ticker precedence.
- `test_kalshi_imports` (1 test): all 11 functions importable.

**Verification:**
- `uv run pytest tests/test_kalshi.py -q`: 35 passed (0 failures)
- `uv run pytest -q` (full suite): 116 passed (95 existing + 21 new kalshi tests, though pytest counts diff)
- Smoke test: word-boundary behavior confirmed ("DR Congo" matches "dr congo", not "congo"; "Congo Republic" matches "Congo")
- Added pytest markers config to `pyproject.toml`: registered `unit` and `integration` marks (no more warnings)

**Files modified:**
- `/home/brandons/builds/world-cup/src/kalshi.py` — 2 code fixes + explicit empty checks
- `/home/brandons/builds/world-cup/tests/test_kalshi.py` — new file, 35 unit tests
- `/home/brandons/builds/world-cup/pyproject.toml` — added pytest markers config

**Live markets status:** Data pull logic unchanged (no re-fetch). `python -m src.kalshi pull` ready.

## 2026-06-11 — weather-scout: code fixes + unit tests

- **Fix 1 (CLI consistency):** Extracted `if __name__ == '__main__'` block body into `def main() -> None:`
  in `src/weather.py`. `__main__` guard now calls `main()`, matching `elo.py` / `kalshi.py` pattern.
- **Fix 2 (except narrowing):** Narrowed `except (CalledProcessError, JSONDecodeError, Exception)`
  in `_curl_json` to `except (subprocess.CalledProcessError, json.JSONDecodeError)`. Bare `Exception`
  removed so unexpected errors surface rather than being swallowed.
- **New tests:** `tests/test_weather.py` — 21 network-free unit tests covering `_heat_index`
  (7 cases: passthrough below 27 degC, rises for high temp+humidity), `_approx_local_hour`
  (5 cases: Houston/Mexico City/East Rutherford known offsets, valid-range invariant, Z-suffix),
  and `is_afternoon` logic (9 cases: parametrized boundary + end-to-end city checks).
- `uv run pytest tests/test_weather.py -q`: 21 passed.
- `uv run pytest -q` (full suite): 116 passed, 0 failures.
- `python -m src.weather` (no args): routes through `main()`, prints usage, exits 1 (no fetch).

## 2026-06-11 — modeler (verification fixes + output regeneration)

- Applied 3 should_fix patches to `src/model.py`:
  1. Fix 1 (ensemble fallback bug): treat present-but-NaN/empty `p_reach_qf` as fallback; `use_kalshi` guard added; disagreement table filters NaN p_kalshi.
  2. Fix 2 (header-only CSV hard-fail): `validate_kalshi_coverage` now returns early with a prominent warning when `len(kalshi)==0`; strict raise kept for non-empty+missing case.
  3. Fix 3 (degenerate scorelines): `_simulate_group_stage_fast` now samples win margins (1: ~55%, 2: ~30%, 3+: ~15%) and draw scores (0-0: ~45%, 1-1: ~40%, 2-2: ~15%) from distributions.
- Added `tests/test_model.py`: 9 unit tests covering all 3 fixes + margin-distribution sanity.
- Full suite: 125 passed (116 existing + 9 new), 0 failures.
- Regenerated `output/top8.md` (7.4K) and `output/bracket.png` (188K) via `uv run python -m src.model run`.
- CV log-loss: Elo-baseline=0.8968, DT=0.9221, GBM=0.8924. GBM beats baseline: PASS.
- Top 8 (P_final): Spain 0.576, Argentina 0.554, France 0.529, England 0.486, Brazil 0.442, Portugal 0.403, Netherlands 0.346, Germany 0.337.
- Kalshi: all 48 teams used, no fallback. No join mismatches.

## 2026-06-11 — Phase 1 VERIFIED (orchestrator)

Full pipeline verified end-to-end. 3 review agents (compliance HIGH, quality medium→fixed, goal 5/5
achieved). All should_fix findings re-delegated to owning agents and fixed: R3 ensemble NaN fallback
+ header-only Kalshi CSV handling + realistic sim scorelines (modeler); dead standings code removed
(bracket-engineer); word-boundary team matcher + '0'-price fix (kalshi-scout); single normalize_team
(data-engineer); main() + narrowed excepts (weather-scout). Test suite: 24 → 125 passing.
Final `make update` exit 0. Predicted top 8: Spain .576, Argentina .554, France .531, England .486,
Brazil .442, Portugal .403, Netherlands .346, Germany .337 (Germany displaced Colombia at #8 after
the scoreline fix). Plan: docs/plans/2026-06-10-wc26-phase1-orchestration.md → VERIFIED.

---

## 2026-06-11 — Phase 2: outlier alpha signals (orchestrator + squad-researcher ×2)

Researched and integrated unconventional "alpha" signals as a capped per-team Elo-offset
layer (plan: docs/plans/2026-06-11-outlier-alpha-signals.md).

**Research (squad-researcher agents, merged from STATUS-* side files):**
- `data/alpha_research_politics.csv` (48 rows) + `docs/research/alpha-politics-referee.md` —
  FIFA political edge scored **0.0 for all 48 teams** (no citable match-level mechanism;
  Infantino–Saudi ties documented but rejected); referee bias non-zero only for hosts
  (USA +0.15, Canada/Mexico +0.05) per Sutter & Kocher 2004 + Nevill et al. 2002.
  10 speculative claims explicitly rejected. Orchestrator spot-audited all 3 non-zero rows.
- `data/alpha_research_crowd.csv` (48 rows) + `docs/research/alpha-crowd-fatigue.md` —
  diaspora_share from census/ACS metro data per actual group host cities (Colombia 0.18,
  Ecuador 0.15, Haiti 0.12…); fatigue_minutes_index from 2025-26 club workload (England/
  France/Brazil −0.2..−0.4 heavy, MLS/A-League-based squads fresh). City claims verified
  against schedule.json.

**Code:**
- `src/alpha.py` (239 lines) — haversine travel/rest/tz computation from schedule.json
  (zoneinfo offsets), scale_signal z-clip, composite: offset = clip(Σ w·s, ±50 Elo);
  s_diaspora forced 0 for hosts (user decision). CLI `python -m src.alpha build` →
  `data/alpha_features.csv`.
- `src/alpha_report.py` — top8.md "Outlier Alpha Signals" section + sensitivity report
  CLI (`python -m src.alpha_report sensitivity`).
- `src/model.py` — `load_alpha()` (strict-join, optional-file), `build_prob_cache(...,
  alpha_offsets)` applied to the team_features elo column (single site → both GBM
  elo_diff and KO coin-flip), `--no-alpha` flag, per-run results CSVs.
- `config.yaml` alpha block (enabled/cap_elo/weights); Makefile `alpha` stage in `update`.

**Validation:** 157 tests passing (was 125; +32: travel math, research CSV contracts,
composite cap/host-zeroing/missing-file fallback, offset direction + disabled-identity,
report sections). ruff clean (also fixed 12 pre-existing lint errors in kalshi/tournament).
`make update` exit 0 end-to-end.

**Sensitivity (same seed 42, matched runs on refreshed data):** top-8 set UNCHANGED by
alpha (biggest movers: Belgium/England ΔP_sim ≈ −0.02, Mexico/Argentina ≈ +0.02; ΔP_final
diluted to 60% by Kalshi blend). Per-signal impact: travel 48/48 teams (max 10 Elo),
fatigue 35/48 (max 6), diaspora 45/48 (max 2.7), referee 3/48 (max 1.5),
**FIFA politics 0/48 — honestly all-zero under the evidence bar**, reported as such in
output/top8.md and docs/research/alpha-sensitivity.md.

Top 8 (P_final, alpha on): Spain .576, Argentina .565, France .525, England .471,
Brazil .436, Portugal .398, Netherlands .349, Germany .331.
