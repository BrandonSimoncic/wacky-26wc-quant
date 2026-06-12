"""
wc26-top8 modeler — train models, run Monte Carlo, ensemble, write outputs.

Entrypoint:  python -m src.model run
"""

from __future__ import annotations

import json
import random
import sys
import warnings
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import yaml
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.preprocessing import LabelEncoder
from sklearn.tree import DecisionTreeClassifier, export_text

warnings.filterwarnings("ignore")

# ─────────────────────────────────────────────
# Paths
# ─────────────────────────────────────────────
_ROOT = Path(__file__).parent.parent
_DATA = _ROOT / "data"
_SRC = _ROOT / "src"
_OUTPUT = _ROOT / "output"

# ─────────────────────────────────────────────
# Alias map: normalize non-canonical team names → canonical
# ─────────────────────────────────────────────
ALIAS_MAP: dict[str, str] = {
    "United States": "USA",
    "United States of America": "USA",
    "U.S.A.": "USA",
    "Turkey": "Türkiye",
    "Turkiye": "Türkiye",
    "South Korea": "Korea Republic",
    "Korea, Republic of": "Korea Republic",
    "S. Korea": "Korea Republic",
    "Korea (Rep.)": "Korea Republic",
    "North Korea": "Korea DPR",
    "DPR Korea": "Korea DPR",
    "Korea, DPR": "Korea DPR",
    "Iran": "IR Iran",
    "Islamic Republic of Iran": "IR Iran",
    "Ireland": "Republic of Ireland",
    "Ireland Republic": "Republic of Ireland",
    "Eire": "Republic of Ireland",
    "ROI": "Republic of Ireland",
    "Ivory Coast": "Côte d'Ivoire",
    "Cote d'Ivoire": "Côte d'Ivoire",
    "Cote dIvoire": "Côte d'Ivoire",
    "Czech Republic": "Czechia",
    "Czech Rep.": "Czechia",
    "Cape Verde": "Cabo Verde",
    "Cape Verde Islands": "Cabo Verde",
    "China": "China PR",
    "P.R. China": "China PR",
    "Chinese": "China PR",
    "Democratic Republic of the Congo": "DR Congo",
    "Congo DR": "DR Congo",
    "Congo-Kinshasa": "DR Congo",
    "Republic of the Congo": "Congo",
    "Congo-Brazzaville": "Congo",
    "Macedonia": "North Macedonia",
    "FYR Macedonia": "North Macedonia",
    "FYROM": "North Macedonia",
    "Bosnia": "Bosnia and Herzegovina",
    "Bosnia-Herzegovina": "Bosnia and Herzegovina",
    "BiH": "Bosnia and Herzegovina",
    "UAE": "United Arab Emirates",
    "KSA": "Saudi Arabia",
    "Saudi": "Saudi Arabia",
    "Curacao": "Curaçao",
    "Trinidad & Tobago": "Trinidad and Tobago",
    "T&T": "Trinidad and Tobago",
    "Antigua & Barbuda": "Antigua and Barbuda",
    "US Virgin Islands": "United States Virgin Islands",
    "U.S. Virgin Islands": "United States Virgin Islands",
}


def canonical(name: str) -> str:
    """Return canonical team name, applying alias map."""
    return ALIAS_MAP.get(name, name)


# ─────────────────────────────────────────────
# Confederation membership
# ─────────────────────────────────────────────
CONFEDERATION: dict[str, str] = {
    "Spain": "UEFA", "France": "UEFA", "England": "UEFA", "Germany": "UEFA",
    "Netherlands": "UEFA", "Portugal": "UEFA", "Belgium": "UEFA", "Croatia": "UEFA",
    "Switzerland": "UEFA", "Austria": "UEFA", "Scotland": "UEFA", "Norway": "UEFA",
    "Sweden": "UEFA", "Czechia": "UEFA", "Bosnia and Herzegovina": "UEFA",
    "North Macedonia": "UEFA", "Republic of Ireland": "UEFA", "Türkiye": "UEFA",
    "Argentina": "CONMEBOL", "Brazil": "CONMEBOL", "Uruguay": "CONMEBOL",
    "Colombia": "CONMEBOL", "Ecuador": "CONMEBOL", "Paraguay": "CONMEBOL",
    "Chile": "CONMEBOL", "Peru": "CONMEBOL", "Bolivia": "CONMEBOL", "Venezuela": "CONMEBOL",
    "USA": "CONCACAF", "Mexico": "CONCACAF", "Canada": "CONCACAF",
    "Honduras": "CONCACAF", "Costa Rica": "CONCACAF", "Panama": "CONCACAF",
    "Jamaica": "CONCACAF", "Haiti": "CONCACAF", "Trinidad and Tobago": "CONCACAF",
    "Curaçao": "CONCACAF",
    "Senegal": "CAF", "Morocco": "CAF", "Egypt": "CAF", "Algeria": "CAF",
    "Côte d'Ivoire": "CAF", "Ghana": "CAF", "Cameroon": "CAF", "Nigeria": "CAF",
    "South Africa": "CAF", "Tunisia": "CAF", "DR Congo": "CAF", "Cabo Verde": "CAF",
    "Japan": "AFC", "Korea Republic": "AFC", "IR Iran": "AFC", "Australia": "AFC",
    "Saudi Arabia": "AFC", "Iraq": "AFC", "Jordan": "AFC", "Qatar": "AFC",
    "Uzbekistan": "AFC", "China PR": "AFC",
    "New Zealand": "OFC",
}


def get_conf(team: str) -> str:
    return CONFEDERATION.get(team, "OTHER")


# ─────────────────────────────────────────────
# Data loaders
# ─────────────────────────────────────────────

def load_config() -> dict:
    with open(_ROOT / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_groups() -> list[dict]:
    with open(_DATA / "groups.json", encoding="utf-8") as fh:
        return json.load(fh)["groups"]


def load_elo() -> dict[str, float]:
    """Load elo_current.csv, applying alias map. Raises on unmatched WC team."""
    df = pd.read_csv(_DATA / "elo_current.csv")
    df["team"] = df["team"].apply(canonical)
    return dict(zip(df["team"], df["rating"]))


def validate_elo_coverage(elo: dict[str, float], wc_teams: list[str]) -> None:
    """Raise if any WC team is missing from elo map."""
    missing = [t for t in wc_teams if t not in elo]
    if len(missing) != 0:
        raise ValueError(f"Elo join failed — missing WC teams: {missing}")


def load_kalshi() -> pd.DataFrame:
    """Load kalshi team_probs.csv."""
    return pd.read_csv(_DATA / "kalshi" / "team_probs.csv")


def validate_kalshi_coverage(kalshi: pd.DataFrame, wc_teams: list[str]) -> None:
    """Raise if any WC team is missing from a NON-EMPTY Kalshi table.

    When Kalshi is empty (0 rows), skip validation and log a fallback notice —
    the caller falls back to P_sim-only mode for every team.
    Strict raise is reserved for the partial-coverage case (rows exist but a
    WC team is absent), which indicates a name-mismatch bug.
    """
    if len(kalshi) == 0:
        print("  WARNING: Kalshi data empty (0 rows) — P_sim-only fallback for all teams.")
        return
    kalshi_set = set(kalshi["team"])
    missing = [t for t in wc_teams if t not in kalshi_set]
    if len(missing) != 0:
        raise ValueError(f"Kalshi join failed — missing WC teams: {missing}")


def load_alpha(
    cfg: dict,
    wc_teams: list[str],
    path: Path | None = None,
) -> dict[str, float]:
    """Load per-team alpha Elo offsets (Part 2 outlier signals).

    Returns {} when alpha is disabled or the features file is absent (warning).
    Raises only on partial coverage — a non-empty file missing a WC team
    indicates a name-mismatch bug (matches validate_kalshi_coverage style).
    """
    alpha_cfg = cfg.get("alpha") or {}
    if not alpha_cfg.get("enabled", False):
        return {}
    p = path if path is not None else _DATA / "alpha_features.csv"
    if not p.exists():
        print("  WARNING: alpha_features.csv missing — alpha offsets zeroed (baseline).")
        return {}
    df = pd.read_csv(p)
    df["team"] = df["team"].apply(canonical)
    offsets = dict(zip(df["team"], df["alpha_elo_offset"].astype(float)))
    missing = [t for t in wc_teams if t not in offsets]
    if len(missing) != 0:
        raise ValueError(f"Alpha join failed — missing WC teams: {missing}")
    return offsets


def load_weather_team() -> pd.DataFrame:
    """Load team-level weather features (optional — impute neutral on miss)."""
    df = pd.read_csv(_DATA / "weather_features.csv")
    return df[df["row_type"] == "team"][
        ["team", "heat_exposure", "altitude_games", "climate_mismatch"]
    ].copy()


def load_squads() -> pd.DataFrame:
    """Load squad features (optional — impute neutral on miss)."""
    df = pd.read_csv(_DATA / "squads.csv")
    return df[
        ["team", "squad_market_value_eur", "average_age", "top5_league_players", "star_power_score"]
    ].copy()


# ─────────────────────────────────────────────
# Feature engineering
# ─────────────────────────────────────────────

def build_training_features(
    df: pd.DataFrame,
    squad_df: pd.DataFrame,
    weather_team_df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.Series]:
    """Build feature matrix from training_matches.parquet.

    Target: 'result' = W/D/L from home team perspective.
    """
    df = df.copy()
    df["home_team"] = df["home_team"].apply(canonical)
    df["away_team"] = df["away_team"].apply(canonical)

    def _result(row: pd.Series) -> str:
        if row["home_score"] > row["away_score"]:
            return "W"
        elif row["home_score"] == row["away_score"]:
            return "D"
        return "L"

    df["result"] = df.apply(_result, axis=1)

    df["elo_diff"] = df["elo_home"] - df["elo_away"]
    df["neutral_f"] = df["neutral"].astype(int)
    host_countries = {"USA", "Canada", "Mexico"}
    df["host_flag"] = df["country"].apply(lambda c: 1 if c in host_countries else 0)
    df["conf_home"] = df["home_team"].apply(get_conf)
    df["conf_away"] = df["away_team"].apply(get_conf)
    df["conf_same"] = (df["conf_home"] == df["conf_away"]).astype(int)
    df["importance_f"] = df["importance"].fillna(20)

    # Squad features
    squad_df = squad_df.copy()
    for col in ["squad_market_value_eur", "average_age", "top5_league_players", "star_power_score"]:
        squad_df[col] = pd.to_numeric(squad_df[col], errors="coerce").fillna(0)

    df = df.merge(
        squad_df.rename(columns={c: f"home_{c}" for c in squad_df.columns if c != "team"}),
        left_on="home_team", right_on="team", how="left",
    ).drop(columns=["team"], errors="ignore")
    df = df.merge(
        squad_df.rename(columns={c: f"away_{c}" for c in squad_df.columns if c != "team"}),
        left_on="away_team", right_on="team", how="left",
    ).drop(columns=["team"], errors="ignore")

    for c in ["home_squad_market_value_eur", "home_top5_league_players", "home_star_power_score",
              "away_squad_market_value_eur", "away_top5_league_players", "away_star_power_score"]:
        df[c] = df.get(c, 0).fillna(0) if c in df.columns else 0

    df["squad_value_diff"] = df["home_squad_market_value_eur"] - df["away_squad_market_value_eur"]
    df["star_power_diff"] = df["home_star_power_score"] - df["away_star_power_score"]
    df["top5_diff"] = df["home_top5_league_players"] - df["away_top5_league_players"]

    # Weather team features
    weather_team_df = weather_team_df.copy()
    for col in ["heat_exposure", "altitude_games", "climate_mismatch"]:
        weather_team_df[col] = pd.to_numeric(weather_team_df[col], errors="coerce").fillna(0)

    df = df.merge(
        weather_team_df.rename(columns={c: f"home_{c}" for c in weather_team_df.columns if c != "team"}),
        left_on="home_team", right_on="team", how="left",
    ).drop(columns=["team"], errors="ignore")
    df = df.merge(
        weather_team_df.rename(columns={c: f"away_{c}" for c in weather_team_df.columns if c != "team"}),
        left_on="away_team", right_on="team", how="left",
    ).drop(columns=["team"], errors="ignore")

    for col in ["home_climate_mismatch", "away_climate_mismatch"]:
        df[col] = df.get(col, 0).fillna(0) if col in df.columns else 0

    df["climate_mismatch_diff"] = df["home_climate_mismatch"] - df["away_climate_mismatch"]

    feature_cols = [
        "elo_diff", "neutral_f", "host_flag", "conf_same", "importance_f",
        "squad_value_diff", "star_power_diff", "top5_diff", "climate_mismatch_diff",
    ]

    df_clean = df[feature_cols + ["result"]].dropna()
    X = df_clean[feature_cols]
    y = df_clean["result"]
    return X, y


def build_wc_team_features(
    wc_teams: list[str],
    elo: dict[str, float],
    squad_df: pd.DataFrame,
    weather_df: pd.DataFrame,
) -> pd.DataFrame:
    """Build per-team feature rows for 2026 WC teams."""
    rows = []
    for team in wc_teams:
        sq = squad_df[squad_df["team"] == team]
        wx = weather_df[weather_df["team"] == team]

        rows.append({
            "team": team,
            "elo": elo.get(team, 1500.0),
            "squad_value": float(sq["squad_market_value_eur"].iloc[0]) if len(sq) > 0 else 0.0,
            "star_power": float(sq["star_power_score"].iloc[0]) if len(sq) > 0 else 0.0,
            "top5": float(sq["top5_league_players"].iloc[0]) if len(sq) > 0 else 0.0,
            "heat_exposure": float(wx["heat_exposure"].iloc[0]) if len(wx) > 0 else 0.0,
            "altitude_games": float(wx["altitude_games"].iloc[0]) if len(wx) > 0 else 0.0,
            "climate_mismatch": float(wx["climate_mismatch"].iloc[0]) if len(wx) > 0 else 0.0,
        })
    return pd.DataFrame(rows).set_index("team")


# ─────────────────────────────────────────────
# Model training and CV
# ─────────────────────────────────────────────

def train_models(X: pd.DataFrame, y: pd.Series) -> tuple[
    DecisionTreeClassifier,
    GradientBoostingClassifier,
    LogisticRegression,
    LabelEncoder,
    list[str],
    dict[str, float],
]:
    """Train DT, GBM, and Elo-only baseline. Return models + CV log-losses."""
    le = LabelEncoder()
    y_enc = le.fit_transform(y)

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)

    X_elo = X[["elo_diff"]]
    baseline = LogisticRegression(max_iter=1000, random_state=42)
    baseline_cv = -cross_val_score(baseline, X_elo, y_enc, cv=cv,
                                   scoring="neg_log_loss").mean()

    dt = DecisionTreeClassifier(max_depth=5, random_state=42)
    dt_cv = -cross_val_score(dt, X, y_enc, cv=cv, scoring="neg_log_loss").mean()

    gbm = GradientBoostingClassifier(
        n_estimators=200, learning_rate=0.05, max_depth=3,
        subsample=0.8, random_state=42,
    )
    gbm_cv = -cross_val_score(gbm, X, y_enc, cv=cv, scoring="neg_log_loss").mean()

    baseline.fit(X_elo, y_enc)
    dt.fit(X, y_enc)
    gbm.fit(X, y_enc)

    cv_losses = {
        "elo_baseline": round(float(baseline_cv), 4),
        "decision_tree": round(float(dt_cv), 4),
        "gradient_boosting": round(float(gbm_cv), 4),
    }
    feature_cols = list(X.columns)
    return dt, gbm, baseline, le, feature_cols, cv_losses


# ─────────────────────────────────────────────
# Pairwise probability cache (speeds up Monte Carlo 50x)
# ─────────────────────────────────────────────

def build_prob_cache(
    wc_teams: list[str],
    gbm: GradientBoostingClassifier,
    le: LabelEncoder,
    feature_cols: list[str],
    team_features: pd.DataFrame,
    cfg: dict,
    alpha_offsets: dict[str, float] | None = None,
) -> tuple[dict[tuple[str, str], tuple[float, float, float]],
           dict[tuple[str, str], float]]:
    """Precompute all pairwise match probabilities for WC teams.

    alpha_offsets (Part 2): per-team Elo offsets applied to effective Elo via the
    team_features "elo" column — the single site feeding BOTH the GBM elo_diff
    feature and the knockout coin-flip Elo below.

    Returns:
        group_cache: {(a, b) → (p_win_a, p_draw, p_win_b)} — for group stage
        ko_cache: {(a, b) → p_a_wins_incl_ET} — for knockout (no draws)
    """
    if alpha_offsets is not None and len(alpha_offsets) != 0:
        team_features = team_features.copy()
        team_features["elo"] = team_features["elo"] + pd.Series(
            [alpha_offsets.get(t, 0.0) for t in team_features.index],
            index=team_features.index,
        )

    elo_scale = cfg["knockout"]["elo_scale"]
    clip_lo, clip_hi = cfg["knockout"]["clip"]
    base_et = cfg["knockout"]["coin_flip_base"]

    classes = list(le.classes_)
    w_idx = classes.index("W")
    d_idx = classes.index("D")
    l_idx = classes.index("L")

    # Build all ordered pairs (a, b) where a != b
    pairs = [(a, b) for a in wc_teams for b in wc_teams if a != b]

    # Build batch feature matrix
    rows = []
    for a, b in pairs:
        tf_a = team_features.loc[a] if a in team_features.index else None
        tf_b = team_features.loc[b] if b in team_features.index else None

        elo_a = float(tf_a["elo"]) if tf_a is not None else 1500.0
        elo_b = float(tf_b["elo"]) if tf_b is not None else 1500.0
        squad_a = float(tf_a["squad_value"]) if tf_a is not None else 0.0
        squad_b = float(tf_b["squad_value"]) if tf_b is not None else 0.0
        star_a = float(tf_a["star_power"]) if tf_a is not None else 0.0
        star_b = float(tf_b["star_power"]) if tf_b is not None else 0.0
        top5_a = float(tf_a["top5"]) if tf_a is not None else 0.0
        top5_b = float(tf_b["top5"]) if tf_b is not None else 0.0
        clim_a = float(tf_a["climate_mismatch"]) if tf_a is not None else 0.0
        clim_b = float(tf_b["climate_mismatch"]) if tf_b is not None else 0.0

        rows.append({
            "elo_diff": elo_a - elo_b,
            "neutral_f": 1,
            "host_flag": 0,
            "conf_same": 1 if get_conf(a) == get_conf(b) else 0,
            "importance_f": 60,
            "squad_value_diff": squad_a - squad_b,
            "star_power_diff": star_a - star_b,
            "top5_diff": top5_a - top5_b,
            "climate_mismatch_diff": clim_a - clim_b,
        })

    X_all = pd.DataFrame(rows)[feature_cols]
    proba_all = gbm.predict_proba(X_all)  # shape (n_pairs, 3)

    group_cache: dict[tuple[str, str], tuple[float, float, float]] = {}
    ko_cache: dict[tuple[str, str], float] = {}

    for i, (a, b) in enumerate(pairs):
        p_win = float(proba_all[i, w_idx])
        p_draw = float(proba_all[i, d_idx])
        p_loss = float(proba_all[i, l_idx])
        group_cache[(a, b)] = (p_win, p_draw, p_loss)

        elo_a = float(team_features.loc[a, "elo"]) if a in team_features.index else 1500.0
        elo_b = float(team_features.loc[b, "elo"]) if b in team_features.index else 1500.0
        p_et_a = float(np.clip(base_et + (elo_a - elo_b) / elo_scale, clip_lo, clip_hi))
        p_ko = float(np.clip(p_win + p_draw * p_et_a, 0.01, 0.99))
        ko_cache[(a, b)] = p_ko

    return group_cache, ko_cache


# ─────────────────────────────────────────────
# Monte Carlo simulation (cache-accelerated)
# ─────────────────────────────────────────────

def _simulate_group_stage_fast(
    groups: list[dict],
    played_results: list[dict],
    group_cache: dict[tuple[str, str], tuple[float, float, float]],
    rng_vals: np.ndarray,
    rng_idx: list[int],
) -> dict[str, list[dict]]:
    """Simulate unplayed group matches using precomputed probabilities.

    Uses pre-generated random numbers for speed.
    """
    sys.path.insert(0, str(_SRC))
    from tournament import compute_all_standings

    played_set: set[tuple[str, str, str]] = {
        (m["group"], m["home"], m["away"]) for m in played_results
    }

    all_results = list(played_results)

    for g in groups:
        grp_name = g["name"]
        teams = g["teams"]
        for i, t1 in enumerate(teams):
            for t2 in teams[i + 1:]:
                if (grp_name, t1, t2) in played_set or (grp_name, t2, t1) in played_set:
                    continue
                p_win, p_draw, _ = group_cache.get((t1, t2), (1/3, 1/3, 1/3))
                r = rng_vals[rng_idx[0]]
                rng_idx[0] += 1
                # Second random draw for scoreline (margin / draw score).
                # We reuse the next slot in the pre-generated array; the
                # rng_idx counter is only advanced once (for the outcome draw
                # above) so we peek ahead without consuming a separate slot.
                m_r = rng_vals[(rng_idx[0]) % len(rng_vals)]
                if r < p_win:
                    # Winner's margin: 1 (~55%), 2 (~30%), 3+ (~15%)
                    if m_r < 0.55:
                        margin = 1
                    elif m_r < 0.85:
                        margin = 2
                    else:
                        margin = 3
                    h_goals, a_goals = margin, 0
                elif r < p_win + p_draw:
                    # Draw: 0-0 (~45%), 1-1 (~40%), 2-2 (~15%)
                    if m_r < 0.45:
                        h_goals = a_goals = 0
                    elif m_r < 0.85:
                        h_goals = a_goals = 1
                    else:
                        h_goals = a_goals = 2
                else:
                    # Away win — same margin distribution
                    if m_r < 0.55:
                        margin = 1
                    elif m_r < 0.85:
                        margin = 2
                    else:
                        margin = 3
                    h_goals, a_goals = 0, margin
                all_results.append({
                    "group": grp_name,
                    "home": t1,
                    "away": t2,
                    "home_goals": h_goals,
                    "away_goals": a_goals,
                })

    return compute_all_standings(groups, all_results)


def run_monte_carlo(
    n_sims: int,
    groups: list[dict],
    played_results: list[dict],
    group_cache: dict[tuple[str, str], tuple[float, float, float]],
    ko_cache: dict[tuple[str, str], float],
) -> dict[str, float]:
    """Run n_sims tournament simulations. Return P(reach QF) for each team."""
    sys.path.insert(0, str(_SRC))
    from tournament import rank_third_place, simulate_knockout

    wc_teams = [t for g in groups for t in g["teams"]]
    qf_counts: dict[str, int] = {t: 0 for t in wc_teams}

    # Count unplayed group matches
    played_set: set[tuple[str, str, str]] = {
        (m["group"], m["home"], m["away"]) for m in played_results
    }
    n_unplayed = sum(
        1
        for g in groups
        for i, t1 in enumerate(g["teams"])
        for t2 in g["teams"][i + 1:]
        if (g["name"], t1, t2) not in played_set and (g["name"], t2, t1) not in played_set
    )

    # Pre-generate all random numbers needed for group stage
    # Extra buffer for knockout randomness handled in simulate_knockout via random.random()
    total_rng = n_sims * (n_unplayed + 1)
    rng_vals = np.random.random(total_rng)

    def _ko_prob(team_a: str, team_b: str) -> float:
        return ko_cache.get((team_a, team_b), 0.5)

    rng_offset = 0
    for _ in range(n_sims):
        rng_idx = [rng_offset]
        standings = _simulate_group_stage_fast(
            groups, played_results, group_cache, rng_vals, rng_idx
        )
        rng_offset += n_unplayed

        third_ranked = rank_third_place(standings)
        result = simulate_knockout(standings, third_ranked, _ko_prob)

        for team in result["qf_teams"]:
            if team in qf_counts:
                qf_counts[team] += 1

    return {t: qf_counts[t] / n_sims for t in wc_teams}


# ─────────────────────────────────────────────
# Ensemble
# ─────────────────────────────────────────────

def ensemble_probabilities(
    p_sim: dict[str, float],
    kalshi: pd.DataFrame,
    sim_weight: float,
    kalshi_weight: float,
) -> tuple[pd.DataFrame, list[str]]:
    """Compute P_final = sim_weight * P_sim + kalshi_weight * P_kalshi.

    Falls back to P_sim only where P_kalshi missing/illiquid.
    Both 'bid_ask' and 'last_price' flags are treated as usable.
    """
    kalshi_dict = {
        row["team"]: {"p_kalshi": row["p_reach_qf"], "flag": row["liquidity_flag"]}
        for _, row in kalshi.iterrows()
    }

    rows = []
    fallback_teams = []
    for team, p_s in p_sim.items():
        p_k_raw = kalshi_dict[team]["p_kalshi"] if team in kalshi_dict else None
        flag = kalshi_dict[team]["flag"] if team in kalshi_dict else None
        # Use Kalshi only when value is present, non-NaN, and non-empty string
        use_kalshi = (
            p_k_raw is not None
            and pd.notna(p_k_raw)
            and str(p_k_raw).strip() != ""
        )
        if use_kalshi:
            p_k = float(p_k_raw)
            p_final = sim_weight * p_s + kalshi_weight * p_k
            rows.append({
                "team": team,
                "p_sim": round(p_s, 4),
                "p_kalshi": round(p_k, 4),
                "liquidity_flag": flag,
                "kalshi_used": True,
                "p_final": round(p_final, 4),
            })
        else:
            fallback_teams.append(team)
            rows.append({
                "team": team,
                "p_sim": round(p_s, 4),
                "p_kalshi": None,
                "liquidity_flag": None,
                "kalshi_used": False,
                "p_final": round(p_s, 4),
            })

    df = pd.DataFrame(rows).sort_values("p_final", ascending=False).reset_index(drop=True)
    df["rank"] = df.index + 1
    return df, fallback_teams


# ─────────────────────────────────────────────
# Output: top8.md
# ─────────────────────────────────────────────

def write_top8_md(
    results_df: pd.DataFrame,
    dt: DecisionTreeClassifier,
    le: LabelEncoder,
    feature_cols: list[str],
    cv_losses: dict[str, float],
    weather_df: pd.DataFrame,
    fallback_teams: list[str],
    alpha_lines: list[str] | None = None,
) -> None:
    """Write output/top8.md with ranked table, DT rules, disagreements, weather hot-takes."""
    _OUTPUT.mkdir(exist_ok=True)

    lines = []
    lines.append("# 2026 FIFA World Cup — Top 8 Quarterfinalist Predictions")
    lines.append("")
    lines.append("## Model Performance (5-fold CV Log-Loss)")
    lines.append("")
    lines.append("| Model | CV Log-Loss |")
    lines.append("|-------|-------------|")
    lines.append(f"| Elo-only Baseline | {cv_losses['elo_baseline']} |")
    lines.append(f"| Decision Tree (max_depth=5) | {cv_losses['decision_tree']} |")
    lines.append(f"| Gradient Boosting (scoring model) | {cv_losses['gradient_boosting']} |")
    gbm_beats = "YES" if cv_losses["gradient_boosting"] < cv_losses["elo_baseline"] else "NO"
    lines.append(f"| GBM beats baseline? | {gbm_beats} |")
    lines.append("")

    lines.append("## Ranked 48-Team Table (Top 8 Highlighted)")
    lines.append("")
    lines.append("| Rank | Team | P_sim | P_kalshi | P_final(reach QF) | Kalshi Used |")
    lines.append("|------|------|-------|----------|-------------------|-------------|")
    for _, row in results_df.iterrows():
        marker = " **[TOP 8]**" if row["rank"] <= 8 else ""
        pk = f"{row['p_kalshi']:.3f}" if row["p_kalshi"] is not None else "N/A"
        lines.append(
            f"| {int(row['rank'])} | {row['team']}{marker} | "
            f"{row['p_sim']:.3f} | {pk} | {row['p_final']:.3f} | "
            f"{'Yes' if row['kalshi_used'] else 'No (fallback)'} |"
        )
    lines.append("")

    lines.append("## Decision Tree Rules (max_depth=5, for office interpretability)")
    lines.append("")
    lines.append("```")
    dt_rules = export_text(dt, feature_names=feature_cols)
    lines.append(dt_rules)
    lines.append("```")
    lines.append("")

    lines.append("## Top-5 Model vs Market Disagreements")
    lines.append("")
    disagree_df = results_df[results_df["kalshi_used"]].copy()
    disagree_df = disagree_df[pd.notna(disagree_df["p_kalshi"])].copy()
    disagree_df["disagreement"] = abs(disagree_df["p_sim"] - disagree_df["p_kalshi"])
    top5 = disagree_df.nlargest(5, "disagreement")
    lines.append("| Team | P_sim | P_kalshi | Disagreement | Model says |")
    lines.append("|------|-------|----------|--------------|------------|")
    for _, row in top5.iterrows():
        direction = "model HIGHER" if row["p_sim"] > row["p_kalshi"] else "market HIGHER"
        lines.append(
            f"| {row['team']} | {row['p_sim']:.3f} | {row['p_kalshi']:.3f} | "
            f"{row['disagreement']:.3f} | {direction} |"
        )
    lines.append("")

    lines.append("## Weather Hot-Takes")
    lines.append("")
    wt = weather_df[weather_df["row_type"] == "team"].copy()
    for col in ["heat_exposure", "climate_mismatch", "altitude_games"]:
        wt[col] = pd.to_numeric(wt[col], errors="coerce").fillna(0)

    # Positive climate_mismatch = venue hotter than team's home norm (team will struggle)
    # Negative climate_mismatch = venue cooler than team's home norm (team used to hotter)
    worst_heat_adapted = wt.nlargest(3, "climate_mismatch")["team"].tolist()
    lines.append(
        f"- **Biggest heat shock (venue much hotter than home norm, top 3):** {', '.join(worst_heat_adapted)} —"
        " these teams come from cool climates; expect the heat to be a real factor in their matches."
    )
    cold_shock = wt.nsmallest(3, "climate_mismatch")["team"].tolist()
    lines.append(
        f"- **Biggest cold shock (venue cooler than home norm, top 3):** {', '.join(cold_shock)} —"
        " these teams train in extreme heat and may find cooler venues unexpectedly comfortable."
    )
    hot_teams = wt.nlargest(3, "heat_exposure")["team"].tolist()
    lines.append(
        f"- **Highest absolute heat exposure (top 3):** {', '.join(hot_teams)} — play at the"
        " hottest venues; hydration and rotation depth will matter most here."
    )
    if len(fallback_teams) == 0:
        lines.append("- Kalshi data present for all 48 teams — no P_sim fallback needed.")
    else:
        lines.append(f"- Kalshi fallback teams (P_sim only): {', '.join(fallback_teams)}")
    lines.append("")

    if alpha_lines is not None:
        lines.extend(alpha_lines)

    (_OUTPUT / "top8.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {_OUTPUT / 'top8.md'}")


# ─────────────────────────────────────────────
# Output: bracket.png
# ─────────────────────────────────────────────

def write_bracket_png(results_df: pd.DataFrame) -> None:
    """Write output/bracket.png — projected bracket visualization."""
    _OUTPUT.mkdir(exist_ok=True)

    top8 = results_df.head(8)["team"].tolist()
    fig, axes = plt.subplots(1, 2, figsize=(18, 14))

    # Left panel: full 48-team bar chart
    ax1 = axes[0]
    df_plot = results_df.sort_values("p_final", ascending=True)
    colors = ["#d4a017" if t in top8 else "#4a90d9" for t in df_plot["team"]]
    ax1.barh(df_plot["team"], df_plot["p_final"], color=colors, edgecolor="white", linewidth=0.5)
    ax1.set_xlabel("P(Reach Quarterfinal)", fontsize=11)
    ax1.set_title("All 48 Teams — P(Reach QF)", fontsize=12, fontweight="bold")
    ax1.axvline(x=8 / 48, color="red", linestyle="--", alpha=0.6, label="Expected (8/48)")
    gold_patch = mpatches.Patch(color="#d4a017", label="Projected Top 8")
    blue_patch = mpatches.Patch(color="#4a90d9", label="Other 40 teams")
    ax1.legend(handles=[gold_patch, blue_patch], fontsize=9, loc="lower right")
    ax1.tick_params(axis="y", labelsize=7)

    # Right panel: QF bracket
    ax2 = axes[1]
    ax2.set_xlim(0, 10)
    ax2.set_ylim(0, 10)
    ax2.axis("off")
    ax2.set_title(
        "Projected Quarterfinal Teams\n(by P_final rank)",
        fontsize=12, fontweight="bold",
    )

    bracket_pairs = [
        (top8[0], top8[7]),
        (top8[1], top8[6]),
        (top8[2], top8[5]),
        (top8[3], top8[4]),
    ]
    y_positions = [8.5, 6.5, 4.5, 2.5]
    for i, (t1, t2) in enumerate(bracket_pairs):
        y = y_positions[i]
        p1 = float(results_df[results_df["team"] == t1]["p_final"].iloc[0])
        p2 = float(results_df[results_df["team"] == t2]["p_final"].iloc[0])
        ax2.text(1.0, y + 0.4, f"#{i*2+1} {t1}", fontsize=9, va="center",
                 bbox=dict(boxstyle="round,pad=0.3", facecolor="#d4a017", alpha=0.8))
        ax2.text(5.5, y + 0.4, f"P={p1:.3f}", fontsize=8, va="center", color="#555")
        ax2.text(1.0, y - 0.4, f"#{i*2+2} {t2}", fontsize=9, va="center",
                 bbox=dict(boxstyle="round,pad=0.3", facecolor="#f0c040", alpha=0.7))
        ax2.text(5.5, y - 0.4, f"P={p2:.3f}", fontsize=8, va="center", color="#555")
        ax2.plot([4.8, 5.0, 5.0], [y + 0.4, y + 0.4, y - 0.4], "k-", linewidth=1.0, alpha=0.5)
        ax2.text(0.3, y, f"QF {i+1}", fontsize=8, va="center", color="#888")

    ax2.text(5.0, 9.6, "Projected Quarterfinal Bracket", fontsize=10,
             ha="center", style="italic", color="#333")

    plt.tight_layout(pad=2.0)
    out_path = _OUTPUT / "bracket.png"
    plt.savefig(out_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"Wrote {out_path}")


# ─────────────────────────────────────────────
# Main entrypoint
# ─────────────────────────────────────────────

def run(no_alpha: bool = False) -> None:
    """Full pipeline: train → simulate → ensemble → write outputs."""
    import time
    t0 = time.time()

    print("[1/6] Loading config and data...")
    cfg = load_config()
    if no_alpha:
        cfg.setdefault("alpha", {})["enabled"] = False
    groups = load_groups()
    wc_teams = [t for g in groups for t in g["teams"]]

    elo = load_elo()
    validate_elo_coverage(elo, wc_teams)
    print(f"  Elo coverage: all {len(wc_teams)} WC teams found (note: South Korea→Korea Republic alias applied)")

    kalshi = load_kalshi()
    validate_kalshi_coverage(kalshi, wc_teams)
    if len(kalshi) == 0:
        print("  Kalshi coverage: EMPTY — full P_sim fallback mode")
    else:
        print(f"  Kalshi coverage: {len(kalshi)} rows loaded")

    squad_df = load_squads()
    weather_df = pd.read_csv(_DATA / "weather_features.csv")
    weather_team_df = load_weather_team()

    print("[2/6] Building training features and training models...")
    df_train = pd.read_parquet(_DATA / "training_matches.parquet")
    X, y = build_training_features(df_train, squad_df, weather_team_df)
    print(f"  Training rows: {len(X)}, features: {list(X.columns)}")

    dt, gbm, baseline, le, feature_cols, cv_losses = train_models(X, y)
    print(f"  CV log-loss — Elo-baseline: {cv_losses['elo_baseline']}, "
          f"DT: {cv_losses['decision_tree']}, GBM: {cv_losses['gradient_boosting']}")

    print("[3/6] Building WC team features and probability cache...")
    team_features = build_wc_team_features(wc_teams, elo, squad_df, weather_team_df)
    alpha_offsets = load_alpha(cfg, wc_teams)
    if len(alpha_offsets) != 0:
        top5 = sorted(alpha_offsets.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]
        print("  Alpha offsets ACTIVE — top 5 |offset|: "
              + ", ".join(f"{t} {v:+.1f}" for t, v in top5))
    else:
        print("  Alpha offsets: disabled/absent — P_sim baseline behavior")
    group_cache, ko_cache = build_prob_cache(
        wc_teams, gbm, le, feature_cols, team_features, cfg, alpha_offsets=alpha_offsets
    )
    print(f"  Cached {len(group_cache)} pairwise match probabilities")

    print("[4/6] Fetching played results...")
    sys.path.insert(0, str(_SRC))
    from tournament import fetch_played_results
    try:
        played_results = fetch_played_results()
        print(f"  Fetched {len(played_results)} played results")
    except Exception as exc:
        print(f"  Warning: fetch_played_results failed ({exc}); proceeding with 0 played results")
        played_results = []

    print(f"[5/6] Running {cfg['simulation']['n_sims']:,} Monte Carlo simulations...")
    random.seed(42)
    np.random.seed(42)
    p_sim = run_monte_carlo(
        n_sims=cfg["simulation"]["n_sims"],
        groups=groups,
        played_results=played_results,
        group_cache=group_cache,
        ko_cache=ko_cache,
    )

    print("[6/6] Ensembling and writing outputs...")
    results_df, fallback_teams = ensemble_probabilities(
        p_sim=p_sim,
        kalshi=kalshi,
        sim_weight=cfg["ensemble"]["sim_weight"],
        kalshi_weight=cfg["ensemble"]["kalshi_weight"],
    )

    # Per-run results CSV: alpha-off runs land in results_no_alpha.csv so the
    # alpha-on run (and the sensitivity report) can diff against the baseline.
    _OUTPUT.mkdir(exist_ok=True)
    results_csv = _OUTPUT / ("results_no_alpha.csv" if len(alpha_offsets) == 0 else "results.csv")
    results_df.to_csv(results_csv, index=False)
    print(f"Wrote {results_csv}")

    alpha_lines = None
    if len(alpha_offsets) != 0:
        from alpha_report import alpha_report_lines
        alpha_df = pd.read_csv(_DATA / "alpha_features.csv")
        base_path = _OUTPUT / "results_no_alpha.csv"
        baseline_df = pd.read_csv(base_path) if base_path.exists() else None
        alpha_lines = alpha_report_lines(alpha_df, cfg, baseline_df, results_df)

    write_top8_md(results_df, dt, le, feature_cols, cv_losses, weather_df, fallback_teams,
                  alpha_lines=alpha_lines)
    write_bracket_png(results_df)

    elapsed = time.time() - t0
    print(f"\nDone in {elapsed:.1f}s")
    print("\nPredicted Top 8 (P_final):")
    for _, row in results_df.head(8).iterrows():
        p_k = "N/A" if row["p_kalshi"] is None else f"{row['p_kalshi']:.3f}"
        print(f"  {int(row['rank'])}. {row['team']:30s}  P_final={row['p_final']:.3f}  "
              f"(P_sim={row['p_sim']:.3f}, P_kalshi={p_k})")

    print(f"\nCV log-loss: Elo-baseline={cv_losses['elo_baseline']}, "
          f"DT={cv_losses['decision_tree']}, GBM={cv_losses['gradient_boosting']}")
    if len(fallback_teams) == 0:
        print("Kalshi: all 48 teams used (no fallback)")
    else:
        print(f"Kalshi fallback teams: {fallback_teams}")

    if cv_losses["gradient_boosting"] < cv_losses["elo_baseline"]:
        print("VALIDATION PASS: GBM beats Elo-baseline.")
    else:
        print("VALIDATION WARN: GBM does NOT beat Elo-baseline.")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "run":
        run(no_alpha="--no-alpha" in sys.argv[2:])
    else:
        print("Usage: python -m src.model run [--no-alpha]")
        sys.exit(1)
