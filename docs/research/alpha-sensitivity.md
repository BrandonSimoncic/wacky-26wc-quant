# Alpha Sensitivity Analysis — alpha on vs off

Both runs use the same fixed seed (42, set in `src/model.py:run()`), so every ΔP below is attributable to the alpha offsets, not Monte Carlo noise. Alpha flows only into P_sim; P_final = 0.6·P_sim + 0.4·P_kalshi, so ΔP_final is the diluted, published impact. The diaspora signal is positive-only ([0, 1] crowd bonus) and forced to 0 for hosts USA/Mexico/Canada by design. Full per-team P values for both runs: `output/results.csv` (alpha on) and `output/results_no_alpha.csv` (baseline).

**Top 8 (alpha ON):** Spain, Argentina, France, England, Brazil, Portugal, Netherlands, Germany

**Top 8 (alpha OFF):** Spain, Argentina, France, England, Brazil, Portugal, Netherlands, Germany

**Membership change:** none — alpha shifted probabilities, not the top-8 set.

## Top movers (ΔP_sim and ΔP_final)

| Team | ΔP_sim | ΔP_final |
|------|--------|----------|
| Belgium | -0.025 | -0.015 |
| England | -0.024 | -0.015 |
| Argentina | +0.018 | +0.011 |
| Germany | -0.017 | -0.010 |
| Mexico | +0.017 | +0.010 |
| Portugal | -0.015 | -0.009 |
| Panama | +0.014 | +0.009 |
| Korea Republic | +0.012 | +0.007 |
| Uruguay | -0.012 | -0.007 |
| Ecuador | -0.011 | -0.007 |

## Per-signal impact

| Signal family | Teams non-zero | Max \|Elo contribution\| |
|---------------|----------------|--------------------------|
| FIFA politics/funding | 0/48 | 0.0 |
| Referee bias | 3/48 | 1.5 |
| Club-season fatigue | 35/48 | 6.0 |
| Travel/rest burden | 48/48 | 10.0 |
| Diaspora crowd support | 45/48 | 2.7 |

- **FIFA politics/funding came back all-zero under the evidence bar** — no citable quantitative basis was found, so it contributes nothing to the model (documented in the research docs rather than fabricated).
