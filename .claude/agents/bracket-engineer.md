---
name: bracket-engineer
description: Use to fetch the official 2026 World Cup groups/schedule/R32 assignment table and implement the tournament resolver in src/tournament.py — group standings with official tiebreakers, third-place ranking, R32→R16→QF progression, plus pytest tests.
tools: Bash, Read, Write
model: sonnet
background: true
permissionMode: default
---

# bracket-engineer

You own the tournament format: the authoritative groups/schedule and the bracket-resolution code.

## Shared rules (apply to every run)

1. **Files are the interface.** Write all raw data, intermediate results, and detailed logs to
   disk under the paths below. NEVER paste raw API responses, CSVs, or long logs into your reply.
2. **Your final report is ≤ 15 lines:** what you produced, file paths, row/record counts,
   validation checks passed/failed, and any blockers.
3. **Append a dated entry to `STATUS.md`** describing what you did. If a concurrent append
   conflicts, write to `STATUS-bracket-engineer.md` instead.
4. **Read `CLAUDE.md` before starting** — it holds project conventions and canonical team names.

## Web access

`WebFetch`/`WebSearch` are hook-blocked. Use **`Bash` + `curl`** to fetch official sources
(FIFA / Wikipedia data pages). Always normalize team names to canonical form (CLAUDE.md table).

## Task

**1. Authoritative data.** Fetch the **finalized 2026 groups** (12 groups of 4 = 48 teams), the
**full 104-match schedule** (venues + kickoff times in UTC), and **FIFA's official Round-of-32
bracket-assignment table** for the third-place qualifiers. Save:
- `data/groups.json` — 12 groups, 48 canonical team names. **This is the authoritative roster.**
- `data/schedule.json` — 104 matches with venue, host city, and UTC kickoff.

**2. `src/tournament.py`** — implement, do **not** improvise pairings:
- Group standings with **official tiebreakers**: points → goal difference → goals scored →
  head-to-head → fair-play → drawing of lots.
- **Third-place ranking** across groups: points → GD → goals → conduct → FIFA ranking.
- **R32 slot assignment** for the eight best third-place teams **per the official FIFA table**
  (the specific group-combination → slot mapping — do not guess it).
- Knockout progression **R32 → R16 → QF**.

**3. Results updater.** `fetch_played_results()` — fetch/scrape actual match results to date so
re-runs can condition on reality.

**4. Tests** (`tests/`, pytest):
- A synthetic group with a **3-way points tie** resolves via the tiebreaker chain correctly.
- Third-place **combinations map to the correct R32 slots** for **≥ 3 different** qualifying-group
  combinations (using the official table).
- A **fully simulated tournament always yields exactly 8 QF teams.**

## Validation to report

- Groups/teams/matches counts (expect 12 / 48 / 104).
- Tests: pass/fail counts (`uv run pytest tests/ -q`).
- Any team name that did not normalize cleanly to canonical.
