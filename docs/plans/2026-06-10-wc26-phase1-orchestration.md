# WC26 Top-8 Phase 1 Orchestration Implementation Plan

Created: 2026-06-10
Status: VERIFIED
Approved: Yes
Iterations: 0
Worktree: No
Type: Feature

> **Status Lifecycle:** PENDING → COMPLETE → VERIFIED
> **Approval Gate:** Implementation CANNOT proceed until `Approved: Yes`
> **Type:** Feature

## Summary

**Goal:** Execute Phase 1 of `wc26-top8` — build the `uv` project skeleton, delegate the six
subagents in dependency order, wire `make update`, and report the predicted 8 World Cup 2026
quarterfinalists with per-team reach-QF probabilities for all 48 teams.

**Architecture:** A lean orchestrator does **only** project scaffolding (uv skeleton, `config.yaml`,
`Makefile`) and integration; **all data pulls and heavy analysis are delegated to the six subagents**
created in Phase 0. Files on disk are the interface. The orchestrator reads only each agent's
≤15-line report plus lightweight shape checks (`jq`/`wc`) — never raw data files — and re-delegates
fixes to the owning agent. Delegation runs as a dependency DAG:

```
Wave A (parallel) ┌ bracket-engineer → data/groups.json, data/schedule.json, src/tournament.py + tests
                  ├ data-engineer    → src/elo.py, data/elo_current.csv, data/training_matches.parquet
                  └ kalshi-scout     → src/kalshi.py, data/kalshi/{catalog.json,team_probs.csv}
Wave B (parallel) ┌ weather-scout    → data/weather_features.csv      (needs data/schedule.json)
                  └ squad-researcher → data/squads.csv, SOURCES.md     (needs data/groups.json)
Wave C            └ modeler          → output/top8.md, output/bracket.png  (needs all of the above)
```

Final ensemble: `P_final(reach QF) = 0.6·P_sim + 0.4·P_kalshi` (falls back to `P_sim` when the
Kalshi reach-QF price is missing/illiquid).

**Tech Stack:** Python (`uv` project `wc26-top8`), scikit-learn, pandas/pyarrow, matplotlib,
requests/httpx, PyYAML, pytest. Data: Kalshi public API, martj42 results CSV, Open-Meteo, web
research (squads).

## Scope

### In Scope

- `uv` project skeleton: `pyproject.toml` (deps + console metadata), `data/ data/raw/ data/kalshi/
  src/ output/ tests/` directories, `src/__init__.py`, `config.yaml` (ensemble weights `sim=0.6`,
  `kalshi=0.4`; `n_sims=20000`), `.gitignore`.
- Delegating all six subagents in the DAG above and gating each wave on a validation review.
- `Makefile` with a `make update` target wiring the agent entrypoints (results refresh, kalshi
  pull, weather pull, re-simulate, regenerate outputs).
- A final ≤20-line predicted top-8 summary reported by the orchestrator.

### Out of Scope

- Re-writing the six agent definition files (`.claude/agents/*.md`) — Phase 0, already VERIFIED.
- The internal code each agent writes (`src/tournament.py`, `src/elo.py`, `src/kalshi.py`, model
  code) — authored by the owning agent, not the orchestrator. The orchestrator only reviews and
  re-delegates.
- Backtest/calibration of the 0.6/0.4 split against 2022 (Deferred Idea).

## Prerequisites

- The six subagents are loaded (verified: `.claude/agents/*.md` present; session restarted).
- `uv` on PATH (verified: `uv 0.11.11`).
- Network egress for `curl` (Kalshi API, martj42 raw CSV, Open-Meteo) and MCP web tools
  (squad-researcher).

## Context for Implementer

> Read `CLAUDE.md` (repo root) first — it holds the directory layout, the canonical team-name
> normalization table, and the **orchestrator delegation rule**.

- **Orchestrator delegation rule (CLAUDE.md):** "Delegate all data pulls and heavy analysis to
  subagents; the orchestrator only plans, reviews summaries, and integrates. Never read raw data
  files directly — read only `STATUS.md` and the agents' ≤15-line reports. Re-delegate fixes to the
  owning agent rather than fixing inline." This plan obeys it: Tasks 2–4 are **delegations**, not
  hand-written code.
- **How to delegate:** launch each subagent with the `Agent` tool using its `subagent_type`
  (`bracket-engineer`, `data-engineer`, `kalshi-scout`, `weather-scout`, `squad-researcher`,
  `modeler`). For a parallel wave, send **all** `Agent` calls **in a single message** so they run
  concurrently. Give each a short prompt pointing it at its task spec (already embedded in its
  agent file) and the relevant input paths.
- **Validation without reading raw data:** gate each wave with shape checks only —
  `jq '.groups|length'`, `jq '.|length'`, `wc -l`, `head -1` for CSV headers, and the agent's
  reported counts. Reading a one-line header or a length is shape-checking, not "reading raw data."
- **Re-delegation on failure (with a hard cap):** if a wave's shape checks or the agent's
  self-reported validation fail (e.g. wrong row count, Elo top-10 implausible, <48 squad rows,
  modeler join raises), send a follow-up message to the **same** agent (via `SendMessage`/a fresh
  `Agent` call) describing the specific defect. Do not fix the agent's files inline. **Circuit
  breaker:** re-delegate the *same defect* to the *same agent* **at most twice**. If it still fails,
  STOP the loop and surface it to the user as a blocker with the agent's report — never re-delegate a
  third time (prevents infinite loops when the agent keeps reproducing the same bug, e.g. an alias it
  can't resolve or a rate-limited endpoint).
- **Canonical names & join semantics:** the modeler performs a **strict join on team identity that
  RAISES on any unmatched team** (elo/kalshi keyed by canonical name). data-engineer and kalshi-scout
  must normalize through the CLAUDE.md alias table; bracket-engineer owns the authoritative roster in
  `data/groups.json`. **Weather/squad *features* are merged as optional** — a missing weather or squad
  row for a fixture is imputed to neutral (it does NOT raise); only a missing *team* in the
  identity-bearing tables (elo/kalshi/groups) raises. This keeps a partial weather CSV from hard-
  failing the modeler while still catching real name-mismatch bugs.

#### Delegation contracts (pin these in each agent's prompt — removes runtime ambiguity)

> These contracts make the gates deterministic. Include the relevant line(s) verbatim in each
> agent's delegation prompt so the orchestrator never has to guess schemas or entrypoint names.

- **bracket-engineer — JSON schema:** `data/groups.json` = top-level `groups` array of objects, each
  with a string `name` and a `teams` array of canonical name strings (12 groups × 4 = 48).
  `data/schedule.json` = top-level `matches` array, each match with `host_city`, `venue`, and
  `kickoff_utc` (ISO-8601). **Source fallback:** if FIFA pages aren't curl-parseable, use the
  Wikipedia "2026 FIFA World Cup" group/schedule tables; if a parse yields ≠48 teams or ≠104 matches,
  report it as a blocker (do NOT hand-fabricate). If `data/groups.json` already exists with 48 teams
  from a prior run, reuse it rather than failing.
- **CLI entrypoints (so `make update` is deterministic):** each code-producing agent must expose a
  `python -m` entrypoint AND append a machine-parseable `CLI: <command>` line to its STATUS entry:
  kalshi-scout → `python -m src.kalshi pull`; data-engineer → `python -m src.elo refresh`;
  weather-scout → `python -m src.weather refresh`; modeler → `python -m src.model run` (trains,
  simulates, and writes outputs). Task 5 reads these `CLI:` lines to wire the Makefile.
- **kalshi-scout — HTTP error handling:** on any persistent non-200 after ≤3 retries (incl. 401/403/
  429), write a **header-only** `team_probs.csv` and report the HTTP status as a blocker — do NOT
  retry indefinitely. The modeler then uses the `P_sim`-only fallback (R3).
- **data-engineer — source + min-rows:** if the primary `raw.githubusercontent.com` URL 404s, try
  `https://github.com/martj42/international_football_results/raw/master/results.csv` and report which
  succeeded. Report the `training_matches.parquet` row count; **< 500 rows is a blocker** (catches a
  silently-failed download). Write any team strings that didn't map to canonical to
  `data/raw/unmapped_elo.txt` and include the list (even if empty) in the report.
- **squad-researcher — anti-fabrication cross-check:** in the report, list the **top-5 and bottom-5
  teams by squad market value** (must be directionally sane — e.g. France/Brazil/England high, micro-
  nations low) and ensure `SOURCES.md` has ≥1 URL per team so a value can be spot-checked against a
  real source, not just visual plausibility.
- **weather-scout — coverage + climatology:** cover **all 104 fixtures** (forecast within the ~16-day
  horizon, June/July climatology beyond it with `is_forecast=false`) — never omit a fixture row. If
  the historical/climate API fails, use a small hardcoded seasonal-normals table and mark rows.
  Home-norm lookup: hardcoded June averages for the ~20 strongest nations, default 22 °C otherwise,
  with a `home_norm_source` (`lookup`/`default`) column so the modeler can see data quality.
- **STATUS.md concurrency:** parallel agents fall back to `STATUS-<agent>.md` on append conflict.
  After each wave the orchestrator runs the shell one-liner
  `cat STATUS-*.md >> STATUS.md 2>/dev/null && rm -f STATUS-*.md` (no file reads — satisfies the
  append-only contract without the orchestrator parsing raw agent logs).
- **Cost/time note:** this pipeline performs live network pulls and a 20k-sim Monte Carlo. Waves
  run sequentially (A→B→C); agents within a wave run in parallel. Expect minutes per wave.

## Runtime Environment

- This is a batch pipeline, not a long-running service. The single entrypoint is `make update`.
- Python runs via `uv run ...` from the repo root. Agent CLIs: `python -m src.kalshi pull`,
  plus the elo/weather/model refresh scripts each agent creates.

## Progress Tracking

**MANDATORY: Update this checklist as tasks complete. Change `[ ]` to `[x]`.**

- [x] Task 1: uv project skeleton + `config.yaml` + directories
- [x] Task 2: Wave A delegation — bracket-engineer + data-engineer + kalshi-scout (parallel) + gate
- [x] Task 3: Wave B delegation — weather-scout + squad-researcher (parallel) + gate
- [x] Task 4: Wave C delegation — modeler → `output/top8.md` + `output/bracket.png`
- [x] Task 5: `Makefile` `make update` wiring + end-to-end run + predicted top-8 report

**Total Tasks:** 5 | **Completed:** 5 | **Remaining:** 0

## Implementation Tasks

### Task 1: uv project skeleton + config + directories

**Objective:** Create the `uv` project and the directory/layout scaffolding all agents write into,
plus `config.yaml` with the ensemble weights and sim count. Orchestrator-authored (scaffolding, not
a data pull).

**Dependencies:** None

**Files:**

- Create: `pyproject.toml` (via `uv init --package` or hand-written), `src/__init__.py`
- Create: `config.yaml`
- Create: `.gitignore`
- Create directories: `data/`, `data/raw/`, `data/kalshi/`, `src/`, `output/`, `tests/`

**Key Decisions / Notes:**

- Use `uv init --name wc26-top8` (the explicit `--name` avoids `uv` defaulting the project name to
  the directory `world-cup`), then add deps: `pandas`, `pyarrow`, `scikit-learn`, `matplotlib`,
  `requests`, `httpx`, `pyyaml`, and `pytest` (dev). Keep `requires-python` compatible with the
  installed toolchain. If `uv init` balks at the non-empty dir, hand-write `pyproject.toml` with
  `name = "wc26-top8"`.
- `config.yaml`:
  ```yaml
  ensemble:
    sim_weight: 0.6
    kalshi_weight: 0.4
  simulation:
    n_sims: 20000
  knockout:
    coin_flip_base: 0.5
    elo_scale: 4000      # p = 0.5 + elo_diff/4000, clipped [0.35, 0.65]
    clip: [0.35, 0.65]
  ```
- Do **not** write a `data/groups.json` placeholder — bracket-engineer owns it authoritatively
  (avoids two writers for one file). Empty `data/` dirs are enough for the agents to write into.
- `.gitignore`: `.venv/`, `__pycache__/`, `*.pyc`, and (per user global rule) `.cursor/`, `.gemini/`.

**Definition of Done:**

- [ ] `pyproject.toml` exists with `name = "wc26-top8"`; `uv run python -c "import pandas, sklearn, matplotlib, pyarrow, yaml, requests, httpx"` exits 0.
- [ ] All six directories exist (`data data/raw data/kalshi src output tests`).
- [ ] `config.yaml` parses and contains `sim_weight: 0.6`, `kalshi_weight: 0.4`, `n_sims: 20000`.
- [ ] `src/__init__.py` exists (so `python -m src.*` works).

**Verify:**

- `grep -q 'name = "wc26-top8"' pyproject.toml && echo NAME_OK`
- `uv run python -c "import pandas, sklearn, matplotlib, pyarrow, yaml, requests, httpx; print('deps OK')"`
- `for d in data data/raw data/kalshi src output tests; do test -d "$d" || echo "MISSING dir: $d"; done` prints nothing
- `uv run python -c "import yaml;c=yaml.safe_load(open('config.yaml'));assert c['ensemble']['sim_weight']==0.6 and c['ensemble']['kalshi_weight']==0.4 and c['simulation']['n_sims']==20000;print('config OK')"`

### Task 2: Wave A delegation — bracket-engineer + data-engineer + kalshi-scout (parallel)

**Objective:** Delegate the three independent agents in parallel and gate on their outputs. These
three have no cross-agent input dependency, so they run concurrently.

**Dependencies:** Task 1

**Files (produced by agents, gated by orchestrator):**

- `data/groups.json`, `data/schedule.json`, `src/tournament.py`, `tests/` (bracket-engineer)
- `src/elo.py`, `data/elo_current.csv`, `data/training_matches.parquet` (data-engineer)
- `src/kalshi.py`, `data/kalshi/catalog.json`, `data/kalshi/team_probs.csv`, `data/kalshi/unmapped.txt` (kalshi-scout)

**Key Decisions / Notes:**

- Launch all three `Agent` calls in **one message** (`subagent_type`: `bracket-engineer`,
  `data-engineer`, `kalshi-scout`). Each agent file already embeds its full task spec; **each prompt
  also carries the relevant Delegation Contract** from "Context for Implementer" (bracket JSON schema
  + source fallback; data-engineer URL fallback + min-rows + `unmapped_elo.txt`; kalshi HTTP-error
  exit path; the `CLI:`-line requirement for data-engineer & kalshi). Tell each: "execute per your
  agent spec and CLAUDE.md; report counts + validation + your `CLI:` line."
- **Gate (shape checks only, no raw-data reads):**
  - groups/schedule: use the two-step jq gate in Verify (discover keys, then assert 12 / 48 / 104) —
    a `null`/0 result is a FAIL, not a pass.
  - bracket tests: `uv run pytest tests/ -q` passes (3-way tie, third-place→R32 slots, sim yields
    exactly 8 QF).
  - elo: `data/elo_current.csv` header present; **`training_matches.parquet` row count ≥ 500**
    (catches a silently-failed martj42 download that would leave all teams tied at 1500);
    data-engineer's reported **Elo top-10 looks plausible** (Spain/Argentina/France-tier near top) —
    "all teams at 1500" is implausible, not a valid tie. `unmapped_elo.txt` count reviewed (~0).
    If any fail → re-delegate.
  - kalshi: `team_probs.csv` is well-formed (header at minimum). If **no open 2026 WC markets** OR a
    **persistent HTTP error**, the agent writes a header-only CSV and reports it as a blocker —
    acceptable; record it and the modeler falls back to `P_sim` (do not fail the wave, do not loop).
- **Re-delegation:** any failed check → message the owning agent with the specific defect; re-gate.
  Honor the **circuit breaker** (≤2 re-delegations of the same defect, then surface to user).
- After the wave, run `cat STATUS-*.md >> STATUS.md 2>/dev/null && rm -f STATUS-*.md` (no file reads).

**Definition of Done:**

- [ ] `data/groups.json` has 12 groups / 48 teams; `data/schedule.json` has 104 matches.
- [ ] `uv run pytest tests/ -q` passes (bracket-engineer's tournament tests).
- [ ] `data/elo_current.csv` and `data/training_matches.parquet` exist; `training_matches.parquet`
      has ≥ 500 rows; data-engineer reported a plausible Elo top-10 and ~0 unmapped team strings.
- [ ] `data/kalshi/team_probs.csv` exists and is well-formed (header correct); reach-QF availability
      recorded (present, or fallback noted).
- [ ] All three agent reports reviewed; any failures re-delegated and re-gated.

**Verify:** (two-step gate — discover keys first, then assert, so a wrong key can't pass vacuously)

- **Step 1 — discover schema keys** (do NOT skip): `jq 'keys' data/groups.json` and
  `jq 'keys' data/schedule.json`; cross-check against bracket-engineer's report for the key names.
- **Step 2 — assert counts** using the real keys (example assumes `groups` / `matches`; substitute
  the discovered keys): `test "$(jq '.groups|length' data/groups.json)" = "12"` and
  `test "$(jq '[.groups[].teams[]]|length' data/groups.json)" = "48"`;
  `test "$(jq '.matches|length' data/schedule.json)" = "104"`. A `null` result (wrong key) must be
  treated as a FAIL, not a pass.
- `uv run pytest tests/ -q` — exit 0
- `test -f data/elo_current.csv && test -f data/training_matches.parquet && head -1 data/kalshi/team_probs.csv | grep -q "p_reach_qf"`
- training rows ≥ 500: `uv run python -c "import pandas as pd; n=len(pd.read_parquet('data/training_matches.parquet')); assert n>=500, n; print('train rows', n)"`

### Task 3: Wave B delegation — weather-scout + squad-researcher (parallel)

**Objective:** With the authoritative roster (`data/groups.json`) and schedule (`data/schedule.json`)
in place, delegate the two roster/schedule-dependent agents in parallel and gate their outputs.

**Dependencies:** Task 2 (needs `data/groups.json` + `data/schedule.json`)

**Files (produced by agents, gated by orchestrator):**

- `data/weather_features.csv` (weather-scout)
- `data/squads.csv`, `SOURCES.md` (squad-researcher)

**Key Decisions / Notes:**

- Launch both `Agent` calls in **one message** (`subagent_type`: `weather-scout`,
  `squad-researcher`), **each carrying its Delegation Contract** (weather: cover all 104 fixtures,
  climatology + `is_forecast=false` beyond horizon, `home_norm_source` column, the `CLI:` line;
  squad: report top-5/bottom-5 by market value + ≥1 SOURCES URL per team).
- **Gate:**
  - weather: `data/weather_features.csv` exists; **covers all 104 fixtures** AND all 48 teams; agent
    reports the forecast-vs-climatology split (kickoffs beyond the ~16-day horizon use June/July
    climatology with `is_forecast=false` — the agreed design). A CSV covering only the in-horizon
    group games (missing July fixtures) FAILS the gate → re-delegate.
  - squads: **`data/squads.csv` row_count == 48** (hard gate). Beyond the 3-row sample, check the
    agent's reported **top-5/bottom-5 by market value is directionally sane** (France/Brazil/England
    high; micro-nations low) and that `SOURCES.md` has ≥1 URL per team. If <48, fabricated, or
    directionally wrong → re-delegate.
- **Re-delegation:** failed check → message the owning agent; re-gate (circuit breaker: ≤2).
- After the wave, run `cat STATUS-*.md >> STATUS.md 2>/dev/null && rm -f STATUS-*.md`.

**Definition of Done:**

- [ ] `data/weather_features.csv` exists, keyed by fixture and by team, covering all 104 fixtures
      and all 48 teams; forecast/climatology split reported.
- [ ] `data/squads.csv` has **exactly 48 rows** (one per team) with the required columns; 3-row
      sample reviewed as plausible; `SOURCES.md` present.
- [ ] Both agent reports reviewed; failures re-delegated and re-gated.

**Verify:**

- `test -f data/weather_features.csv && head -1 data/weather_features.csv | grep -qi "heat_index"`
- 48-team weather coverage: `uv run python -c "import pandas as pd; df=pd.read_csv('data/weather_features.csv'); col=[c for c in df.columns if 'team' in c.lower()][0]; n=df[col].dropna().nunique(); assert n==48, f'{n} teams'; print('weather teams OK')"` (per-team rows cover all 48)
- 104-fixture weather coverage: confirm the per-fixture rows cover all 104 fixtures (cross-check the
  weather-scout report's fixture count against `data/schedule.json`); a CSV missing July fixtures fails.
- `test "$(tail -n +2 data/squads.csv | grep -c .)" = "48"` (48 data rows excluding header)
- `test -f SOURCES.md`

### Task 4: Wave C delegation — modeler → final outputs

**Objective:** Delegate the modeler (runs last; depends on every prior output) to train the W/D/L
models, run the 20k Monte Carlo, build the sim+market ensemble, and write the final outputs.

**Dependencies:** Task 2, Task 3 (all upstream files present)

**Files (produced by agent, gated by orchestrator):**

- `output/top8.md`, `output/bracket.png`

**Key Decisions / Notes:**

- Launch one `Agent` call (`subagent_type`: `modeler`). Its spec already pins the method: DecisionTree
  depth-5 (interpretable `export_text`), GradientBoosting (scoring), Elo-only baseline; 5-fold CV
  log-loss for each; 20k sims conditioned on real results to date; knockout coin-flip
  `p = 0.5 + elo_diff/4000` clipped `[0.35, 0.65]`; ensemble `0.6·P_sim + 0.4·P_kalshi` with
  `P_sim`-only fallback when Kalshi reach-QF is missing/illiquid.
- **Critical gate — strict join on team identity:** the modeler must **RAISE on any unmatched team**
  in the identity-bearing tables (elo/kalshi/groups) — no silent NaN rows. **Weather/squad features
  are optional**: a missing weather or squad row imputes to neutral and does NOT raise (so a partial
  weather CSV can't hard-fail the model, while a real name mismatch still does). If it reports an
  identity join mismatch, the defect is upstream naming → re-delegate to the owning data agent
  (data-engineer or kalshi-scout) with the exact unmatched team(s), then re-run the modeler.
  **Circuit breaker:** if the same mismatch survives 2 re-delegations, stop and surface to the user
  (the agent's normalization has a bug a third re-run won't fix) — do not loop indefinitely.
- **Gate:** `output/top8.md` exists with a ranked 48-team table (top 8 highlighted) and the
  reported CV log-loss (GBM should beat the Elo baseline); `output/bracket.png` exists and is a
  non-empty PNG. If GBM does not beat baseline, record it as a caveat (not a hard fail).
- After the wave, run `cat STATUS-*.md >> STATUS.md 2>/dev/null && rm -f STATUS-*.md`.

**Definition of Done:**

- [ ] `output/top8.md` exists: ranked 48-team table, top-8 highlighted, decision-tree rules,
      top-5 model-vs-market disagreements, CV log-loss for DT/GBM/baseline.
- [ ] `output/bracket.png` exists and is a valid non-empty PNG.
- [ ] Modeler reported the predicted top 8 with reach-QF probabilities; no unresolved join raise;
      Kalshi fallback status recorded.

**Verify:**

- `test -f output/top8.md && grep -qi "reach" output/top8.md`
- `test -s output/bracket.png && file output/bracket.png | grep -qi "PNG image"`
- Modeler report shows DT / GBM / Elo-baseline CV log-loss and the top-8 list.

### Task 5: `make update` wiring + end-to-end run + predicted top-8 report

**Objective:** Author the `Makefile` `make update` target that re-runs the full refresh pipeline via
the agents' entrypoints, run it end-to-end, and emit the final predicted top-8 summary.

**Dependencies:** Task 4 (entrypoints exist: kalshi CLI, elo/weather refresh, modeler sim/output)

**Files:**

- Create: `Makefile`

**Key Decisions / Notes:**

- `make update` chains: (1) `python -m src.elo refresh` (data-engineer), (2) `python -m src.kalshi
  pull` (kalshi-scout), (3) `python -m src.weather refresh` (weather-scout), (4) `python -m src.model
  run` (modeler — trains, simulates, regenerates outputs). These are the **pinned `CLI:` contracts**
  from "Context for Implementer"; confirm them against each agent's `CLI:` STATUS line rather than
  assuming. If an agent exposed a function but no CLI, add a thin `python -m`/`uv run` invocation
  in the Makefile (orchestrator-authored glue only — no analysis logic).
- **Concrete modeler fallback** (its spec, unlike kalshi-scout's `python -m src.kalshi pull`, does not
  commit to a named CLI): if the modeler exposes no entrypoint, create a ≤10-line `src/run_modeler.py`
  that imports and calls the modeler's `main()`/equivalent (no analysis logic) and wire
  `uv run python src/run_modeler.py` into `make update`.
- The orchestrator authors only the `Makefile` glue; it does not reimplement agent logic.
- Final report: a ≤20-line summary listing the predicted **top 8** with reach-QF probabilities,
  GBM-vs-baseline log-loss, and whether the Kalshi market or the sim-only fallback drove the
  ensemble — sourced from the modeler's report and `output/top8.md`.

**Definition of Done:**

- [ ] `Makefile` has an `update` target wiring all four refresh stages with correct entrypoints.
- [ ] `make update` runs end-to-end with exit code 0 and regenerates `output/top8.md` +
      `output/bracket.png` (timestamps updated).
- [ ] Orchestrator posts the predicted top-8 summary (≤20 lines) to the user.

**Verify:**

- `grep -q "^update:" Makefile`
- `make update` — exit 0; `output/top8.md` and `output/bracket.png` regenerated (newer mtime)
- Predicted top-8 summary present in the orchestrator's final message.

## Testing Strategy

- **Skeleton (Task 1):** import check + config parse (no app logic to unit-test).
- **bracket-engineer (Task 2):** its own pytest suite — 3-way group tie resolves via tiebreaker
  chain; third-place combos map to correct R32 slots for ≥3 group combinations; a full simulation
  always yields exactly 8 QF teams. Gate: `uv run pytest tests/ -q` passes.
- **data-engineer:** Elo top-10 plausibility sanity (reported), unmapped-name count ~0.
- **squad-researcher:** hard 48-row gate + 3-row sample spot-check.
- **modeler:** 5-fold CV log-loss (GBM beats Elo baseline expected); strict join raises on
  unmatched teams (correctness guard).
- **End-to-end (Task 5):** `make update` exits 0 and regenerates both outputs.

## Risks and Mitigations

> Carried forward from the Phase 0 roadmap and refined for execution.

| Risk | Likelihood | Impact | Mitigation |
| ---- | ---------- | ------ | ---------- |
| R1: weather/squad launched before their bracket-engineer inputs exist → wrong cities/teams | Med | High | Corrected DAG: Wave B (weather, squad) runs only after Wave A produces `schedule.json` + `groups.json`. Task 3 depends on Task 2. |
| R2: Orchestrator fabricates the 48 teams instead of using `data/groups.json` | Low | High | Roster comes only from bracket-engineer's `data/groups.json`; orchestrator never hand-writes teams. Task 1 explicitly skips a groups.json placeholder. |
| R3: Kalshi has no open 2026 WC reach-QF market / illiquid | Med | Med | kalshi-scout writes an empty-but-valid CSV and reports it; modeler falls back to `P_sim` only when `p_kalshi` missing/illiquid (config-weighted). Recorded in Task 2/4 gates. |
| R4: Open-Meteo ~16-day horizon doesn't cover July fixtures | High | Low | weather-scout uses June/July climatology beyond the horizon with `is_forecast=false`; agreed design, gated in Task 3 (not a failure). |
| R5: Name mismatch between data-engineer/kalshi (source strings) and bracket roster → silent NaN joins | Med | High | All agents normalize via CLAUDE.md alias table; modeler does a **strict join that RAISES** on any unmatched team (Task 4 gate) → re-delegate to owning agent, never impute. |
| R6: haiku squad-researcher returns incomplete/hallucinated data | Med | Med | Task 3 hard-gates `row_count == 48` + reviews a 3-row sample; <48 or fabricated → re-delegate. |
| R7: Concurrent `STATUS.md` appends from a parallel wave corrupt the log | Med | Low | Agents fall back to `STATUS-<agent>.md`; orchestrator merges after each wave (Tasks 2–4). |
| R8: Orchestrator violates the "no raw-data reads" rule while gating | Low | Med | Gates use only shape checks — `jq` length/`keys`, `wc -l`, a single-line CSV header (`head -1`), and a distinct-count via pandas `nunique()` — plus agent reports. Reading a full data file (more than a header/count) is what the CLAUDE.md rule prohibits; these bounded shape checks do not violate it. Distinction documented in the Context section. |
| R9: `make update` assumes entrypoint names the agents didn't actually create | Med | Med | **Pinned `CLI:` contracts** in Context (`python -m src.{elo refresh, kalshi pull, weather refresh, model run}`); each agent appends a machine-parseable `CLI:` STATUS line; Task 5 wires those, with the `src/run_modeler.py` thin-glue fallback if needed. |
| R10: Full pipeline is slow/expensive (live pulls + 20k sims) | Med | Low | Waves are sequential but agents within a wave parallelize; n_sims fixed at 20000 per config; user explicitly requested execution + top-8 report. |
| R11: Re-delegation loops forever when an agent reproduces the same defect (bad alias, rate-limited API) | Med | Med | **Circuit breaker**: re-delegate the same defect to the same agent ≤2×, then STOP and surface to the user with the agent's report. kalshi/data-engineer have explicit "write valid-but-empty/partial output + report blocker" exit paths so a wave never dead-ends. |
| R12: bracket-engineer's live source (FIFA/Wikipedia) isn't curl-parseable → can't build the authoritative roster | Med | High | Delegation contract pins the Wikipedia "2026 FIFA World Cup" fallback and "reuse existing 48-team `groups.json`"; if a parse yields ≠48/≠104 it's a reported blocker — **never hand-fabricate** (CLAUDE.md). Tournament is live (June 11), so groups are final and public. |
| R13: weather-scout writes only in-horizon (June) fixtures, modeler later finds NaN July weather | Med | Low | Contract: cover all 104 fixtures with climatology beyond the horizon (`is_forecast=false`), never omit a row; Task 3 gate checks 104-fixture coverage; modeler treats weather as an optional impute-on-missing feature anyway. |

## Goal Verification

### Truths (what must be TRUE for the goal to be achieved)

- The repo is a runnable `uv` project with `config.yaml` carrying the 0.6/0.4 weights and 20k sims.
- `data/groups.json` holds the authoritative 12-group / 48-team roster and `data/schedule.json` the
  104-match schedule, both produced by bracket-engineer (not hand-fabricated).
- All six agents have produced their keyed outputs and the modeler joined them with **no unmatched
  team** (strict join did not raise on the final run).
- `output/top8.md` ranks all 48 teams with reach-QF probabilities and highlights a top 8;
  `output/bracket.png` shows the projected bracket.
- `make update` re-runs the whole pipeline end-to-end (exit 0) and the orchestrator reports the
  predicted top 8.

### Artifacts (what must EXIST to support those truths)

- `pyproject.toml`, `config.yaml`, `src/__init__.py`, the six directories.
- `data/groups.json` (12/48), `data/schedule.json` (104), `src/tournament.py` + passing `tests/`.
- `data/elo_current.csv`, `data/training_matches.parquet`, `src/elo.py`.
- `data/kalshi/{catalog.json,team_probs.csv}`, `src/kalshi.py`.
- `data/weather_features.csv`; `data/squads.csv` (48 rows) + `SOURCES.md`.
- `output/top8.md`, `output/bracket.png`; `Makefile` with `update` target.

### Key Links (critical connections that must be WIRED)

- bracket-engineer `data/schedule.json` → weather-scout input; `data/groups.json` → squad-researcher
  input (the DAG edge that the corrected ordering enforces).
- All agent outputs → modeler strict join on canonical names → `output/top8.md`.
- Agent entrypoints (kalshi CLI, elo/weather/model refresh) → `Makefile` `update` target.
- `config.yaml` weights → modeler ensemble `0.6·P_sim + 0.4·P_kalshi`.

## Open Questions

- Exact JSON schema for `data/groups.json` / `data/schedule.json` is now **pinned** by the
  bracket-engineer Delegation Contract (`groups[].teams[]`, `matches[]` with `host_city`/`kickoff_utc`);
  the Task 2 two-step jq gate discovers the actual keys first and fails on a mismatch rather than
  passing vacuously.
- Whether Kalshi has live 2026 WC reach-QF markets resolves at kalshi-scout runtime (R3 handles both
  outcomes).

### Deferred Ideas

- Calibrate/backtest the 0.6/0.4 ensemble split against the 2022 World Cup.
- A small office web dashboard instead of static `output/top8.md`.
