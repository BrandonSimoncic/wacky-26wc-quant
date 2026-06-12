# Outlier Alpha Signals (WC26 Top-8, Part 2) Implementation Plan

Created: 2026-06-11
Status: VERIFIED
Approved: Yes
Iterations: 1
Worktree: No
Type: Feature

> **Status Lifecycle:** PENDING → COMPLETE → VERIFIED
> **Iterations:** Tracks implement→verify cycles (incremented by verify phase)
>
> - PENDING: Initial state, awaiting implementation
> - COMPLETE: All tasks implemented
> - VERIFIED: All checks passed
>
> **Approval Gate:** Implementation CANNOT proceed until `Approved: Yes`
> **Worktree:** User selected Yes, but the repository has no commits (git worktree
> requires a base commit), so this fell back to `No` per the spec-plan fallback rule.
> **Type:** Feature

## Summary

**Goal:** Research and integrate unconventional "alpha" signals most forecasters ignore —
FIFA politics/funding edges, referee-bias tendencies, club-season fatigue + travel/rest
burden, and diaspora crowd support — and fold the quantifiable ones into the existing
top-8 prediction pipeline so the model's top 8 diverges from consensus where evidence
justifies it.

**Architecture:** A capped per-team **Elo-offset adjustment layer** (user-selected
mechanism). Each signal is scaled to [-1, 1], weighted via `config.yaml`, summed, and
clipped to ±`cap_elo`. The offset adjusts each team's effective Elo when
`src/model.py:build_prob_cache` builds the pairwise group/knockout probability caches.
The trained GBM is untouched (no historical data exists to backtest these signals —
retraining would learn nothing real). Fully reversible via `alpha.enabled: false`.
Per user decision, hosts (USA/Mexico/Canada) stay at neutral — the diaspora signal
applies to **non-host teams only**; no host home-advantage fix.

**Known dilution (by design):** alpha flows only into `P_sim`, and
`P_final = 0.6·P_sim + 0.4·P_kalshi` — so the published impact is at most ~60% of
the offset's leverage, and the Kalshi anchor pulls results back toward market
consensus. This is intentional (the cap exists because these are weak priors); the
sensitivity report makes it visible by showing **ΔP_sim alongside ΔP_final**. Do NOT
silently raise weights/cap to compensate — weight changes are a user decision via
`config.yaml`.

**Tech Stack:** Python 3.12 / uv, pandas, existing `src/weather.py` CITY_GEO for
geo math, `squad-researcher` subagent (MCP web tools) for the web-research tasks.

## Scope

### In Scope

- New `src/alpha.py` module: travel/rest computation, research-CSV validation/merge,
  scaled-signal composite, `data/alpha_features.csv` output, CLI `python -m src.alpha build`.
- Two research deliverables (delegated to `squad-researcher`):
  `data/alpha_research_politics.csv` (FIFA politics/funding + referee bias) and
  `data/alpha_research_crowd.csv` (diaspora shares + club-season fatigue), each with a
  cited markdown research doc under `docs/research/`.
- Minimal `src/model.py` integration: load offsets, apply to effective Elo in
  `build_prob_cache` (group + KO), gated by `alpha.enabled`; `--no-alpha` CLI override.
- `config.yaml` `alpha:` section (enabled flag, per-signal weights, cap).
- Sensitivity analysis (alpha on vs off) + "Outlier Alpha Signals" section in
  `output/top8.md`; regenerated outputs; `Makefile` `alpha` target; STATUS.md entry.

### Out of Scope

- Host home-advantage fix (user explicitly chose to keep hosts neutral).
- Retraining the GBM with new features (no honest historical signal).
- Refactoring `src/model.py` to meet the 300-line rule (pre-existing; edits kept minimal).
- Any betting/trading use; authenticated data sources (read-only public data only).
- Live referee-assignment tracking during the tournament (structural tendencies only).

## Prerequisites

- Phase 1 pipeline VERIFIED (it is — see STATUS.md 2026-06-11).
- `data/schedule.json`, `data/groups.json`, `data/squads.csv` present (they are).
- `squad-researcher` agent available with MCP web tools for research tasks.

## Context for Implementer

> Written for an implementer who has never seen this codebase.

- **Project:** predicts the 8 quarterfinalists of the 2026 World Cup. `make update`
  runs the full pipeline. Entertainment only; read-only public data.
- **Patterns to follow:**
  - Feature-CSV pattern: `src/weather.py` produces `data/weather_features.csv`;
    `src/model.py:load_weather_team()` loads it *optionally* (imputes neutral on miss).
    `src/alpha.py` → `data/alpha_features.csv` must follow the same contract.
  - CLI pattern: every stage is `python -m src.<module> <verb>` with a `main()`
    function (see `src/weather.py`, `src/kalshi.py`).
  - Canonical team names: ALWAYS normalize via the alias table (`CLAUDE.md`,
    mirrored in `src/model.py:ALIAS_MAP`). Strict-join validation raises on
    unmatched WC teams (see `validate_elo_coverage`, `src/model.py:149`).
- **Key files:**
  - `src/model.py:355-429` — `build_prob_cache()`: THE integration point. Builds
    pairwise (a,b) caches from `team_features` (indexed by team, has `elo` column).
    Currently `neutral_f=1, host_flag=0` for all WC matches — leave that as-is.
  - `src/model.py:787-876` — `run()`: pipeline orchestration; add alpha loading here.
  - `src/weather.py` — `CITY_GEO` dict maps the 16 host cities → a 4-tuple
    `(lat, lon, tz_name, altitude_m)` where `tz_name` is an IANA string (e.g.,
    "America/Mexico_City"). Reuse for travel distance; derive `tz_shifts` from
    `zoneinfo.ZoneInfo(tz_name)` UTC offsets at the kickoff date. Do not
    duplicate the table.
  - `data/schedule.json` — `{"matches": [{match_num, round, group, home, away,
    kickoff_utc, venue, host_city}, ...]}`; 72 group matches have concrete teams.
  - `config.yaml` — ensemble weights + knockout params; add the `alpha:` block here.
- **Conventions:** uv only (`uv run pytest -q`), ruff format/check, type hints on
  public functions, explicit `len(x) == 0` checks for sequences, production files
  < 300 lines (hence the separate `src/alpha.py`), tests marked `@pytest.mark.unit`.
- **Size budget:** `src/alpha.py` holds travel math + composite + report builder and
  must stay under 300 lines. If Task 6's report builder pushes it over, split it into
  `src/alpha_report.py` rather than exceeding the budget.
- **Gotchas:**
  - `src/model.py` is 884 lines (pre-existing overage) — keep edits surgical.
  - `kickoff_utc` strings end in `Z`; parse with
    `datetime.fromisoformat(s.replace("Z", "+00:00"))`.
  - 12 of 16 host cities are in Mexico/Canada — Mexico City/Zapopan/Guadalupe have
    altitude already handled by weather features; do NOT double-count altitude in alpha.
  - The orchestrator delegates research/data pulls to subagents (project CLAUDE.md);
    research tasks 2-3 are executed by `squad-researcher`, validation by the implementer.
- **Domain context:** Elo H=100 is the classic full home-advantage value in this
  pipeline (`src/elo.py`). The alpha cap (±50) deliberately stays at half of that —
  these are weak priors, not measured effects. Exactly 8 of 48 teams reach the QF.

## Runtime Environment

- **Start command:** `uv run python -m src.model run` (full pipeline, ~45 s)
- **Single entrypoint:** `make update` (elo → kalshi → weather → alpha → model)
- **Health check:** exit 0 + `output/top8.md` regenerated with current timestamp
- **No long-running service.**

## Progress Tracking

**MANDATORY: Update this checklist as tasks complete. Change `[ ]` to `[x]`.**

- [x] Task 1: Travel/rest burden computation in `src/alpha.py`
- [x] Task 2: Research — FIFA politics/funding + referee bias (squad-researcher)
- [x] Task 3: Research — diaspora crowd shares + club-season fatigue (squad-researcher)
- [x] Task 4: Alpha composite → `data/alpha_features.csv` + config + Makefile
- [x] Task 5: Model integration — Elo offsets in `build_prob_cache` + `--no-alpha`
- [x] Task 6: Sensitivity analysis + top8.md alpha section + regenerated outputs

**Total Tasks:** 6 | **Completed:** 6 | **Remaining:** 0

## Implementation Tasks

### Task 1: Travel/rest burden computation (`src/alpha.py`)

**Objective:** Compute per-team group-stage travel and rest features directly from
`data/schedule.json` — no web research needed.

**Dependencies:** None

**Files:**

- Create: `src/alpha.py`
- Test: `tests/test_alpha.py`

**Key Decisions / Notes:**

- **Normalize team names first:** `schedule.json` `home`/`away` strings are raw
  (e.g., "South Africa", "Korea Republic") — pass every name through
  `src.model.ALIAS_MAP` (import `canonical` from `src.model`) before keying any
  output. Phase 1 already hit this exact bug ("South Korea" → "Korea Republic").
- For each of the 48 teams, take its 3 group fixtures sorted by `kickoff_utc`:
  - `travel_km` — sum of great-circle (haversine) distances between consecutive
    fixture cities (2 legs). Import lat/lon from `src/weather.py` CITY_GEO.
  - `avg_rest_days` — mean days between consecutive kickoffs.
  - `tz_shifts` — sum of |Δ UTC offset hours| between consecutive cities, using
    `zoneinfo.ZoneInfo(tz_name)` (tz names come from CITY_GEO's 3rd tuple element)
    evaluated at the kickoff date.
- Scaling helper `scale_signal(values: pd.Series) -> pd.Series`: z-score across the
  48 teams, clipped to [-1, 1] (shared by later tasks). Travel burden composite:
  `s_travel = -clip(z(0.6·z_km + 0.4·(-z_rest)))` — more km / less rest ⇒ negative.
- Pure functions; load schedule via a parameter so tests pass a fixture dict.

**Definition of Done:**

- [ ] All tests pass (unit)
- [ ] No diagnostics errors (ruff)
- [ ] `compute_travel_features(schedule, city_geo)` returns a 48-row DataFrame with
      columns `team, travel_km, avg_rest_days, tz_shifts` for the real schedule
- [ ] Unit test asserts the 48 output team names set-equal the canonical roster from
      `data/groups.json` (catches alias/diacritic mismatches before the strict join)
- [ ] Haversine verified against a known pair (e.g., Mexico City→Houston ≈ 1,200 km
      within ±10%) in a unit test
- [ ] `scale_signal` output is always within [-1, 1] and mean≈0 (property test or
      example tests on edge inputs: constant series → all zeros, no NaN)

**Verify:**

- `uv run pytest tests/test_alpha.py -q` — task tests pass
- `uv run python -c "from src.alpha import compute_travel_features"` — imports clean

### Task 2: Research — FIFA politics/funding + referee bias

**Objective:** Delegate to `squad-researcher` (MCP web tools): research whether FIFA
funding/political relationships and structural referee tendencies give specific WC26
teams an edge; quantify per team into [-1, 1] scores with citations.

**Dependencies:** None (parallel with Task 1/3)

**Files:**

- Create: `data/alpha_research_politics.csv` — columns:
  `team, fifa_political_edge, ref_bias_edge, rationale, sources`
- Create: `docs/research/alpha-politics-referee.md` — cited synthesis

**Key Decisions / Notes:**

- Research targets: FIFA Forward funding distribution; federation political weight
  (e.g., Infantino–Saudi relationship, CONCACAF host-nation dynamics, historical
  evidence of draw/officiating favoritism toward hosts/politically connected FAs);
  referee literature (home/host bias effect sizes, confederation-of-referee vs
  confederation-of-team interactions, card/penalty tendencies).
- **Evidence bar (user choice "Research + integrate"):** a non-zero score requires at
  least one citable source with a quantitative or strongly documented basis. Anything
  speculative is documented in the markdown but scored **0** in the CSV.
- **Expectation setting:** these two families (the user's headline examples) are the
  most likely to come back sparse or all-zero under the evidence bar. That is an
  acceptable, honest outcome — the per-signal impact report (Task 6) makes it visible
  to the user rather than hiding it.
- The markdown doc MUST contain a `## Rejected / speculative claims` section listing
  every claim considered but scored 0, with a one-line reason each (this makes the
  "documented but not wired in" half of the deliverable verifiable).
- All 48 canonical team names (normalize via CLAUDE.md table). Scores in [-1, 1];
  expect most teams ≈ 0 — sparsity is correct, not a failure.
- Agent report ≤15 lines; orchestrator validates the CSV (next bullet) rather than
  re-reading raw research.

**Definition of Done:**

- [ ] `data/alpha_research_politics.csv` has exactly 48 rows, all canonical names,
      both score columns numeric within [-1, 1], zero NaN
- [ ] Every row with a non-zero score has a non-empty `sources` field (URL(s)) AND a
      `rationale` naming the concrete mechanism (e.g., "host officiating bias,
      effect size X from study Y") — "general reputation" does not qualify
- [ ] Orchestrator spot-audits ≥3 non-zero rows against their cited URLs before
      accepting the task (anti-hallucination gate; a row that fails the audit is
      zeroed and moved to the rejected-claims section)
- [ ] `docs/research/alpha-politics-referee.md` exists, cites ≥5 distinct sources,
      explains scoring methodology, and contains a `## Rejected / speculative claims`
      section with ≥1 entry (verifiable: `grep -q "Rejected / speculative claims"`)
- [ ] Validation enforced by a unit test reading the real CSV (range/rows/names)

**Verify:**

- `uv run pytest tests/test_alpha.py -q -k research_politics` — CSV contract test passes

### Task 3: Research — diaspora crowd shares + club-season fatigue

**Objective:** Delegate to `squad-researcher`: quantify expected diaspora crowd support
per team across its actual group-stage host cities, and key-player club-season minutes
load entering June 2026.

**Dependencies:** None (parallel with Task 1/2)

**Files:**

- Create: `data/alpha_research_crowd.csv` — columns:
  `team, diaspora_share, fatigue_minutes_index, rationale, sources`
- Create: `docs/research/alpha-crowd-fatigue.md` — cited synthesis

**Key Decisions / Notes:**

- `diaspora_share` ∈ [0, 1]: expected average share of crowd support across the
  team's 3 group host cities (from `data/schedule.json`), grounded in census/ACS
  metro-area ancestry data (e.g., Colombians in NJ/Miami, Salvadoran/Mexican metro
  populations) and ticket-allocation reporting. Hosts (USA/Mexico/Canada) **must be
  scored too** (data completeness), but the composite in Task 4 zeroes them out per
  user decision.
- `fatigue_minutes_index` ∈ [-1, 1]: negative = heavy 2025-26 club minutes load for
  the core XI (use Transfermarkt/FBref minutes where available; squad lists already
  exist in `data/squads.csv` `key_squad` column). 0 = average/unknown.
- Same evidence bar as Task 2: no credible source → 0. The markdown doc MUST contain
  a `## Rejected / speculative claims` section (same contract as Task 2).

**Definition of Done:**

- [ ] `data/alpha_research_crowd.csv` has 48 rows, canonical names,
      `diaspora_share` ∈ [0, 1], `fatigue_minutes_index` ∈ [-1, 1], zero NaN
- [ ] Every row with a non-default score has a non-empty `sources` field and a
      mechanism-naming `rationale` (same bar as Task 2)
- [ ] Orchestrator spot-audits ≥3 non-default rows against their cited URLs before
      accepting the task (failing rows are zeroed + moved to rejected claims)
- [ ] `docs/research/alpha-crowd-fatigue.md` exists, cites ≥5 distinct sources,
      documents the metro-area data used per host city, and contains a
      `## Rejected / speculative claims` section
- [ ] Validation enforced by a unit test reading the real CSV (range/rows/names)

**Verify:**

- `uv run pytest tests/test_alpha.py -q -k research_crowd` — CSV contract test passes

### Task 4: Alpha composite → `data/alpha_features.csv` + config + Makefile

**Objective:** Merge computed travel features with both research CSVs into a single
per-team `alpha_elo_offset`, written to `data/alpha_features.csv`; add the `alpha:`
config block and Makefile target.

**Dependencies:** Task 1, Task 2, Task 3

**Files:**

- Modify: `src/alpha.py` (composite + CLI `python -m src.alpha build`)
- Modify: `config.yaml`, `Makefile`
- Test: `tests/test_alpha.py`

**Key Decisions / Notes:**

- `config.yaml` block:

  ```yaml
  alpha:
    enabled: true
    cap_elo: 50            # max |total offset| per team (half of Elo home adv H=100)
    weights:               # Elo points per unit of scaled [-1,1] signal
      fifa_political_edge: 10
      ref_bias_edge: 10
      fatigue: 15
      travel: 10
      diaspora: 15
  ```

- Scaled components: `s_fifa`, `s_ref`, `s_fatigue` pass through (already [-1, 1]);
  `s_travel` from Task 1; `s_diaspora = diaspora_share` for non-host teams, **0.0
  for USA/Mexico/Canada** (user decision — hosts stay neutral).
- **Diaspora is deliberately positive-only** ([0, 1], a crowd *bonus*, unlike the
  signed [-1, 1] signals): document this asymmetry in the CSV header comment and in
  the sensitivity doc, including the counterintuitive consequence that
  diaspora-heavy visitors can be nudged while the zeroed hosts are not.
- `alpha_elo_offset = clip(Σ weight_i · s_i, -cap_elo, +cap_elo)`.
- Missing research CSV(s) → warn + treat that component as 0 for all teams (mirrors
  the optional-join contract of weather/squads); missing single team impossible by
  Task 2/3 DoD but still validated (raise on <48 teams, matching strict-join style).
- Output columns: `team, travel_km, avg_rest_days, tz_shifts, s_travel, s_fatigue,
  s_fifa, s_ref, s_diaspora, alpha_elo_offset, generated_at` (ISO-8601 UTC, per
  CLAUDE.md snapshot-timestamp rule).
- Makefile: add `alpha` target (`uv run python -m src.alpha build`) and insert into
  `update` between `weather` and `model`.

**Definition of Done:**

- [ ] All tests pass; ruff clean
- [ ] `uv run python -m src.alpha build` exits 0 and writes 48-row
      `data/alpha_features.csv` with all listed columns
- [ ] Every `alpha_elo_offset` is within [-50, +50]; USA/Mexico/Canada have
      `s_diaspora == 0.0`
- [ ] With a research CSV temporarily absent (tmp_path test), build still succeeds
      with that component zeroed and a printed warning
- [ ] `make alpha` runs the build; `make update` includes the alpha stage

**Verify:**

- `uv run pytest tests/test_alpha.py -q` — all alpha tests pass
- `uv run python -m src.alpha build && uv run python -c "import pandas as pd; df = pd.read_csv('data/alpha_features.csv'); assert len(df) == 48 and df.alpha_elo_offset.abs().max() <= 50"`

### Task 5: Model integration — apply offsets in `build_prob_cache`

**Objective:** Apply `alpha_elo_offset` to each team's effective Elo when building the
pairwise probability caches, gated by config and a `--no-alpha` CLI override.

**Dependencies:** Task 4

**Files:**

- Modify: `src/model.py` (surgical: loader + `build_prob_cache` + `run()` + CLI arg)
- Test: `tests/test_model.py`

**Key Decisions / Notes:**

- `load_alpha(cfg) -> dict[str, float]`: returns `{}` when disabled or file missing
  (with warning) — never raises for absence; raises only on partial coverage
  (<48 teams in a non-empty file), matching `validate_kalshi_coverage` style.
- In `build_prob_cache`, compute `elo_eff = elo + alpha_offset.get(team, 0.0)` **once
  per team** and use it in BOTH consumption sites — they are separate code paths and
  half-wiring is the main regression risk:
  1. the GBM `elo_diff` feature row (local `elo_a`/`elo_b`, `src/model.py:388-400`)
  2. the knockout coin-flip Elo, which independently re-reads
     `team_features.loc[a, "elo"]` (`src/model.py:423-425`)
  Cleanest approach: apply the offset to the `elo` column of `team_features` itself
  (one site) rather than patching both readers. Pass offsets as a new optional
  parameter (default `None` → zero offsets) to keep existing call sites working.
- `python -m src.model run --no-alpha` forces `enabled=false` for sensitivity runs.
- `run()` prints the 5 largest |offset| teams so the effect is auditable in logs.

**Definition of Done:**

- [ ] All tests pass (existing 125 + new); ruff clean
- [ ] Unit test: a +50 offset for team A (offset for A ONLY, using a mid-strength,
      non-saturated pair — NOT a near-ceiling favorite like Spain vs a minnow, where
      the [0.01, 0.99] / knockout clips mask the change) strictly increases cached
      group `p_win` of (A, B) AND `ko_cache[(A, B)]` vs the no-offset cache
- [ ] Unit test: `alpha.enabled: false` (or `--no-alpha`) produces caches identical
      to passing no offsets
- [ ] `uv run python -m src.model run` exits 0 end-to-end with alpha applied and
      prints the top-5 offset teams

**Verify:**

- `uv run pytest tests/test_model.py -q` — model tests pass
- `uv run pytest -q` — full suite green
- `uv run python -m src.model run` — pipeline executes with alpha line in output

### Task 6: Sensitivity analysis + top8.md section + regenerated outputs

**Objective:** Quantify what the alpha layer changes (alpha on vs off), publish an
"Outlier Alpha Signals" section in `output/top8.md`, and regenerate final outputs.

**Dependencies:** Task 5

**Files:**

- Modify: `src/alpha.py` (markdown section builder `alpha_report_lines(...)` — keeps
  `src/model.py` growth minimal), `src/model.py` (call the builder in `write_top8_md`)
- Create: `docs/research/alpha-sensitivity.md`
- Modify: `STATUS.md`, `CLAUDE.md` (directory-layout entry for `alpha_features.csv`)

**Key Decisions / Notes:**

- Sensitivity procedure: run `python -m src.model run --no-alpha`, capture the ranked
  table (P_final per team); run `python -m src.model run` (alpha on); diff. Both runs
  use the same fixed seed (`run()` already seeds `random`/`numpy` with 42 at
  `src/model.py:837-838`), so every ΔP_final is attributable to alpha, not MC noise —
  state this explicitly in the doc. Write `docs/research/alpha-sensitivity.md` with:
  top-10 movers (**both ΔP_sim and ΔP_final**, so the 60/40 Kalshi dilution is
  visible), any change in top-8 membership, and per-signal offset table.
- **Per-signal impact report (required):** for each of the 5 signal families, report
  how many teams have a non-zero scaled value and the max |Elo contribution|
  (weight·s_i). If a family the user asked about (FIFA politics, referee bias) came
  back all-zero under the evidence bar, say so explicitly — in both
  `alpha-sensitivity.md` and the top8.md section.
- top8.md section contents: what each signal is + one-line evidence basis, the
  per-signal impact summary above, table of the 12 largest |alpha_elo_offset| teams
  with components, top movers vs no-alpha, explicit note that hosts get no diaspora
  edge by design, link to the research docs.
- Final state: `output/top8.md` + `output/bracket.png` regenerated WITH alpha enabled.

**Definition of Done:**

- [ ] Full suite passes; ruff clean
- [ ] `output/top8.md` contains an "Outlier Alpha Signals" section with the offsets
      table, the per-signal impact summary (non-zero team count + max |Elo
      contribution| per family), and top-movers-vs-baseline table
- [ ] `docs/research/alpha-sensitivity.md` records both runs' top-8 lists, ΔP_sim AND
      ΔP_final per mover (dilution visible), the per-signal impact summary, the
      diaspora positive-only note, and notes the shared seed (42) for both runs
- [ ] `make update` exits 0 end-to-end (elo → kalshi → weather → alpha → model)
- [ ] STATUS.md has a dated entry; CLAUDE.md directory layout lists the new files

**Verify:**

- `make update` — exit 0, outputs regenerated
- `grep -q "Outlier Alpha Signals" output/top8.md`
- `uv run pytest -q` — full suite green

## Testing Strategy

- **Unit tests:** haversine/travel/rest math on fixture schedules; `scale_signal`
  bounds and degenerate inputs; composite capping; host-diaspora zeroing; missing-CSV
  fallback; offset direction in `build_prob_cache`; enabled/disabled equivalence.
- **Contract tests on real data:** research CSVs (48 rows, canonical names, ranges,
  sources present for non-zero scores) — these double as the research-task acceptance
  gate.
- **Integration/manual:** `make update` end-to-end; eyeball top8.md alpha section;
  confirm top-8 deltas in sensitivity doc are explainable by the offsets.

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
| ---- | ---------- | ------ | ---------- |
| Research produces confident-sounding but unsourced scores (hallucinated alpha) | Med | High | CSV contract: non-zero score ⇒ non-empty `sources` + mechanism-naming `rationale`; orchestrator spot-audits ≥3 non-zero rows per research CSV against cited URLs (failures zeroed); speculative claims scored 0 and documented in markdown only; contract unit tests read the real CSVs |
| Alpha impact diluted to ≤60% by the Kalshi blend; user concludes it "did nothing" | High | Med | Documented in Architecture; sensitivity reports ΔP_sim alongside ΔP_final; weights/cap changes are a config-level user decision, never silently raised |
| Alpha offsets swamp the real model (overfit to narrative) | Med | High | Hard cap ±50 Elo (half of H=100) enforced in code + asserted in tests; per-signal weights ≤15; sensitivity doc makes total impact visible |
| squad-researcher can't find quantitative bases (esp. referee/funding) | Med | Med | Expected outcome is sparse: scores default to 0; pipeline works with all-zero columns (explicit test); the research doc still has value as documentation |
| Double-counting with existing features (altitude/heat already in weather) | Low | Med | Alpha excludes altitude/heat entirely; travel uses only distance/rest/tz; documented in Context for Implementer |
| `src/model.py` regression (884-line file, surgical edits) | Low | High | New optional parameter defaults preserve all existing call sites; enabled=false equivalence test proves bit-identical caches; full 125-test suite must stay green |
| Concurrent STATUS.md appends from parallel research agents | Med | Low | Agents write `STATUS-<agentname>.md` on conflict per project convention; orchestrator merges |

## Goal Verification

### Truths (what must be TRUE for the goal to be achieved)

- The pipeline incorporates FIFA-politics, referee-bias, fatigue/travel, and diaspora
  signals into P(reach QF), each traceable to a cited source or a deterministic
  computation from the schedule.
- Running with `--no-alpha` reproduces the Part-1 baseline behavior (signals are
  cleanly separable and reversible).
- A reader of `output/top8.md` can see exactly which teams the outlier signals helped
  or hurt, by how much (ΔP_final), and why (per-signal components).
- No signal value exists without provenance: every non-zero researched score has a
  source; computed scores derive from `schedule.json`.
- Hosts (USA/Mexico/Canada) receive no diaspora/home edge (user decision).

### Artifacts (what must EXIST to support those truths)

- `src/alpha.py` — travel computation + composite + report builder (real logic, not stubs)
- `data/alpha_research_politics.csv`, `data/alpha_research_crowd.csv` — 48-row cited scores
- `docs/research/alpha-politics-referee.md`, `docs/research/alpha-crowd-fatigue.md`,
  `docs/research/alpha-sensitivity.md` — cited research + sensitivity record
- `data/alpha_features.csv` — 48-row composite with `alpha_elo_offset`
- `config.yaml` `alpha:` block; `Makefile` `alpha` target wired into `update`
- `tests/test_alpha.py` + extended `tests/test_model.py`

### Key Links (critical connections that must be WIRED)

- `src/alpha.py build` reads `schedule.json` + both research CSVs → writes
  `data/alpha_features.csv`
- `src/model.py:run()` → `load_alpha(cfg)` → `build_prob_cache(..., alpha_offsets)`
  → effective Elo shifts both `group_cache` and `ko_cache`
- `config.yaml alpha.enabled` / `--no-alpha` → offsets become `{}` → caches identical
  to baseline
- `write_top8_md` → `alpha_report_lines(...)` → "Outlier Alpha Signals" section
- `make update` → `alpha` target between `weather` and `model`

## Open Questions

- Exact per-signal weights (10/10/15/10/15) are starting values — tunable in
  `config.yaml` without code changes; sensitivity doc will show their leverage.

### Deferred Ideas

- Host home-advantage fix (`neutral_f`/`host_flag` for USA/Mexico/Canada matches) —
  user chose to keep hosts neutral; revisit if the office pool allows mid-tournament
  updates.
- Live referee-assignment feature once FIFA publishes match officials (during
  tournament): per-match offset instead of structural prior.
- Penalty-shootout skill prior (GK records, historical shootout win rates) for the
  knockout coin-flip — natural Part 3 candidate.
- Manager tournament-experience score.
