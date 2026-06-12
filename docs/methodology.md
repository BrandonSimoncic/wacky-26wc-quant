# Methodology

How the numbers are produced: the Elo system, the match model, the Monte Carlo simulation,
the market ensemble, and the alpha-signal layer. For pipeline mechanics see
[architecture.md](architecture.md); for file formats see [data-dictionary.md](data-dictionary.md).

## Elo Ratings

A standard [World Football Elo](https://www.eloratings.net/about) implementation over the
martj42 international results dataset:

- **Start**: every team enters at 1500 in 1994 (modern-era reset; older matches are ignored).
- **K-factor by tournament tier**: 60 (World Cup finals), 50 (continental finals +
  intercontinental), 40 (WC/continental qualifiers + major tournaments), 30 (other
  tournaments), 20 (friendlies).
- **Goal-difference multiplier**: 1.0 for a 1-goal margin, 1.5 for 2, then
  `(11 + N) / 8` for N ≥ 3.
- **Home advantage**: +100 Elo for the home side; 0 for matches on neutral ground.

Sanity check on the current run (2026-06-11): top 10 are Spain 2182, Argentina 2169,
France 2090, England 2050, Brazil 2048, Colombia 2044, Ecuador 2009, Portugal 2007,
Japan 1986, Morocco 1976 — directionally consistent with public Elo tables.

## Match Model (W/D/L)

A scikit-learn **GradientBoostingClassifier** (n_estimators=200, learning_rate=0.05,
max_depth=3, subsample=0.8) trained on 15,812 internationals from 2010+ to predict
home-win / draw / away-win.

**Features**: `elo_diff`, `neutral`, `host_flag`, `conf_same` (same confederation),
`importance` (K-factor tier), `squad_value_diff`, `star_power_diff`, `top5_diff`
(top-5-league player count), `climate_mismatch_diff`.

**Acceptance gate**: the GBM must beat an Elo-only logistic baseline in 5-fold CV
log-loss. Current run: baseline 0.8968, decision tree (depth 5, used for the explainable
rules section of `top8.md`) 0.9221, **GBM 0.8924** — gate passed. The margin is small,
which is expected: Elo difference carries most of the signal in international football.

## Monte Carlo Tournament Simulation

20,000 simulations (`config.yaml: simulation.n_sims`) of the full official 2026 format,
implemented in `src/tournament.py`:

1. **Pairwise probability cache.** Before simulating, W/D/L probabilities are precomputed
   for every team pair (with alpha Elo offsets applied to effective Elo). The simulation
   loop is pure table lookups — no per-sim model calls.
2. **Played matches are pinned.** `fetch_played_results()` scrapes Wikipedia group pages
   for confirmed scores; those matches are fixed in every simulation, so mid-tournament
   re-runs condition on reality.
3. **Group stage.** Each unplayed match samples an outcome from the cached W/D/L
   distribution. Scorelines are sampled from realistic margin distributions (win margins:
   ~55% one goal, ~30% two, ~15% three-plus; draws: ~45% 0-0, ~40% 1-1, ~15% 2-2) so
   goal-based tiebreakers behave sensibly.
4. **Standings + tiebreakers.** The full official chain: points → head-to-head points/GD/
   goals among tied teams → overall GD → overall goals → fair play → FIFA ranking → drawing
   of lots (random).
5. **Third-place qualification.** The 8 best third-placed teams (of 12) advance; their R32
   slots come from FIFA's official 495-combination assignment table (Annex C).
6. **Knockouts (R32 → R16 → QF).** Each tie samples from the pairwise cache; a sampled
   draw resolves with an Elo-weighted coin flip,
   `p(home) = 0.5 + elo_diff/4000`, clipped to [0.35, 0.65] (`config.yaml: knockout`) —
   a deliberately crude stand-in for extra time + penalties, where the stronger team has
   only a modest edge.

`P_sim(team)` = fraction of the 20,000 simulations in which the team reaches the
quarterfinal. The simulation is seeded (seed 42) so alpha-on vs. alpha-off runs are
exactly matched.

## Market Ensemble

Kalshi lists a **direct per-team "reach the quarterfinal" market** (event
`KXWCROUND-26QUAR`, 48 markets), which is exactly the target variable — no bracket math
needed on the market side.

```
P_final(reach QF) = 0.6 · P_sim + 0.4 · P_kalshi
```

Weights live in `config.yaml: ensemble`. Probability handling on the Kalshi side:

- Mutually-exclusive sets are normalized to remove overround: champion markets sum to 1.0.
- **Reach-round markets are NOT normalized** — they are independent yes/no contracts
  (exactly 8 of 48 teams reach the QF, so the column sums to ≈ 8, currently 8.59 raw,
  reflecting market overround that we accept rather than redistribute).
- Per team: bid/ask midpoint preferred, last price as fallback, recorded in
  `liquidity_flag`. A team with no usable quote falls back to `P_sim` only and is flagged
  in the output table.

The model and the market disagree most where the model trusts Elo/squad fundamentals and
the market prices narrative (e.g. USA: P_sim 0.089 vs. P_kalshi 0.245 — host hype or a
real host effect the features under-weight). The top-5 disagreements are listed in
`output/top8.md`.

## Alpha Signals (Outlier Layer)

A capped per-team Elo offset built from unconventional signals, applied to effective Elo
in the pairwise cache (so it moves both the GBM features and the knockout coin flip):

```
alpha_elo_offset = clip( Σᵢ wᵢ · sᵢ , ±50 Elo )       # cap = half the home advantage
```

| Signal | Weight (Elo/unit) | Source | Current reach |
|--------|------------------|--------|---------------|
| Travel/rest burden | 10 | Computed from schedule.json (haversine + rest days + tz shifts) | 48/48 teams, max 10 Elo |
| Club-season fatigue | 15 | 2025-26 club workload research | 35/48, max 6 Elo |
| Diaspora crowd support | 15 | Census/ACS metro data per actual host cities; forced 0 for hosts | 45/48, max 2.7 Elo |
| Referee/host bias | 10 | Sutter & Kocher 2004; Nevill et al. 2002 — non-zero only for USA/Canada/Mexico | 3/48, max 1.5 Elo |
| FIFA politics/funding | 10 | Researched and **honestly scored 0 for all 48 teams** — no citable match-level mechanism survived the evidence bar | 0/48 |

Each raw signal is scaled to [-1, 1] before weighting. Research evidence and the 10
explicitly **rejected** speculative claims are documented in
`docs/research/alpha-politics-referee.md` and `docs/research/alpha-crowd-fatigue.md`.

**Sensitivity result** (matched seed-42 runs, `docs/research/alpha-sensitivity.md`):
the predicted top-8 **set is unchanged** by alpha. Biggest movers are ±0.02 in P_sim
(Belgium/England down, Mexico/Argentina up), diluted to 60% in P_final by the Kalshi
blend. The layer is kept because it is cheap, capped, and documented — not because it
changes the headline.

## Known Limitations

- **Draw model is coarse.** W/D/L probabilities come from one GBM; no bivariate Poisson
  or score-level model. Scorelines are sampled from fixed margin distributions.
- **Knockout coin flip is crude.** Extra time and penalties are near-coin-flips by design
  (clip [0.35, 0.65]); penalty-taking skill is not modeled.
- **Squad features are point-in-time estimates** (June 2026 Transfermarkt-based values,
  subjective 0–10 star-power scores — see `SOURCES.md` methodology notes).
- **Market overround** in the reach-QF column is accepted, not corrected (sum 8.59 vs.
  theoretical 8.0) — it slightly inflates `P_kalshi` for every team.
- **Weather effects beyond ~June 25 use climatology**, not forecasts, at build time;
  re-running `make update` rolls the real-forecast window forward.
