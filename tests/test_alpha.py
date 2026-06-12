"""
Tests for src/alpha.py — outlier alpha signals.

Task 1 coverage:
1. haversine_km: known city-pair distance sanity
2. compute_travel_features: per-team travel_km / avg_rest_days / tz_shifts from a
   fixture schedule, canonical-name normalization, real-schedule 48-team contract
3. scale_signal: bounds, zero-mean, degenerate inputs
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from alpha import (
    HOST_TEAMS,
    build_alpha_features,
    compute_travel_features,
    haversine_km,
    scale_signal,
)
from weather import CITY_GEO

_DATA = Path(__file__).parent.parent / "data"

_TEST_CFG = {
    "alpha": {
        "enabled": True,
        "cap_elo": 50,
        "weights": {
            "fifa_political_edge": 10,
            "ref_bias_edge": 10,
            "fatigue": 15,
            "travel": 10,
            "diaspora": 15,
        },
    }
}


# ─────────────────────────────────────────────
# haversine_km
# ─────────────────────────────────────────────

@pytest.mark.unit
def test_haversine_km_mexico_city_to_houston_within_10pct() -> None:
    lat1, lon1, _tz, _alt = CITY_GEO["Mexico City"]
    lat2, lon2, _tz2, _alt2 = CITY_GEO["Houston"]
    d = haversine_km(lat1, lon1, lat2, lon2)
    assert 1080 <= d <= 1320  # real distance ≈ 1,200 km ±10%


@pytest.mark.unit
def test_haversine_km_zero_for_same_point() -> None:
    assert haversine_km(40.0, -74.0, 40.0, -74.0) == pytest.approx(0.0, abs=1e-6)


# ─────────────────────────────────────────────
# scale_signal
# ─────────────────────────────────────────────

@pytest.mark.unit
def test_scale_signal_bounds_and_centering() -> None:
    s = scale_signal(pd.Series([1.0, 2.0, 3.0, 4.0, 100.0]))
    assert s.min() >= -1.0
    assert s.max() <= 1.0
    assert not s.isna().any()
    assert abs(s.iloc[:4].mean()) < 1.0  # bulk stays near center, outlier clipped


@pytest.mark.unit
def test_scale_signal_clean_input_mean_is_zero() -> None:
    # Without clipping distortion (no outliers), z-score mean is exactly 0.
    s = scale_signal(pd.Series([1.0, 2.0, 3.0, 4.0, 5.0]))
    assert abs(s.mean()) < 1e-9


@pytest.mark.unit
def test_scale_signal_constant_series_returns_all_zeros() -> None:
    s = scale_signal(pd.Series([5.0, 5.0, 5.0]))
    assert (s == 0.0).all()


@pytest.mark.unit
def test_scale_signal_empty_series_returns_empty() -> None:
    s = scale_signal(pd.Series([], dtype=float))
    assert len(s) == 0


# ─────────────────────────────────────────────
# compute_travel_features — fixture schedule
# ─────────────────────────────────────────────

_FAKE_GEO = {
    # name: (lat, lon, tz_name, altitude_m). NYC ↔ LA ≈ 3,940 km, 3h tz gap.
    "NYC": (40.7128, -74.0060, "America/New_York", 10),
    "LA": (34.0522, -118.2437, "America/Los_Angeles", 90),
}

_FAKE_SCHEDULE = {
    "matches": [
        # "South Korea" is an alias — output must use canonical "Korea Republic".
        {"round": "group", "group": "A", "home": "South Korea", "away": "Atlantis",
         "kickoff_utc": "2026-06-11T18:00:00Z", "host_city": "NYC"},
        {"round": "group", "group": "A", "home": "Atlantis", "away": "South Korea",
         "kickoff_utc": "2026-06-15T18:00:00Z", "host_city": "LA"},
        {"round": "group", "group": "A", "home": "South Korea", "away": "Atlantis",
         "kickoff_utc": "2026-06-21T18:00:00Z", "host_city": "NYC"},
        # Knockout rows must be ignored.
        {"round": "r32", "group": None, "home": "South Korea", "away": "Atlantis",
         "kickoff_utc": "2026-06-29T18:00:00Z", "host_city": "LA"},
    ]
}


@pytest.mark.unit
def test_compute_travel_features_travel_km_two_legs() -> None:
    df = compute_travel_features(_FAKE_SCHEDULE, _FAKE_GEO)
    row = df[df["team"] == "Korea Republic"].iloc[0]
    one_leg = haversine_km(*_FAKE_GEO["NYC"][:2], *_FAKE_GEO["LA"][:2])
    assert row["travel_km"] == pytest.approx(2 * one_leg, rel=1e-6)


@pytest.mark.unit
def test_compute_travel_features_avg_rest_days() -> None:
    df = compute_travel_features(_FAKE_SCHEDULE, _FAKE_GEO)
    row = df[df["team"] == "Korea Republic"].iloc[0]
    assert row["avg_rest_days"] == pytest.approx(5.0)  # gaps of 4 and 6 days


@pytest.mark.unit
def test_compute_travel_features_tz_shifts_sums_offsets() -> None:
    df = compute_travel_features(_FAKE_SCHEDULE, _FAKE_GEO)
    row = df[df["team"] == "Korea Republic"].iloc[0]
    assert row["tz_shifts"] == pytest.approx(6.0)  # NYC→LA (3h) + LA→NYC (3h)


@pytest.mark.unit
def test_compute_travel_features_normalizes_alias_names() -> None:
    df = compute_travel_features(_FAKE_SCHEDULE, _FAKE_GEO)
    teams = set(df["team"])
    assert "Korea Republic" in teams
    assert "South Korea" not in teams


@pytest.mark.unit
def test_compute_travel_features_ignores_knockout_rows() -> None:
    df = compute_travel_features(_FAKE_SCHEDULE, _FAKE_GEO)
    row = df[df["team"] == "Korea Republic"].iloc[0]
    # 3 group fixtures → exactly 2 legs; the r32 row would add a third.
    one_leg = haversine_km(*_FAKE_GEO["NYC"][:2], *_FAKE_GEO["LA"][:2])
    assert row["travel_km"] == pytest.approx(2 * one_leg, rel=1e-6)


# ─────────────────────────────────────────────
# Research CSV contracts (Tasks 2-3 acceptance gates)
# ─────────────────────────────────────────────

def _load_roster() -> set[str]:
    with open(_DATA / "groups.json", encoding="utf-8") as fh:
        return {t for g in json.load(fh)["groups"] for t in g["teams"]}


@pytest.mark.integration
def test_research_politics_csv_contract() -> None:
    df = pd.read_csv(_DATA / "alpha_research_politics.csv")
    assert len(df) == 48
    assert set(df["team"]) == _load_roster()
    for col in ("fifa_political_edge", "ref_bias_edge"):
        assert df[col].between(-1.0, 1.0).all()
        assert not df[col].isna().any()
    nonzero = df[(df["fifa_political_edge"] != 0) | (df["ref_bias_edge"] != 0)]
    assert (nonzero["sources"].fillna("").str.strip() != "").all()
    assert nonzero["sources"].str.contains("http", case=False).all()


@pytest.mark.integration
def test_research_politics_doc_has_rejected_claims_section() -> None:
    text = (Path(__file__).parent.parent / "docs/research/alpha-politics-referee.md").read_text(
        encoding="utf-8"
    )
    assert "## Rejected / speculative claims" in text


@pytest.mark.integration
def test_research_crowd_csv_contract() -> None:
    df = pd.read_csv(_DATA / "alpha_research_crowd.csv")
    assert len(df) == 48
    assert set(df["team"]) == _load_roster()
    assert df["diaspora_share"].between(0.0, 1.0).all()
    assert df["fatigue_minutes_index"].between(-1.0, 1.0).all()
    assert not df[["diaspora_share", "fatigue_minutes_index"]].isna().any().any()
    nondefault = df[(df["diaspora_share"] != 0.05) | (df["fatigue_minutes_index"] != 0)]
    assert (nondefault["sources"].fillna("").str.strip() != "").all()
    assert nondefault["sources"].str.contains("http", case=False).all()


@pytest.mark.integration
def test_research_crowd_doc_has_rejected_claims_section() -> None:
    text = (Path(__file__).parent.parent / "docs/research/alpha-crowd-fatigue.md").read_text(
        encoding="utf-8"
    )
    assert "## Rejected / speculative claims" in text


# ─────────────────────────────────────────────
# compute_travel_features — real schedule contract
# ─────────────────────────────────────────────

@pytest.mark.integration
def test_compute_travel_features_real_schedule_covers_canonical_roster() -> None:
    with open(_DATA / "schedule.json", encoding="utf-8") as fh:
        schedule = json.load(fh)
    with open(_DATA / "groups.json", encoding="utf-8") as fh:
        roster = {t for g in json.load(fh)["groups"] for t in g["teams"]}

    df = compute_travel_features(schedule, CITY_GEO)
    assert len(df) == 48
    assert set(df["team"]) == roster
    assert (df["travel_km"] >= 0).all()
    assert (df["avg_rest_days"] > 0).all()
    assert (df["tz_shifts"] >= 0).all()
    assert not df[["travel_km", "avg_rest_days", "tz_shifts"]].isna().any().any()


# ─────────────────────────────────────────────
# build_alpha_features — composite (Task 4)
# ─────────────────────────────────────────────

_OUT_COLS = [
    "team", "travel_km", "avg_rest_days", "tz_shifts", "s_travel", "s_fatigue",
    "s_fifa", "s_ref", "s_diaspora", "alpha_elo_offset", "generated_at",
]


@pytest.mark.integration
def test_build_alpha_features_real_data_contract() -> None:
    df = build_alpha_features(_TEST_CFG, data_dir=_DATA, city_geo=CITY_GEO)
    assert len(df) == 48
    assert list(df.columns) == _OUT_COLS
    assert set(df["team"]) == _load_roster()
    assert df["alpha_elo_offset"].abs().max() <= 50.0
    assert not df.drop(columns=["generated_at"]).isna().any().any()


@pytest.mark.integration
def test_build_alpha_features_hosts_have_zero_diaspora() -> None:
    df = build_alpha_features(_TEST_CFG, data_dir=_DATA, city_geo=CITY_GEO)
    hosts = df[df["team"].isin(HOST_TEAMS)]
    assert len(hosts) == 3
    assert (hosts["s_diaspora"] == 0.0).all()


@pytest.mark.integration
def test_build_alpha_features_travel_direction() -> None:
    # The team with the heaviest travel burden must have a negative s_travel.
    df = build_alpha_features(_TEST_CFG, data_dir=_DATA, city_geo=CITY_GEO)
    worst = df.sort_values("travel_km", ascending=False).iloc[0]
    assert worst["s_travel"] < 0


@pytest.mark.unit
def test_build_alpha_features_missing_research_zeroes_components(tmp_path, capsys) -> None:
    import shutil

    shutil.copy(_DATA / "schedule.json", tmp_path / "schedule.json")
    df = build_alpha_features(_TEST_CFG, data_dir=tmp_path, city_geo=CITY_GEO)
    assert (df["s_fifa"] == 0.0).all()
    assert (df["s_ref"] == 0.0).all()
    assert (df["s_fatigue"] == 0.0).all()
    assert (df["s_diaspora"] == 0.0).all()
    assert df["s_travel"].abs().max() > 0  # computed component still live
    captured = capsys.readouterr()
    assert "WARNING" in captured.out


@pytest.mark.unit
def test_build_alpha_features_partial_research_coverage_raises(tmp_path) -> None:
    import shutil

    shutil.copy(_DATA / "schedule.json", tmp_path / "schedule.json")
    (tmp_path / "alpha_research_politics.csv").write_text(
        "team,fifa_political_edge,ref_bias_edge,rationale,sources\n"
        "USA,0.5,0.5,test,http://x\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="coverage"):
        build_alpha_features(_TEST_CFG, data_dir=tmp_path, city_geo=CITY_GEO)


@pytest.mark.unit
def test_build_alpha_features_cap_enforced(tmp_path) -> None:
    import shutil

    shutil.copy(_DATA / "schedule.json", tmp_path / "schedule.json")
    roster = sorted(_load_roster())
    pol = ["team,fifa_political_edge,ref_bias_edge,rationale,sources"]
    crowd = ["team,diaspora_share,fatigue_minutes_index,rationale,sources"]
    for t in roster:
        pol.append(f'"{t}",1.0,1.0,max,http://x')
        crowd.append(f'"{t}",1.0,1.0,max,http://x')
    (tmp_path / "alpha_research_politics.csv").write_text("\n".join(pol), encoding="utf-8")
    (tmp_path / "alpha_research_crowd.csv").write_text("\n".join(crowd), encoding="utf-8")

    cfg = {"alpha": {"enabled": True, "cap_elo": 5,
                     "weights": {"fifa_political_edge": 10, "ref_bias_edge": 10,
                                 "fatigue": 15, "travel": 10, "diaspora": 15}}}
    df = build_alpha_features(cfg, data_dir=tmp_path, city_geo=CITY_GEO)
    assert df["alpha_elo_offset"].max() == 5.0
    assert df["alpha_elo_offset"].abs().max() <= 5.0


# ─────────────────────────────────────────────
# alpha_report_lines / sensitivity_report_lines (Task 6)
# ─────────────────────────────────────────────

from alpha_report import alpha_report_lines, sensitivity_report_lines  # noqa: E402


def _mini_alpha_df() -> pd.DataFrame:
    return pd.DataFrame({
        "team": ["Alphaland", "Betaland", "USA"],
        "travel_km": [100.0, 2000.0, 500.0],
        "avg_rest_days": [5.0, 4.0, 4.5],
        "tz_shifts": [0.0, 3.0, 1.0],
        "s_travel": [0.5, -0.8, 0.1],
        "s_fatigue": [0.2, -0.4, 0.0],
        "s_fifa": [0.0, 0.0, 0.0],
        "s_ref": [0.0, 0.0, 0.15],
        "s_diaspora": [0.3, 0.0, 0.0],
        "alpha_elo_offset": [12.5, -14.0, 2.5],
        "generated_at": ["2026-06-11T00:00:00+00:00"] * 3,
    })


def _mini_results(p_finals: list[float], p_sims: list[float]) -> pd.DataFrame:
    return pd.DataFrame({
        "team": ["Alphaland", "Betaland", "USA"],
        "p_sim": p_sims,
        "p_final": p_finals,
        "rank": [1, 2, 3],
    })


_W_CFG = {"alpha": {"enabled": True, "cap_elo": 50, "weights": {
    "fifa_political_edge": 10, "ref_bias_edge": 10, "fatigue": 15,
    "travel": 10, "diaspora": 15}}}


@pytest.mark.unit
def test_alpha_report_lines_has_section_header_and_hosts_note() -> None:
    lines = alpha_report_lines(_mini_alpha_df(), _W_CFG, baseline_df=None,
                               results_df=_mini_results([0.5, 0.4, 0.3], [0.5, 0.4, 0.3]))
    text = "\n".join(lines)
    assert "## Outlier Alpha Signals" in text
    assert "hosts" in text.lower()  # hosts-get-no-diaspora-edge note
    # Per-signal "what it is + evidence basis" descriptions (plan Task 6 spec).
    assert "### What each signal measures" in text
    assert "schedule.json" in text  # travel evidence basis
    assert "Sutter" in text  # referee evidence basis


@pytest.mark.unit
def test_alpha_report_lines_calls_out_all_zero_family() -> None:
    lines = alpha_report_lines(_mini_alpha_df(), _W_CFG, baseline_df=None,
                               results_df=_mini_results([0.5, 0.4, 0.3], [0.5, 0.4, 0.3]))
    text = "\n".join(lines)
    # s_fifa is all-zero in the fixture — the report must say so explicitly.
    assert "FIFA politics" in text
    assert "all-zero" in text


@pytest.mark.unit
def test_alpha_report_lines_per_signal_impact_counts() -> None:
    lines = alpha_report_lines(_mini_alpha_df(), _W_CFG, baseline_df=None,
                               results_df=_mini_results([0.5, 0.4, 0.3], [0.5, 0.4, 0.3]))
    text = "\n".join(lines)
    # referee family: 1 non-zero team, max |contribution| = 10 * 0.15 = 1.5 Elo
    assert "1/3" in text and "1.5" in text


@pytest.mark.unit
def test_sensitivity_report_lines_movers_show_both_deltas() -> None:
    base = _mini_results([0.50, 0.40, 0.30], [0.50, 0.40, 0.30])
    on = _mini_results([0.55, 0.33, 0.30], [0.58, 0.30, 0.30])
    lines = sensitivity_report_lines(on, base, _mini_alpha_df(), _W_CFG)
    text = "\n".join(lines)
    assert "ΔP_sim" in text and "ΔP_final" in text
    assert "+0.050" in text   # Alphaland ΔP_final
    assert "-0.070" in text   # Betaland ΔP_final
    assert "seed" in text.lower()  # shared-seed note


@pytest.mark.unit
def test_compute_travel_features_unknown_host_city_raises_value_error() -> None:
    bad_schedule = {
        "matches": [
            {"round": "group", "group": "A", "home": "Atlantis", "away": "Mu",
             "kickoff_utc": "2026-06-11T18:00:00Z", "host_city": "NYC"},
            {"round": "group", "group": "A", "home": "Mu", "away": "Atlantis",
             "kickoff_utc": "2026-06-15T18:00:00Z", "host_city": "Nowhereville"},
        ]
    }
    with pytest.raises(ValueError, match="Nowhereville"):
        compute_travel_features(bad_schedule, _FAKE_GEO)
