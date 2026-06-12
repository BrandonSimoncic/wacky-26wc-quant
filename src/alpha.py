"""
wc26-top8 outlier alpha signals — travel/rest burden + research-signal composite.

Entrypoint:  python -m src.alpha build
"""

from __future__ import annotations

import math
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

_ROOT = Path(__file__).parent.parent
_DATA = _ROOT / "data"

_EARTH_RADIUS_KM = 6371.0

HOST_TEAMS = {"USA", "Mexico", "Canada"}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two (lat, lon) points in km."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def _parse_kickoff(kickoff_utc: str) -> datetime:
    return datetime.fromisoformat(kickoff_utc.replace("Z", "+00:00"))


def _utc_offset_hours(tz_name: str, when: datetime) -> float:
    offset = when.astimezone(ZoneInfo(tz_name)).utcoffset()
    if offset is None:
        return 0.0
    return offset.total_seconds() / 3600.0


def scale_signal(values: pd.Series) -> pd.Series:
    """Z-score across the series, clipped to [-1, 1]; constant/empty → zeros."""
    if len(values) == 0:
        return values.astype(float)
    std = float(values.std(ddof=0))
    if std == 0.0:
        return pd.Series(0.0, index=values.index)
    z = (values - float(values.mean())) / std
    return z.clip(-1.0, 1.0)


def compute_travel_features(
    schedule: dict,
    city_geo: dict[str, tuple[float, float, str, int]],
) -> pd.DataFrame:
    """Per-team group-stage travel burden from the match schedule.

    Returns one row per team with columns: team, travel_km, avg_rest_days,
    tz_shifts. Team names are normalized to canonical form. Only "group" rounds
    count — knockout pairings are unknown ahead of time.
    """
    from model import canonical

    fixtures_by_team: dict[str, list[dict]] = {}
    for match in schedule["matches"]:
        if match.get("round") != "group":
            continue
        for side in ("home", "away"):
            team = canonical(match[side])
            fixtures_by_team.setdefault(team, []).append(match)

    rows = []
    for team, fixtures in fixtures_by_team.items():
        fixtures = sorted(fixtures, key=lambda m: m["kickoff_utc"])
        travel_km = 0.0
        tz_shifts = 0.0
        rest_gaps: list[float] = []
        for prev, nxt in zip(fixtures, fixtures[1:]):
            for city in (prev["host_city"], nxt["host_city"]):
                if city not in city_geo:
                    raise ValueError(
                        f"host_city not in city geo table: {city!r} — "
                        "update CITY_GEO in src/weather.py"
                    )
            lat1, lon1, tz1, _alt1 = city_geo[prev["host_city"]]
            lat2, lon2, tz2, _alt2 = city_geo[nxt["host_city"]]
            travel_km += haversine_km(lat1, lon1, lat2, lon2)
            t_prev = _parse_kickoff(prev["kickoff_utc"])
            t_next = _parse_kickoff(nxt["kickoff_utc"])
            rest_gaps.append((t_next - t_prev).total_seconds() / 86400.0)
            tz_shifts += abs(
                _utc_offset_hours(tz2, t_next) - _utc_offset_hours(tz1, t_prev)
            )
        avg_rest = sum(rest_gaps) / len(rest_gaps) if len(rest_gaps) != 0 else 0.0
        rows.append({
            "team": team,
            "travel_km": travel_km,
            "avg_rest_days": avg_rest,
            "tz_shifts": tz_shifts,
        })

    return pd.DataFrame(rows).sort_values("team").reset_index(drop=True)


def _zscore(values: pd.Series) -> pd.Series:
    """Unclipped z-score; constant/empty series → zeros."""
    if len(values) == 0:
        return values.astype(float)
    std = float(values.std(ddof=0))
    if std == 0.0:
        return pd.Series(0.0, index=values.index)
    return (values - float(values.mean())) / std


def _load_research(
    path: Path,
    score_cols: dict[str, tuple[float, float]],
    n_teams: int,
) -> pd.DataFrame | None:
    """Load a research CSV; None + warning when absent; raise on partial coverage.

    score_cols maps column name → (lo, hi) valid range.
    """
    if not path.exists():
        print(f"  WARNING: {path.name} missing — its alpha components zeroed for all teams.")
        return None
    df = pd.read_csv(path)
    if len(df) != n_teams:
        raise ValueError(
            f"{path.name} coverage failed — expected {n_teams} teams, got {len(df)}"
        )
    for col, (lo, hi) in score_cols.items():
        vals = pd.to_numeric(df[col], errors="coerce")
        if vals.isna().any() or not vals.between(lo, hi).all():
            raise ValueError(f"{path.name}: column {col} outside [{lo}, {hi}] or NaN")
        df[col] = vals
    return df


def build_alpha_features(
    cfg: dict,
    data_dir: Path = _DATA,
    city_geo: dict[str, tuple[float, float, str, int]] | None = None,
) -> pd.DataFrame:
    """Merge travel + research signals into a capped per-team Elo offset.

    Components (each scaled to [-1, 1] except diaspora in [0, 1]):
      s_travel   — computed from the schedule (more km / less rest ⇒ negative)
      s_fatigue  — fatigue_minutes_index from crowd research
      s_fifa     — fifa_political_edge from politics research
      s_ref      — ref_bias_edge from politics research
      s_diaspora — diaspora_share; FORCED to 0.0 for hosts (user decision)

    alpha_elo_offset = clip(sum(weight_i * s_i), -cap_elo, +cap_elo)
    """
    if city_geo is None:
        from weather import CITY_GEO
        city_geo = CITY_GEO

    import json as _json
    with open(data_dir / "schedule.json", encoding="utf-8") as fh:
        schedule = _json.load(fh)

    df = compute_travel_features(schedule, city_geo)
    n = len(df)

    # Travel burden: more km and less rest are both burdens (negative signal).
    burden = 0.6 * _zscore(df["travel_km"]) + 0.4 * (-_zscore(df["avg_rest_days"]))
    df["s_travel"] = -scale_signal(burden)

    politics = _load_research(
        data_dir / "alpha_research_politics.csv",
        {"fifa_political_edge": (-1.0, 1.0), "ref_bias_edge": (-1.0, 1.0)},
        n,
    )
    crowd = _load_research(
        data_dir / "alpha_research_crowd.csv",
        {"diaspora_share": (0.0, 1.0), "fatigue_minutes_index": (-1.0, 1.0)},
        n,
    )

    if politics is not None:
        pol = politics.set_index("team")
        df["s_fifa"] = df["team"].map(pol["fifa_political_edge"]).fillna(0.0)
        df["s_ref"] = df["team"].map(pol["ref_bias_edge"]).fillna(0.0)
    else:
        df["s_fifa"] = 0.0
        df["s_ref"] = 0.0

    if crowd is not None:
        crw = crowd.set_index("team")
        df["s_fatigue"] = df["team"].map(crw["fatigue_minutes_index"]).fillna(0.0)
        df["s_diaspora"] = df["team"].map(crw["diaspora_share"]).fillna(0.0)
    else:
        df["s_fatigue"] = 0.0
        df["s_diaspora"] = 0.0

    # User decision: hosts stay neutral — no diaspora/home edge for USA/Mexico/Canada.
    df.loc[df["team"].isin(HOST_TEAMS), "s_diaspora"] = 0.0

    w = cfg["alpha"]["weights"]
    cap = float(cfg["alpha"]["cap_elo"])
    raw = (
        w["fifa_political_edge"] * df["s_fifa"]
        + w["ref_bias_edge"] * df["s_ref"]
        + w["fatigue"] * df["s_fatigue"]
        + w["travel"] * df["s_travel"]
        + w["diaspora"] * df["s_diaspora"]
    )
    df["alpha_elo_offset"] = raw.clip(-cap, cap)
    df["generated_at"] = datetime.now(tz=ZoneInfo("UTC")).isoformat()

    cols = [
        "team", "travel_km", "avg_rest_days", "tz_shifts", "s_travel", "s_fatigue",
        "s_fifa", "s_ref", "s_diaspora", "alpha_elo_offset", "generated_at",
    ]
    return df[cols]


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        import yaml
        with open(_ROOT / "config.yaml", encoding="utf-8") as fh:
            cfg = yaml.safe_load(fh)
        df = build_alpha_features(cfg)
        out = _DATA / "alpha_features.csv"
        df.to_csv(out, index=False)
        top = df.reindex(df["alpha_elo_offset"].abs().sort_values(ascending=False).index)
        print(f"Wrote {out} ({len(df)} teams)")
        print("Top-5 |alpha_elo_offset|:")
        for _, row in top.head(5).iterrows():
            print(f"  {row['team']:20s} {row['alpha_elo_offset']:+.1f}")
    else:
        print("Usage: python -m src.alpha build")
        sys.exit(1)


if __name__ == "__main__":
    main()
