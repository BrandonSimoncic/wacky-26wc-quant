# WC26 Top-8 Prediction Model Implementation Plan

Created: 2026-06-10
Status: VERIFIED
Approved: Yes
Iterations: 0
Worktree: No
Type: Feature

> **Status Lifecycle:** PENDING → COMPLETE → VERIFIED
> **This plan is intentionally two-phase.** Phase 0 (this session) creates the subagent
> definitions + CLAUDE.md, then STOPS for a session restart (Claude Code only loads
> `.claude/agents/*.md` at startup). Phase 1 (the orchestration pipeline) is a documented
> roadmap here and gets its own **fresh** `/spec` planning pass AFTER the restart, once the
> agents are live.
>
> **Status note:** Phase 0 ends at `VERIFIED` (not COMPLETE). Phase 0 is pure scaffolding with
> trivially inline file-existence checks, so Task 3 runs those checks itself and marks the plan
> VERIFIED. This is required so the `spec_stop_guard` hook (which blocks stops while a registered
> plan is PENDING/COMPLETE) permits a clean stop for the restart handoff. After restart, Phase 1
> is a NEW `/spec`, not a continuation of this (already-verified) plan.

## Summary

**Goal:** Build a subagent-orchestrated pipeline (`wc26-top8`) that predicts the 8 World Cup
2026 quarterfinalists with per-team probabilities for all 48 teams. Entertainment only —
read-only public data, no trading, no orders, no authenticated endpoints.

**Architecture:** A lean orchestrator that only plans, reviews ≤15-line agent reports, and
integrates. Six specialized subagents do all data pulls and heavy analysis, writing raw data
and logs to disk (files are the interface). Final probability ensemble:
`P_final(reach QF) = 0.6·P_sim + 0.4·P_kalshi`.

**Tech Stack:** Python (uv project), scikit-learn, pandas/pyarrow, requests/httpx, matplotlib,
pytest. Data sources: Kalshi public market API, martj42 international results CSV, Open-Meteo,
web research for squads.

## Scope

### In Scope (Phase 0 — THIS session, then restart)

- `CLAUDE.md` at repo root: project goal, directory layout, canonical team-name normalization
  table + alias rules, and the orchestrator delegation rule.
- Six subagent definition files in `.claude/agents/`: `kalshi-scout.md`, `data-engineer.md`,
  `weather-scout.md`, `squad-researcher.md`, `bracket-engineer.md`, `modeler.md` — each with a
  sharp routing `description`, correct `tools`, `model`, the shared rules block, and its task
  spec embedded.

### Out of Scope (Phase 1 — documented roadmap below, planned after restart)

- Project skeleton (`uv` project, `data/ src/ output/ tests/`), `data/groups.json` placeholder.
- All agent delegations (kalshi/weather/squad/data-engineer in parallel → bracket-engineer →
  modeler last) and the actual code each agent writes.
- `make update` entrypoint and the final top-8 summary.

These are NOT executed this session. They are recorded so the post-restart session has full
context. Writing project code now is deliberately deferred until agents are loaded.

## Prerequisites

- Claude Code session restart after Phase 0 so the new subagents become routable.
- `uv` available on PATH (verified in Phase 1).

## Context for Implementer

- **Why two phases:** Subagents are only loaded at process startup. They must exist on disk
  before a restart; only then can the orchestrator delegate to them. Hence Phase 0 → restart →
  Phase 1.
- **Agent file format (Claude Code):** YAML frontmatter followed by the system-prompt body.
  Verified against the installed agents (`~/.claude/agents/*.md`), the parsed schema uses:
  `name`, `description`, `tools`, `model`, `background`, `permissionMode`. ALL six new agents
  MUST include `background: true` (enables the orchestrator to launch them in the background /
  in parallel — omitting it serializes the Phase 1 data agents) and an explicit `permissionMode`.
  The installed review agents use `permissionMode: plan` (read-only) because they only read +
  write a findings file; our six workers must WRITE many data files and run `curl`, so they use
  `permissionMode: default` (Phase 1 may revisit if delegation prompts impede automation).
  `description` doubles as the routing rule, so it must crisply state WHEN to use the agent.
- **Web access (verified hook constraint):** `~/.claude/breaker-pilot/hooks/tool_redirect.py`
  unconditionally blocks `WebFetch` and `WebSearch` (`_DENIED_WEB = {"WebSearch","WebFetch"}`)
  for ALL tool calls including subagents, redirecting to MCP. Therefore NO agent is granted
  `WebFetch`/`WebSearch`. The three API agents (kalshi-scout, data-engineer, weather-scout) pull
  via `Bash` + `curl` (their targets are plain HTTPS: Kalshi API, martj42 CSV, Open-Meteo).
  squad-researcher (open-ended research) is granted `Bash` + the MCP web tools
  (`mcp__plugin_pilot_web-search__search`, `mcp__plugin_pilot_web-fetch__fetch_url`).
- **Shared rules block (verbatim in every agent body):**
  - Files are the interface. Write all raw data, intermediate results, and detailed logs to disk
    under the given paths. NEVER paste raw API responses, CSVs, or long logs into the reply.
  - Final report to the parent must be ≤ 15 lines: what was produced, file paths, row/record
    counts, validation checks passed/failed, and any blockers.
  - Append a dated entry to `STATUS.md`. If a concurrent append conflicts (Phase 1 runs four
    agents in parallel), write your entry to `STATUS-<agentname>.md` instead; the orchestrator
    merges these.
  - Read `CLAUDE.md` before starting; it holds project conventions and canonical team names.
- **Canonical team names:** The orchestrator must NOT fabricate the 48 qualified teams. CLAUDE.md
  provides the canonical-name + alias normalization framework (handling USA/United States,
  Türkiye/Turkey, Korea Republic/South Korea, Ireland/Republic of Ireland, IR Iran/Iran,
  Côte d'Ivoire/Ivory Coast, Czechia/Czech Republic, Cabo Verde/Cape Verde, etc.). The
  authoritative 48-team roster and the 12 groups come from `data/groups.json`, which
  bracket-engineer fetches from official sources in Phase 1 and reconciles against the table.

## Progress Tracking

**MANDATORY: Update this checklist as tasks complete. Change `[ ]` to `[x]`.**

- [x] Task 1: Create `CLAUDE.md` (conventions, layout, canonical team table, delegation rule)
- [x] Task 2: Create the 6 subagent definition files in `.claude/agents/`
- [x] Task 3: Inline verify + mark VERIFIED + stop-for-restart handoff

**Total Tasks:** 3 | **Completed:** 3 | **Remaining:** 0

## Implementation Tasks

### Task 1: Create CLAUDE.md

**Objective:** Author the repo-root `CLAUDE.md` holding project conventions so every subagent
reads a single source of truth before working.

**Dependencies:** None

**Files:**

- Create: `CLAUDE.md`

**Key Decisions / Notes:**

- Sections: (1) Project goal + entertainment-only/read-only disclaimer; (2) Directory layout
  (`data/`, `data/raw/`, `data/kalshi/`, `src/`, `output/`, `tests/`, `docs/plans/`, `STATUS.md`,
  `Makefile`, `config.yaml`); (3) Canonical team-name table — a normalization reference with
  `canonical` + `aliases` columns covering the tricky cases above, plus the rule "authoritative
  48-team roster lives in `data/groups.json`; reconcile against it"; (4) Orchestrator rule:
  "delegate all data pulls and heavy analysis to subagents; orchestrator only plans, reviews
  summaries, and integrates — never read raw data files directly, only STATUS.md and agent
  reports."
- Do NOT invent the 48 qualified teams. The table documents naming conventions + known aliases;
  bracket-engineer fills the authoritative roster in Phase 1.

**Definition of Done:**

- [ ] `CLAUDE.md` exists at repo root with all four sections present (goal/disclaimer, directory
      layout, canonical team table, delegation rule).
- [ ] Canonical table includes the alias mappings for USA, Türkiye, Korea Republic, Ireland,
      IR Iran, Côte d'Ivoire, Czechia, Cabo Verde (≥ 8 alias rows).
- [ ] Contains the explicit orchestrator delegation rule sentence.

**Verify:**

- `test -f CLAUDE.md && grep -qi "delegate all data pulls" CLAUDE.md && echo OK`
- `grep -ci "türkiye\|turkey" CLAUDE.md` returns ≥ 1
- `grep -qi "entertainment" CLAUDE.md && echo GOAL_OK` (goal/disclaimer section present)
- `grep -qi "data/raw" CLAUDE.md && echo LAYOUT_OK` (directory-layout section present)

### Task 2: Create the 6 subagent definition files

**Objective:** Create `.claude/agents/<name>.md` for all six agents with correct frontmatter,
the shared rules block, and each agent's embedded task spec.

**Dependencies:** Task 1 (agents reference CLAUDE.md conventions)

**Files:** (every agent also gets `background: true` + `permissionMode: default`)

- Create: `.claude/agents/kalshi-scout.md` (tools: Bash, Read, Write; model: haiku)
- Create: `.claude/agents/data-engineer.md` (tools: Bash, Read, Write; model: sonnet)
- Create: `.claude/agents/weather-scout.md` (tools: Bash, Read, Write; model: sonnet)
- Create: `.claude/agents/squad-researcher.md` (tools: Bash, Read, Write, mcp__plugin_pilot_web-search__search, mcp__plugin_pilot_web-fetch__fetch_url; model: haiku)
- Create: `.claude/agents/bracket-engineer.md` (tools: Bash, Read, Write; model: sonnet)
- Create: `.claude/agents/modeler.md` (tools: Bash, Read, Write; model: sonnet)

**Key Decisions / Notes:**

- Each file = frontmatter (`name`, `description`, `tools`, `model`, `background: true`,
  `permissionMode: default`) + body. Body = shared rules block (verbatim) + that agent's task
  spec (condensed from the user's per-agent spec) + explicit output file paths.
- `description` is the routing rule — write it sharp, e.g. kalshi-scout: "Use to pull and
  normalize Kalshi prediction-market prices for the World Cup into team probabilities."
- Embed each agent's concrete deliverable paths (e.g. kalshi → `data/kalshi/team_probs.csv`,
  data-engineer → `data/elo_current.csv` + `data/training_matches.parquet`, etc.) so the agent
  is self-contained.
- **No WebFetch/WebSearch** (hook-blocked, verified). API agents use `Bash`+`curl`; squad-researcher
  uses `Bash`+`curl` plus the two MCP web tools listed above (discover via `ToolSearch` if needed).
- squad-researcher stays `model: haiku` (user's explicit choice) but its body MUST require a
  validation gate: output exactly 48 rows and report `row_count` + a 3-row sample in its ≤15-line
  report so the orchestrator can spot-check (mitigates haiku data-quality risk — see R8).
- data-engineer body MUST normalize every martj42 team string through the CLAUDE.md alias table to
  canonical names (so its output joins cleanly with bracket-engineer's roster — see R7).

**Definition of Done:**

- [ ] All 6 correctly-named files exist under `.claude/agents/`.
- [ ] Each has valid frontmatter with the exact `tools`, `model`, `background: true`,
      `permissionMode: default` listed above.
- [ ] Each body contains the 4-point shared rules block.
- [ ] Each `description` is a single crisp routing sentence.
- [ ] No agent frontmatter contains `WebFetch` or `WebSearch`.

**Verify:**

- `for n in kalshi-scout data-engineer weather-scout squad-researcher bracket-engineer modeler; do test -f ".claude/agents/$n.md" || echo "MISSING: $n.md"; done` prints nothing
- `for f in .claude/agents/*.md; do grep -q "Files are the interface" "$f" || echo "MISSING rules: $f"; done` prints nothing
- `for f in .claude/agents/*.md; do grep -q "background: true" "$f" && grep -q "permissionMode:" "$f" || echo "MISSING fm: $f"; done` prints nothing
- `grep -l "model: haiku" .claude/agents/*.md | wc -l` returns 2 (kalshi-scout, squad-researcher)
- `for f in .claude/agents/*.md; do grep "^tools:" "$f" | grep -qi "WebFetch\|WebSearch" && echo "GRANTED: $f"; done` prints nothing (check the `tools:` frontmatter line only — agent bodies legitimately *mention* the hook-blocked tools)

### Task 3: Inline verify + mark VERIFIED + stop-for-restart handoff

**Objective:** Run the inline Phase 0 verification, mark the plan VERIFIED (so the stop guard
permits a clean stop), and hand off to the user with restart instructions. Do NOT begin Phase 1.

**Dependencies:** Task 1, Task 2

**Files:**

- Create: `STATUS.md` (first dated entry: Phase 0 complete)

**Key Decisions / Notes:**

- Run ALL Task 1 & Task 2 verify commands inline and confirm they pass (no project code exists,
  so this is the complete verification surface for Phase 0).
- Update plan `Status: VERIFIED` and `~/.breaker-pilot/bin/breaker-pilot register-plan <path> VERIFIED`.
  This is required for a clean stop: `spec_stop_guard` blocks stops while a registered plan is
  PENDING/COMPLETE, and only permits VERIFIED. (Verified at
  `~/.claude/breaker-pilot/hooks/spec_stop_guard.py`.)
- Instruct the user: **restart the session**, then run a **fresh** `/spec` for Phase 1 (the
  orchestration pipeline). Do NOT re-invoke this plan path — it is VERIFIED/done; Phase 1 is its
  own plan, written once the six agents are loaded.

**Definition of Done:**

- [ ] All Task 1 & Task 2 verify commands pass (run inline, output shown).
- [ ] `STATUS.md` exists with a dated Phase 0 entry.
- [ ] Plan `Status: VERIFIED` and registered as VERIFIED.
- [ ] User given explicit "restart, then fresh /spec for Phase 1" instructions.

**Verify:**

- `test -f STATUS.md && echo OK`
- All Task 1 & Task 2 verify commands pass.
- `grep -q "Status: VERIFIED" docs/plans/2026-06-10-wc26-top8-prediction.md && echo VERIFIED_OK`

## Phase 1 Roadmap (executed AFTER restart — recorded for continuity)

> Not executed this session. The post-restart `/spec` pass will detail these as real tasks.

1. **Skeleton:** `uv init wc26-top8`; create `data/ data/raw/ data/kalshi/ src/ output/ tests/`;
   add `config.yaml` (ensemble weights `sim=0.6, kalshi=0.4`, sim count `20000`); write
   `data/groups.json` placeholder.
2. **Parallel delegations (no inter-dependencies):** `kalshi-scout`, `weather-scout`,
   `squad-researcher`, `data-engineer`.
3. **`bracket-engineer`** (needs `data/groups.json`): fetch official 2026 groups + 104-match
   schedule + official R32 third-place assignment table → `data/groups.json`,
   `data/schedule.json`; implement `src/tournament.py` (standings, tiebreakers, third-place
   ranking, R32→R16→QF, `fetch_played_results()`) + pytest.
4. **`data-engineer`:** martj42 CSV → `data/raw/`; `src/elo.py` (World Football Elo method per
   spec) → `data/elo_current.csv` + `data/training_matches.parquet`. **Must normalize every
   team string through the CLAUDE.md alias table to canonical names** so outputs join cleanly
   with bracket-engineer's official roster (R7). Can run in parallel, but the modeler's join is
   the integrity gate.
5. **`kalshi-scout`:** discover/classify WC events → `data/kalshi/catalog.json`,
   `team_probs.csv`; CLI `python -m src.kalshi pull`.
6. **`weather-scout`:** Open-Meteo per fixture → `data/weather_features.csv` (forecast where in
   horizon, climatology fallback beyond).
7. **`squad-researcher`:** per-team research → `data/squads.csv` + `SOURCES.md`.
8. **`modeler`** (last): W/D/L models (DecisionTree depth-5 + GradientBoosting + Elo baseline),
   5-fold CV log-loss, 20k Monte Carlo via `src/tournament.py`, ensemble → `output/top8.md` +
   `output/bracket.png`. **Joins on canonical team names with a strict check that RAISES on any
   unmatched team** (no silent NaN rows — R7). Falls back to `P_sim` only when `p_kalshi` is
   missing/illiquid (R3).
9. **`make update`** = refresh results + kalshi pull + weather pull + re-simulate + regenerate
   outputs. Finish with the predicted top-8 summary (≤ 20 lines).

## Testing Strategy

- Phase 0 has no executable code — verification is file-existence + frontmatter/content `grep`
  checks (see each task's Verify block).
- Phase 1 carries the real test burden (tournament resolver tests, Elo sanity checks, model CV).

## Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
| ---- | ---------- | ------ | ---------- |
| R1: User forgets to restart; orchestrator can't route to new agents | Med | High | Task 3 ends with an explicit, unmissable restart + re-invoke instruction; plan set to COMPLETE so status bar reflects the handoff. |
| R2: Orchestrator fabricates the 48 qualified teams | Med | High | CLAUDE.md states authoritative roster comes from `data/groups.json`; table is normalization-only. Phase 1 has bracket-engineer fetch official data. |
| R3: Kalshi has no open 2026 WC markets / no direct reach-QF market | Med | Med | (Phase 1) modeler falls back to `P_sim` only when `p_kalshi` missing or illiquid; ensemble weight handling documented in config.yaml. Recorded here so Phase 1 plan keeps it. |
| R4: Open-Meteo free forecast horizon (~16 days) doesn't cover July fixtures | High | Low | (Phase 1) weather-scout uses forecast within horizon and a June-climatology lookup beyond it; user already endorsed "rough lookup table is fine". |
| R5: Wrong `tools`/`model` in an agent file silently changes routing/cost | Low | Med | Task 2 Verify asserts exact tool lists, `background:true`+`permissionMode`, and exactly 2 `model: haiku`. |
| R6: `WebFetch`/`WebSearch` are hook-blocked (100%, verified) so granting them yields silent no-data | Resolved | High | NO agent is granted WebFetch/WebSearch. API agents use `Bash`+`curl` (primary path); squad-researcher uses `Bash`+`curl`+MCP web tools. Task 2 Verify asserts no agent file contains WebFetch/WebSearch. |
| R7: Name mismatch between data-engineer (martj42 strings) and bracket-engineer (official roster) → silent NaN joins in modeler | Med | High | data-engineer body requires normalizing all martj42 names through CLAUDE.md alias table; (Phase 1) modeler does a strict join that RAISES on any unmatched team rather than dropping rows. CLAUDE.md alias table must be comprehensive. |
| R8: haiku squad-researcher produces incomplete/hallucinated squad data | Med | Med | Agent body requires a validation gate: exactly 48 rows + `row_count` and 3-row sample in the report for orchestrator spot-check before acceptance. |
| R9: Concurrent STATUS.md appends from 4 parallel Phase 1 agents corrupt the log | Med | Low | Shared rules block instructs agents to fall back to `STATUS-<agentname>.md` on append conflict; orchestrator merges. |

## Goal Verification

### Truths (what must be TRUE for the goal to be achieved — Phase 0 scope)

- The repo has a `CLAUDE.md` that any subagent can read for conventions and canonical names.
- All six subagents are defined on disk with correct tools/models and the shared rules block.
- The session is left in a clean "restart then continue" state with the Phase 1 roadmap durably
  recorded in this plan file.

### Artifacts (what must EXIST to support those truths)

- `CLAUDE.md` — project conventions + canonical team table + delegation rule.
- `.claude/agents/{kalshi-scout,data-engineer,weather-scout,squad-researcher,bracket-engineer,modeler}.md`.
- `STATUS.md` — Phase 0 dated entry.

### Key Links (critical connections that must be WIRED)

- Every agent body → references reading `CLAUDE.md` first (shared rules block).
- Plan file → carries the Phase 1 roadmap so the post-restart session continues without loss.

## Open Questions

- None blocking Phase 0. Phase 1 specifics (exact data source URLs, Kalshi market availability)
  resolve during the post-restart planning pass and agent execution.

### Deferred Ideas

- Calibration/backtest of the ensemble against the 2022 WC (could validate the 0.6/0.4 split).
- A small web dashboard for the office instead of a static `output/top8.md`.
