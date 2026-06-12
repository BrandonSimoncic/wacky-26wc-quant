# 2026 FIFA World Cup — Top 8 Quarterfinalist Predictions

## Model Performance (5-fold CV Log-Loss)

| Model | CV Log-Loss |
|-------|-------------|
| Elo-only Baseline | 0.8968 |
| Decision Tree (max_depth=5) | 0.9221 |
| Gradient Boosting (scoring model) | 0.8924 |
| GBM beats baseline? | YES |

## Ranked 48-Team Table (Top 8 Highlighted)

| Rank | Team | P_sim | P_kalshi | P_final(reach QF) | Kalshi Used |
|------|------|-------|----------|-------------------|-------------|
| 1 | Spain **[TOP 8]** | 0.563 | 0.595 | 0.576 | Yes |
| 2 | Argentina **[TOP 8]** | 0.598 | 0.515 | 0.565 | Yes |
| 3 | France **[TOP 8]** | 0.492 | 0.575 | 0.525 | Yes |
| 4 | England **[TOP 8]** | 0.415 | 0.555 | 0.471 | Yes |
| 5 | Brazil **[TOP 8]** | 0.409 | 0.475 | 0.436 | Yes |
| 6 | Portugal **[TOP 8]** | 0.320 | 0.515 | 0.398 | Yes |
| 7 | Netherlands **[TOP 8]** | 0.312 | 0.405 | 0.349 | Yes |
| 8 | Germany **[TOP 8]** | 0.294 | 0.385 | 0.331 | Yes |
| 9 | Colombia | 0.347 | 0.305 | 0.330 | Yes |
| 10 | Belgium | 0.279 | 0.355 | 0.309 | Yes |
| 11 | Mexico | 0.265 | 0.275 | 0.269 | Yes |
| 12 | Norway | 0.239 | 0.305 | 0.265 | Yes |
| 13 | Japan | 0.279 | 0.215 | 0.253 | Yes |
| 14 | Türkiye | 0.274 | 0.210 | 0.248 | Yes |
| 15 | Morocco | 0.260 | 0.205 | 0.238 | Yes |
| 16 | Switzerland | 0.236 | 0.235 | 0.235 | Yes |
| 17 | Ecuador | 0.248 | 0.165 | 0.215 | Yes |
| 18 | Uruguay | 0.209 | 0.215 | 0.211 | Yes |
| 19 | Croatia | 0.178 | 0.195 | 0.185 | Yes |
| 20 | Korea Republic | 0.201 | 0.095 | 0.158 | Yes |
| 21 | Canada | 0.155 | 0.155 | 0.155 | Yes |
| 22 | USA | 0.089 | 0.245 | 0.152 | Yes |
| 23 | Senegal | 0.148 | 0.135 | 0.143 | Yes |
| 24 | Paraguay | 0.129 | 0.090 | 0.113 | Yes |
| 25 | Australia | 0.134 | 0.055 | 0.102 | Yes |
| 26 | Austria | 0.094 | 0.115 | 0.102 | Yes |
| 27 | Côte d'Ivoire | 0.078 | 0.115 | 0.093 | Yes |
| 28 | IR Iran | 0.115 | 0.055 | 0.091 | Yes |
| 29 | Egypt | 0.090 | 0.085 | 0.088 | Yes |
| 30 | Scotland | 0.071 | 0.085 | 0.076 | Yes |
| 31 | Algeria | 0.072 | 0.075 | 0.073 | Yes |
| 32 | Czechia | 0.060 | 0.085 | 0.070 | Yes |
| 33 | Sweden | 0.033 | 0.095 | 0.058 | Yes |
| 34 | Panama | 0.067 | 0.015 | 0.046 | Yes |
| 35 | DR Congo | 0.034 | 0.045 | 0.038 | Yes |
| 36 | Bosnia and Herzegovina | 0.023 | 0.055 | 0.036 | Yes |
| 37 | Ghana | 0.010 | 0.055 | 0.028 | Yes |
| 38 | Uzbekistan | 0.036 | 0.015 | 0.028 | Yes |
| 39 | South Africa | 0.020 | 0.035 | 0.026 | Yes |
| 40 | Tunisia | 0.017 | 0.025 | 0.020 | Yes |
| 41 | Jordan | 0.021 | 0.015 | 0.019 | Yes |
| 42 | New Zealand | 0.020 | 0.015 | 0.018 | Yes |
| 43 | Saudi Arabia | 0.013 | 0.025 | 0.018 | Yes |
| 44 | Cabo Verde | 0.015 | 0.015 | 0.015 | Yes |
| 45 | Haiti | 0.010 | 0.020 | 0.014 | Yes |
| 46 | Qatar | 0.012 | 0.015 | 0.013 | Yes |
| 47 | Curaçao | 0.009 | 0.020 | 0.013 | Yes |
| 48 | Iraq | 0.008 | 0.010 | 0.009 | Yes |

## Decision Tree Rules (max_depth=5, for office interpretability)

```
|--- elo_diff <= -1.67
|   |--- elo_diff <= -234.03
|   |   |--- elo_diff <= -423.90
|   |   |   |--- elo_diff <= -585.94
|   |   |   |   |--- importance_f <= 25.00
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- importance_f >  25.00
|   |   |   |   |   |--- class: 1
|   |   |   |--- elo_diff >  -585.94
|   |   |   |   |--- importance_f <= 55.00
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- importance_f >  55.00
|   |   |   |   |   |--- class: 2
|   |   |--- elo_diff >  -423.90
|   |   |   |--- neutral_f <= 0.50
|   |   |   |   |--- elo_diff <= -320.16
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- elo_diff >  -320.16
|   |   |   |   |   |--- class: 1
|   |   |   |--- neutral_f >  0.50
|   |   |   |   |--- elo_diff <= -388.30
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- elo_diff >  -388.30
|   |   |   |   |   |--- class: 1
|   |--- elo_diff >  -234.03
|   |   |--- elo_diff <= -110.08
|   |   |   |--- neutral_f <= 0.50
|   |   |   |   |--- squad_value_diff <= -322.50
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- squad_value_diff >  -322.50
|   |   |   |   |   |--- class: 1
|   |   |   |--- neutral_f >  0.50
|   |   |   |   |--- climate_mismatch_diff <= 10.03
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- climate_mismatch_diff >  10.03
|   |   |   |   |   |--- class: 0
|   |   |--- elo_diff >  -110.08
|   |   |   |--- neutral_f <= 0.50
|   |   |   |   |--- elo_diff <= -64.95
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- elo_diff >  -64.95
|   |   |   |   |   |--- class: 2
|   |   |   |--- neutral_f >  0.50
|   |   |   |   |--- top5_diff <= -5.50
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- top5_diff >  -5.50
|   |   |   |   |   |--- class: 1
|--- elo_diff >  -1.67
|   |--- elo_diff <= 189.43
|   |   |--- neutral_f <= 0.50
|   |   |   |--- squad_value_diff <= -7.50
|   |   |   |   |--- star_power_diff <= -1.75
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- star_power_diff >  -1.75
|   |   |   |   |   |--- class: 1
|   |   |   |--- squad_value_diff >  -7.50
|   |   |   |   |--- elo_diff <= 63.21
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- elo_diff >  63.21
|   |   |   |   |   |--- class: 2
|   |   |--- neutral_f >  0.50
|   |   |   |--- elo_diff <= 65.75
|   |   |   |   |--- squad_value_diff <= 240.00
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- squad_value_diff >  240.00
|   |   |   |   |   |--- class: 2
|   |   |   |--- elo_diff >  65.75
|   |   |   |   |--- climate_mismatch_diff <= -21.45
|   |   |   |   |   |--- class: 1
|   |   |   |   |--- climate_mismatch_diff >  -21.45
|   |   |   |   |   |--- class: 2
|   |--- elo_diff >  189.43
|   |   |--- elo_diff <= 336.63
|   |   |   |--- star_power_diff <= -0.25
|   |   |   |   |--- elo_diff <= 280.60
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- elo_diff >  280.60
|   |   |   |   |   |--- class: 0
|   |   |   |--- star_power_diff >  -0.25
|   |   |   |   |--- neutral_f <= 0.50
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- neutral_f >  0.50
|   |   |   |   |   |--- class: 2
|   |   |--- elo_diff >  336.63
|   |   |   |--- elo_diff <= 474.44
|   |   |   |   |--- elo_diff <= 473.60
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- elo_diff >  473.60
|   |   |   |   |   |--- class: 0
|   |   |   |--- elo_diff >  474.44
|   |   |   |   |--- importance_f <= 35.00
|   |   |   |   |   |--- class: 2
|   |   |   |   |--- importance_f >  35.00
|   |   |   |   |   |--- class: 2

```

## Top-5 Model vs Market Disagreements

| Team | P_sim | P_kalshi | Disagreement | Model says |
|------|-------|----------|--------------|------------|
| Portugal | 0.320 | 0.515 | 0.195 | market HIGHER |
| USA | 0.089 | 0.245 | 0.155 | market HIGHER |
| England | 0.415 | 0.555 | 0.140 | market HIGHER |
| Korea Republic | 0.201 | 0.095 | 0.106 | model HIGHER |
| Netherlands | 0.312 | 0.405 | 0.093 | market HIGHER |

## Weather Hot-Takes

- **Biggest heat shock (venue much hotter than home norm, top 3):** Sweden, Uruguay, Netherlands — these teams come from cool climates; expect the heat to be a real factor in their matches.
- **Biggest cold shock (venue cooler than home norm, top 3):** Iraq, Qatar, Egypt — these teams train in extreme heat and may find cooler venues unexpectedly comfortable.
- **Highest absolute heat exposure (top 3):** Sweden, Japan, Netherlands — play at the hottest venues; hydration and rotation depth will matter most here.
- Kalshi data present for all 48 teams — no P_sim fallback needed.

## Outlier Alpha Signals

Part-2 adjustment layer: each signal scaled to [-1, 1] (diaspora [0, 1], a positive-only crowd bonus), weighted per `config.yaml`, summed and clipped to ±50 Elo, then applied to effective Elo in the pairwise probability cache. Hosts (USA/Mexico/Canada) get **no diaspora/home edge** by design decision. Note: alpha flows only into P_sim; the 60/40 Kalshi blend dilutes its effect on P_final. Sources: `docs/research/alpha-politics-referee.md`, `docs/research/alpha-crowd-fatigue.md`, `docs/research/alpha-sensitivity.md`.

### What each signal measures

- **FIFA politics/funding** — federation political/funding edges; the evidence bar required a citable match-level mechanism (`alpha-politics-referee.md`).
- **Referee bias** — structural officiating tendencies from the crowd-influence literature (Sutter & Kocher 2004; Nevill et al. 2002), applied to hosts only.
- **Club-season fatigue** — core-XI 2025-26 club minutes load (Transfermarkt/league data, `alpha-crowd-fatigue.md`).
- **Travel/rest burden** — haversine km between group fixture cities + rest days + timezone shifts, computed deterministically from `schedule.json`.
- **Diaspora crowd support** — expected crowd share from census/ACS metro ancestry data for each team's actual group host cities.

### Per-signal impact

| Signal family | Teams non-zero | Max \|Elo contribution\| |
|---------------|----------------|--------------------------|
| FIFA politics/funding | 0/48 | 0.0 |
| Referee bias | 3/48 | 1.5 |
| Club-season fatigue | 35/48 | 6.0 |
| Travel/rest burden | 48/48 | 10.0 |
| Diaspora crowd support | 45/48 | 2.7 |

- **FIFA politics/funding came back all-zero under the evidence bar** — no citable quantitative basis was found, so it contributes nothing to the model (documented in the research docs rather than fabricated).

### Largest offsets (top 12 by |alpha_elo_offset|)

| Team | s_fifa | s_ref | s_fatigue | s_travel | s_diaspora | Elo offset |
|------|--------|-------|-----------|----------|------------|------------|
| Australia | 0.00 | 0.00 | 0.10 | 1.00 | 0.05 | +12.2 |
| England | 0.00 | 0.00 | -0.20 | -1.00 | 0.05 | -12.2 |
| Mexico | 0.00 | 0.05 | 0.10 | 1.00 | 0.00 | +12.0 |
| Paraguay | 0.00 | 0.00 | 0.05 | 1.00 | 0.05 | +11.5 |
| Colombia | 0.00 | 0.00 | -0.25 | -1.00 | 0.18 | -11.1 |
| Austria | 0.00 | 0.00 | -0.15 | -0.94 | 0.05 | -10.9 |
| Korea Republic | 0.00 | 0.00 | 0.00 | 1.00 | 0.05 | +10.8 |
| Egypt | 0.00 | 0.00 | 0.00 | 1.00 | 0.05 | +10.8 |
| Croatia | 0.00 | 0.00 | -0.05 | -1.00 | 0.05 | -10.0 |
| Algeria | 0.00 | 0.00 | 0.00 | -1.00 | 0.05 | -9.2 |
| Bosnia and Herzegovina | 0.00 | 0.00 | 0.00 | -1.00 | 0.05 | -9.2 |
| DR Congo | 0.00 | 0.00 | 0.00 | -1.00 | 0.07 | -8.9 |

### Top movers vs no-alpha baseline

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
