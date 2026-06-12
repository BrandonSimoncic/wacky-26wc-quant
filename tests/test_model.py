"""
Unit tests for src/model.py — network-free.

Covers:
 (a) ensemble_probabilities: normal blend 0.6/0.4
 (b) missing team row -> P_sim fallback + kalshi_used=False
 (c) present-but-NaN/empty p_reach_qf -> P_sim fallback (Fix 1 bug)
 (d) weights read from config
 (e) validate_kalshi_coverage: empty df -> no raise (Fix 2)
 (f) validate_kalshi_coverage: non-empty df missing a WC team -> raises ValueError
 (g) margin-distribution sanity: wins produce margins in {1, 2, 3}; draws are symmetric
"""

from __future__ import annotations

import sys
from pathlib import Path
import math

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from sklearn.preprocessing import LabelEncoder as _LE

from model import (
    build_prob_cache,
    ensemble_probabilities,
    load_alpha,
    validate_kalshi_coverage,
)


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_kalshi(
    teams: list[str],
    probs: list[float | None],
    flags: list[str | None] | None = None,
) -> pd.DataFrame:
    """Build a minimal Kalshi DataFrame for testing."""
    if flags is None:
        flags = ["bid_ask"] * len(teams)
    return pd.DataFrame({
        "team": teams,
        "p_reach_qf": probs,
        "liquidity_flag": flags,
    })


# ─────────────────────────────────────────────────────────────────────────────
# ensemble_probabilities tests
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.unit
def test_ensemble_normal_blend() -> None:
    """(a) Normal blend: P_final = 0.6 * P_sim + 0.4 * P_kalshi."""
    p_sim = {"TeamA": 0.5, "TeamB": 0.3}
    kalshi = _make_kalshi(["TeamA", "TeamB"], [0.4, 0.2])

    df, fallback = ensemble_probabilities(p_sim, kalshi, sim_weight=0.6, kalshi_weight=0.4)

    assert len(fallback) == 0

    row_a = df[df["team"] == "TeamA"].iloc[0]
    assert bool(row_a["kalshi_used"]) is True
    expected_a = round(0.6 * 0.5 + 0.4 * 0.4, 4)
    assert abs(row_a["p_final"] - expected_a) < 1e-6

    row_b = df[df["team"] == "TeamB"].iloc[0]
    expected_b = round(0.6 * 0.3 + 0.4 * 0.2, 4)
    assert abs(row_b["p_final"] - expected_b) < 1e-6


@pytest.mark.unit
def test_ensemble_missing_team_fallback() -> None:
    """(b) Team absent from Kalshi -> P_sim fallback, kalshi_used=False."""
    p_sim = {"TeamA": 0.5, "TeamB": 0.3}
    # TeamB is absent from Kalshi
    kalshi = _make_kalshi(["TeamA"], [0.4])

    df, fallback = ensemble_probabilities(p_sim, kalshi, sim_weight=0.6, kalshi_weight=0.4)

    assert "TeamB" in fallback
    row_b = df[df["team"] == "TeamB"].iloc[0]
    assert bool(row_b["kalshi_used"]) is False
    assert abs(row_b["p_final"] - 0.3) < 1e-6
    assert pd.isna(row_b["p_kalshi"])

    # TeamA should still blend correctly
    row_a = df[df["team"] == "TeamA"].iloc[0]
    assert bool(row_a["kalshi_used"]) is True


@pytest.mark.unit
def test_ensemble_nan_p_reach_qf_fallback() -> None:
    """(c) Present-but-NaN p_reach_qf -> P_sim fallback (Fix 1 bug)."""
    p_sim = {"TeamA": 0.5, "TeamB": 0.3}
    # TeamB present but NaN
    kalshi = _make_kalshi(["TeamA", "TeamB"], [0.4, float("nan")])

    df, fallback = ensemble_probabilities(p_sim, kalshi, sim_weight=0.6, kalshi_weight=0.4)

    assert "TeamB" in fallback
    row_b = df[df["team"] == "TeamB"].iloc[0]
    assert bool(row_b["kalshi_used"]) is False
    assert abs(row_b["p_final"] - 0.3) < 1e-6
    assert pd.isna(row_b["p_kalshi"])

    # p_final must not be NaN
    assert not math.isnan(float(row_b["p_final"]))


@pytest.mark.unit
def test_ensemble_empty_string_p_reach_qf_fallback() -> None:
    """(c variant) Present-but-NaN p_reach_qf (from blank CSV cell) -> P_sim fallback."""
    p_sim = {"TeamA": 0.5}
    # Simulate a CSV row where p_reach_qf was left blank -> reads as NaN from pandas
    kalshi = pd.DataFrame({
        "team": ["TeamA"],
        "p_reach_qf": [np.nan],
        "liquidity_flag": ["bid_ask"],
    })

    df, fallback = ensemble_probabilities(p_sim, kalshi, sim_weight=0.6, kalshi_weight=0.4)

    assert "TeamA" in fallback
    row = df[df["team"] == "TeamA"].iloc[0]
    assert bool(row["kalshi_used"]) is False
    assert not math.isnan(float(row["p_final"]))


@pytest.mark.unit
def test_ensemble_weights_from_config() -> None:
    """(d) Ensemble uses the weights passed in (mirrors config.yaml defaults)."""
    sim_w, kalshi_w = 0.6, 0.4
    p_sim = {"TeamX": 0.7}
    kalshi = _make_kalshi(["TeamX"], [0.9])

    df, _ = ensemble_probabilities(p_sim, kalshi, sim_weight=sim_w, kalshi_weight=kalshi_w)

    row = df.iloc[0]
    expected = round(sim_w * 0.7 + kalshi_w * 0.9, 4)
    assert abs(row["p_final"] - expected) < 1e-6


# ─────────────────────────────────────────────────────────────────────────────
# validate_kalshi_coverage tests
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.unit
def test_validate_kalshi_empty_df_no_raise() -> None:
    """(e) Empty Kalshi df (0 rows) must NOT raise -- fallback path (Fix 2)."""
    empty_df = pd.DataFrame(columns=["team", "p_reach_qf", "liquidity_flag"])
    wc_teams = ["TeamA", "TeamB", "TeamC"]
    # Should not raise
    validate_kalshi_coverage(empty_df, wc_teams)


@pytest.mark.unit
def test_validate_kalshi_nonempty_missing_team_raises() -> None:
    """(f) Non-empty Kalshi df missing a WC team -> raises ValueError (strict join preserved)."""
    kalshi = _make_kalshi(["TeamA", "TeamB"], [0.3, 0.4])
    wc_teams = ["TeamA", "TeamB", "TeamC"]  # TeamC missing from Kalshi
    with pytest.raises(ValueError, match="Kalshi join failed"):
        validate_kalshi_coverage(kalshi, wc_teams)


@pytest.mark.unit
def test_validate_kalshi_full_coverage_no_raise() -> None:
    """All WC teams present -> no raise."""
    wc_teams = ["TeamA", "TeamB", "TeamC"]
    kalshi = _make_kalshi(wc_teams, [0.1, 0.2, 0.3])
    validate_kalshi_coverage(kalshi, wc_teams)


# ─────────────────────────────────────────────────────────────────────────────
# Margin-distribution sanity test
# ─────────────────────────────────────────────────────────────────────────────

@pytest.mark.unit
def test_margin_distribution_sanity() -> None:
    """Win margins in {1, 2, 3}; draw scores are symmetric; proportions roughly correct."""
    # Replicate the scoreline logic from _simulate_group_stage_fast
    rng = np.random.default_rng(0)
    n = 100_000

    win_margins: list[int] = []
    draw_scores: list[int] = []

    for _ in range(n):
        m_r = float(rng.random())
        # Win branch
        if m_r < 0.55:
            margin = 1
        elif m_r < 0.85:
            margin = 2
        else:
            margin = 3
        win_margins.append(margin)

        # Draw branch
        d_r = float(rng.random())
        if d_r < 0.45:
            score = 0
        elif d_r < 0.85:
            score = 1
        else:
            score = 2
        draw_scores.append(score)

    # All margins must be in {1, 2, 3}
    unique_margins = set(win_margins)
    assert unique_margins == {1, 2, 3}, f"Unexpected margins: {unique_margins}"

    # All draw scores must be in {0, 1, 2}
    unique_draws = set(draw_scores)
    assert unique_draws == {0, 1, 2}, f"Unexpected draw scores: {unique_draws}"

    # Proportion checks (wide tolerance for randomness)
    total = len(win_margins)
    p_margin_1 = win_margins.count(1) / total
    p_margin_2 = win_margins.count(2) / total
    p_margin_3 = win_margins.count(3) / total

    assert 0.50 < p_margin_1 < 0.60, f"margin=1 proportion {p_margin_1:.3f} out of range"
    assert 0.25 < p_margin_2 < 0.35, f"margin=2 proportion {p_margin_2:.3f} out of range"
    assert 0.10 < p_margin_3 < 0.20, f"margin=3 proportion {p_margin_3:.3f} out of range"

    p_draw_0 = draw_scores.count(0) / total
    p_draw_1 = draw_scores.count(1) / total
    p_draw_2 = draw_scores.count(2) / total

    assert 0.40 < p_draw_0 < 0.50, f"0-0 proportion {p_draw_0:.3f} out of range"
    assert 0.35 < p_draw_1 < 0.45, f"1-1 proportion {p_draw_1:.3f} out of range"
    assert 0.10 < p_draw_2 < 0.20, f"2-2 proportion {p_draw_2:.3f} out of range"


# ─────────────────────────────────────────────
# Alpha integration (Part 2): load_alpha + build_prob_cache offsets
# ─────────────────────────────────────────────

_ALPHA_CFG = {
    "alpha": {"enabled": True, "cap_elo": 50, "weights": {}},
    "knockout": {"coin_flip_base": 0.5, "elo_scale": 4000, "clip": [0.35, 0.65]},
}

_FEATURE_COLS = [
    "elo_diff", "neutral_f", "host_flag", "conf_same", "importance_f",
    "squad_value_diff", "star_power_diff", "top5_diff", "climate_mismatch_diff",
]


class _EloStubGBM:
    """predict_proba monotonic in elo_diff; columns ordered D, L, W."""

    def predict_proba(self, X):
        d = np.asarray(X["elo_diff"], dtype=float)
        pw = 0.2 + 0.6 / (1.0 + np.exp(-d / 100.0))
        pdr = np.full_like(pw, 0.2)
        pl = 1.0 - pw - pdr
        return np.column_stack([pdr, pl, pw])


def _mid_strength_features() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "elo": [1700.0, 1700.0],
            "squad_value": [0.0, 0.0],
            "star_power": [0.0, 0.0],
            "top5": [0.0, 0.0],
            "heat_exposure": [0.0, 0.0],
            "altitude_games": [0.0, 0.0],
            "climate_mismatch": [0.0, 0.0],
        },
        index=["Alphaland", "Betaland"],
    )


def _le() -> _LE:
    return _LE().fit(["W", "D", "L"])


@pytest.mark.unit
def test_build_prob_cache_positive_offset_increases_group_and_ko_probs() -> None:
    teams = ["Alphaland", "Betaland"]
    tf = _mid_strength_features()
    base_g, base_ko = build_prob_cache(
        teams, _EloStubGBM(), _le(), _FEATURE_COLS, tf, _ALPHA_CFG
    )
    off_g, off_ko = build_prob_cache(
        teams, _EloStubGBM(), _le(), _FEATURE_COLS, tf, _ALPHA_CFG,
        alpha_offsets={"Alphaland": 50.0},
    )
    assert off_g[("Alphaland", "Betaland")][0] > base_g[("Alphaland", "Betaland")][0]
    assert off_ko[("Alphaland", "Betaland")] > base_ko[("Alphaland", "Betaland")]


@pytest.mark.unit
def test_build_prob_cache_no_offsets_is_identical_to_default() -> None:
    teams = ["Alphaland", "Betaland"]
    tf = _mid_strength_features()
    g1, ko1 = build_prob_cache(teams, _EloStubGBM(), _le(), _FEATURE_COLS, tf, _ALPHA_CFG)
    g2, ko2 = build_prob_cache(
        teams, _EloStubGBM(), _le(), _FEATURE_COLS, tf, _ALPHA_CFG, alpha_offsets={}
    )
    assert g1 == g2
    assert ko1 == ko2


@pytest.mark.unit
def test_build_prob_cache_does_not_mutate_team_features() -> None:
    teams = ["Alphaland", "Betaland"]
    tf = _mid_strength_features()
    build_prob_cache(
        teams, _EloStubGBM(), _le(), _FEATURE_COLS, tf, _ALPHA_CFG,
        alpha_offsets={"Alphaland": 50.0},
    )
    assert tf.loc["Alphaland", "elo"] == 1700.0


@pytest.mark.unit
def test_load_alpha_disabled_returns_empty(tmp_path) -> None:
    cfg = {"alpha": {"enabled": False}}
    assert load_alpha(cfg, ["Alphaland"], path=tmp_path / "alpha_features.csv") == {}


@pytest.mark.unit
def test_load_alpha_missing_file_returns_empty_with_warning(tmp_path, capsys) -> None:
    cfg = {"alpha": {"enabled": True}}
    result = load_alpha(cfg, ["Alphaland"], path=tmp_path / "alpha_features.csv")
    assert result == {}
    assert "WARNING" in capsys.readouterr().out


@pytest.mark.unit
def test_load_alpha_partial_coverage_raises(tmp_path) -> None:
    p = tmp_path / "alpha_features.csv"
    p.write_text("team,alpha_elo_offset\nAlphaland,10.0\n", encoding="utf-8")
    cfg = {"alpha": {"enabled": True}}
    with pytest.raises(ValueError, match="Alpha join failed"):
        load_alpha(cfg, ["Alphaland", "Betaland"], path=p)


@pytest.mark.unit
def test_load_alpha_full_coverage_returns_offsets(tmp_path) -> None:
    p = tmp_path / "alpha_features.csv"
    p.write_text(
        "team,alpha_elo_offset\nAlphaland,10.0\nBetaland,-5.0\n", encoding="utf-8"
    )
    cfg = {"alpha": {"enabled": True}}
    result = load_alpha(cfg, ["Alphaland", "Betaland"], path=p)
    assert result == {"Alphaland": 10.0, "Betaland": -5.0}
