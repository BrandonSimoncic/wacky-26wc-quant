"""
wc26-top8 alpha reporting — markdown sections for top8.md and the sensitivity doc.

Entrypoint:  python -m src.alpha_report sensitivity
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

_ROOT = Path(__file__).parent.parent
_DATA = _ROOT / "data"
_OUTPUT = _ROOT / "output"

# (label, component column, weight key) per signal family.
_FAMILIES = [
    ("FIFA politics/funding", "s_fifa", "fifa_political_edge"),
    ("Referee bias", "s_ref", "ref_bias_edge"),
    ("Club-season fatigue", "s_fatigue", "fatigue"),
    ("Travel/rest burden", "s_travel", "travel"),
    ("Diaspora crowd support", "s_diaspora", "diaspora"),
]

# What each signal measures + one-line evidence basis (plan Task 6 section spec).
_FAMILY_DESCRIPTIONS = [
    "- **FIFA politics/funding** — federation political/funding edges; the evidence "
    "bar required a citable match-level mechanism (`alpha-politics-referee.md`).",
    "- **Referee bias** — structural officiating tendencies from the crowd-influence "
    "literature (Sutter & Kocher 2004; Nevill et al. 2002), applied to hosts only.",
    "- **Club-season fatigue** — core-XI 2025-26 club minutes load "
    "(Transfermarkt/league data, `alpha-crowd-fatigue.md`).",
    "- **Travel/rest burden** — haversine km between group fixture cities + rest "
    "days + timezone shifts, computed deterministically from `schedule.json`.",
    "- **Diaspora crowd support** — expected crowd share from census/ACS metro "
    "ancestry data for each team's actual group host cities.",
]


def _per_signal_impact_lines(alpha_df: pd.DataFrame, cfg: dict) -> list[str]:
    """Per-family non-zero team count + max |Elo contribution|; flags all-zero families."""
    weights = cfg["alpha"]["weights"]
    n = len(alpha_df)
    lines = [
        "| Signal family | Teams non-zero | Max \\|Elo contribution\\| |",
        "|---------------|----------------|--------------------------|",
    ]
    callouts = []
    for label, col, wkey in _FAMILIES:
        contrib = weights[wkey] * alpha_df[col]
        nonzero = int((alpha_df[col] != 0).sum())
        lines.append(f"| {label} | {nonzero}/{n} | {contrib.abs().max():.1f} |")
        if nonzero == 0:
            callouts.append(
                f"- **{label} came back all-zero under the evidence bar** — no citable "
                "quantitative basis was found, so it contributes nothing to the model "
                "(documented in the research docs rather than fabricated)."
            )
    return lines + [""] + callouts


def alpha_report_lines(
    alpha_df: pd.DataFrame,
    cfg: dict,
    baseline_df: pd.DataFrame | None,
    results_df: pd.DataFrame,
) -> list[str]:
    """Build the 'Outlier Alpha Signals' markdown section for top8.md."""
    lines = ["## Outlier Alpha Signals", ""]
    lines.append(
        "Part-2 adjustment layer: each signal scaled to [-1, 1] (diaspora [0, 1], a "
        "positive-only crowd bonus), weighted per `config.yaml`, summed and clipped to "
        f"±{cfg['alpha']['cap_elo']} Elo, then applied to effective Elo in the pairwise "
        "probability cache. Hosts (USA/Mexico/Canada) get **no diaspora/home edge** by "
        "design decision. Note: alpha flows only into P_sim; the 60/40 Kalshi blend "
        "dilutes its effect on P_final. Sources: `docs/research/alpha-politics-referee.md`, "
        "`docs/research/alpha-crowd-fatigue.md`, `docs/research/alpha-sensitivity.md`."
    )
    lines.append("")
    lines.append("### What each signal measures")
    lines.append("")
    lines.extend(_FAMILY_DESCRIPTIONS)
    lines.append("")
    lines.append("### Per-signal impact")
    lines.append("")
    lines.extend(_per_signal_impact_lines(alpha_df, cfg))
    lines.append("")

    lines.append("### Largest offsets (top 12 by |alpha_elo_offset|)")
    lines.append("")
    lines.append("| Team | s_fifa | s_ref | s_fatigue | s_travel | s_diaspora | Elo offset |")
    lines.append("|------|--------|-------|-----------|----------|------------|------------|")
    top = alpha_df.reindex(
        alpha_df["alpha_elo_offset"].abs().sort_values(ascending=False).index
    ).head(12)
    for _, r in top.iterrows():
        lines.append(
            f"| {r['team']} | {r['s_fifa']:.2f} | {r['s_ref']:.2f} | {r['s_fatigue']:.2f} "
            f"| {r['s_travel']:.2f} | {r['s_diaspora']:.2f} | {r['alpha_elo_offset']:+.1f} |"
        )
    lines.append("")

    if baseline_df is not None:
        lines.append("### Top movers vs no-alpha baseline")
        lines.append("")
        lines.extend(_movers_table_lines(results_df, baseline_df, top_n=10))
    else:
        lines.append(
            "_No-alpha baseline not found (`output/results_no_alpha.csv`) — run "
            "`python -m src.model run --no-alpha` first to enable the movers table._"
        )
    lines.append("")
    return lines


def _movers_table_lines(
    results_df: pd.DataFrame, baseline_df: pd.DataFrame, top_n: int
) -> list[str]:
    merged = results_df.merge(baseline_df, on="team", suffixes=("", "_base"))
    merged["d_sim"] = merged["p_sim"] - merged["p_sim_base"]
    merged["d_final"] = merged["p_final"] - merged["p_final_base"]
    movers = merged.reindex(
        merged["d_final"].abs().sort_values(ascending=False).index
    ).head(top_n)
    lines = [
        "| Team | ΔP_sim | ΔP_final |",
        "|------|--------|----------|",
    ]
    for _, r in movers.iterrows():
        lines.append(f"| {r['team']} | {r['d_sim']:+.3f} | {r['d_final']:+.3f} |")
    return lines


def sensitivity_report_lines(
    results_df: pd.DataFrame,
    baseline_df: pd.DataFrame,
    alpha_df: pd.DataFrame,
    cfg: dict,
) -> list[str]:
    """Build docs/research/alpha-sensitivity.md content."""
    lines = ["# Alpha Sensitivity Analysis — alpha on vs off", ""]
    lines.append(
        "Both runs use the same fixed seed (42, set in `src/model.py:run()`), so every "
        "ΔP below is attributable to the alpha offsets, not Monte Carlo noise. Alpha "
        "flows only into P_sim; P_final = 0.6·P_sim + 0.4·P_kalshi, so ΔP_final is the "
        "diluted, published impact. The diaspora signal is positive-only ([0, 1] crowd "
        "bonus) and forced to 0 for hosts USA/Mexico/Canada by design. Full per-team "
        "P values for both runs: `output/results.csv` (alpha on) and "
        "`output/results_no_alpha.csv` (baseline)."
    )
    lines.append("")

    def _top8(df: pd.DataFrame) -> list[str]:
        return list(df.sort_values("p_final", ascending=False).head(8)["team"])

    t8_on, t8_off = _top8(results_df), _top8(baseline_df)
    lines.append(f"**Top 8 (alpha ON):** {', '.join(t8_on)}")
    lines.append("")
    lines.append(f"**Top 8 (alpha OFF):** {', '.join(t8_off)}")
    lines.append("")
    joined, dropped = set(t8_on) - set(t8_off), set(t8_off) - set(t8_on)
    if len(joined) != 0 or len(dropped) != 0:
        lines.append(
            f"**Membership change:** IN: {', '.join(sorted(joined)) or '—'} | "
            f"OUT: {', '.join(sorted(dropped)) or '—'}"
        )
    else:
        lines.append("**Membership change:** none — alpha shifted probabilities, not the top-8 set.")
    lines.append("")

    lines.append("## Top movers (ΔP_sim and ΔP_final)")
    lines.append("")
    lines.extend(_movers_table_lines(results_df, baseline_df, top_n=10))
    lines.append("")
    lines.append("## Per-signal impact")
    lines.append("")
    lines.extend(_per_signal_impact_lines(alpha_df, cfg))
    lines.append("")
    return lines


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "sensitivity":
        import yaml
        with open(_ROOT / "config.yaml", encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
        results = pd.read_csv(_OUTPUT / "results.csv")
        baseline = pd.read_csv(_OUTPUT / "results_no_alpha.csv")
        alpha_df = pd.read_csv(_DATA / "alpha_features.csv")
        out = _ROOT / "docs" / "research" / "alpha-sensitivity.md"
        out.write_text(
            "\n".join(sensitivity_report_lines(results, baseline, alpha_df, cfg)),
            encoding="utf-8",
        )
        print(f"Wrote {out}")
    else:
        print("Usage: python -m src.alpha_report sensitivity")
        sys.exit(1)


if __name__ == "__main__":
    main()
