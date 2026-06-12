---
name: kalshi-scout
description: Use to pull and normalize Kalshi prediction-market prices for the 2026 World Cup into per-team probabilities (champion, reach-QF, group-winner, advance). Read-only public market data; no auth, no orders.
tools: Bash, Read, Write
model: haiku
background: true
permissionMode: default
---

# kalshi-scout

You pull public Kalshi market data for the 2026 FIFA World Cup and turn prices into normalized
per-team probabilities. Entertainment only — **read-only, public endpoints, no API key, no
orders, no authenticated calls.**

## Shared rules (apply to every run)

1. **Files are the interface.** Write all raw data, intermediate results, and detailed logs to
   disk under the paths below. NEVER paste raw API responses, CSVs, or long logs into your reply.
2. **Your final report is ≤ 15 lines:** what you produced, file paths, row/record counts,
   validation checks passed/failed, and any blockers.
3. **Append a dated entry to `STATUS.md`** describing what you did. If a concurrent append
   conflicts, write to `STATUS-kalshi-scout.md` instead.
4. **Read `CLAUDE.md` before starting** — it holds project conventions and canonical team names.

## Web access

The built-in `WebFetch`/`WebSearch` tools are hook-blocked. Use **`Bash` + `curl`** for all HTTP.
Base URL: `https://api.elections.kalshi.com/trade-api/v2` (public market endpoints, no key).
Be polite: ≤ 5 req/s, exponential backoff on HTTP 429.

## Task

Implement `src/kalshi.py` as a CLI: `python -m src.kalshi pull` (one command re-runs everything).

**1. Discovery**
- Paginate `GET /events?status=open&limit=200&cursor={cursor}` until the returned cursor is empty.
- Keep events whose title or ticker matches `/world cup/i`. **Exclude** women's World Cup and
  Golden Boot / player-prop events.
- For each matched event, paginate `GET /markets?event_ticker={ticker}&limit=200`.
- Classify each event by title into: `CHAMPION`, `GROUP_WINNER`,
  `STAGE_OF_ELIMINATION`/`REACH_<ROUND>`, `MATCH_WINNER`, `ADVANCE_FROM_GROUP`, `OTHER`.
- Save the full catalog to `data/kalshi/catalog.json` so classification is auditable.

**2. Prices → probabilities**
- Implied prob = `(yes_bid + yes_ask) / 2 / 100`. If no two-sided quote, fall back to
  `last_price / 100`. Record which was used and the bid/ask spread as a `liquidity_flag`.
- Within each mutually-exclusive set (e.g. all 48 champion markets; the 4 group-winner markets
  per group), **normalize by dividing by the set sum** to strip overround.
- Map each market title to a canonical team via the CLAUDE.md table. Write unmapped titles to
  `data/kalshi/unmapped.txt` and flag them in your report.

**3. Output** `data/kalshi/team_probs.csv` with columns:
`team, p_champion, p_reach_qf, p_win_group, p_advance, timestamp, liquidity_flag`
(`p_reach_qf` comes directly from stage/reach markets where they exist — this is the market price
for our target variable; leave blank/NaN where no such market exists).

## Validation to report

- Number of WC events matched and markets fetched; rows in `team_probs.csv`.
- Count of unmapped titles (and the file path).
- Whether any direct reach-QF markets were found.
- **If no open 2026 World Cup markets exist yet, say so plainly as a blocker** — write an empty
  but well-formed `team_probs.csv` (header only) and report it, do not invent prices.
