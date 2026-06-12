"""
World Football Elo Rating Pipeline
===================================
Usage:
    python -m src.elo refresh

Produces:
    data/elo_current.csv          -- team, rating (canonical names)
    data/training_matches.parquet -- 2010+ matches with pre-match Elo columns
    data/raw/unmapped_elo.txt     -- team strings that did not map to canonical
"""

from __future__ import annotations

import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).parent.parent

# ---------------------------------------------------------------------------
# Canonical name alias table (from CLAUDE.md + groups.json authoritative list)
# ---------------------------------------------------------------------------
ALIAS_MAP: dict[str, str] = {
    # USA
    "united states": "USA",
    "united states of america": "USA",
    "u.s.a.": "USA",
    "us": "USA",
    # Türkiye
    "turkey": "Türkiye",
    "turkiye": "Türkiye",
    # Korea Republic (groups.json canonical name)
    "south korea": "Korea Republic",
    "korea, republic of": "Korea Republic",
    "s. korea": "Korea Republic",
    "korea (rep.)": "Korea Republic",
    # Korea DPR
    "north korea": "Korea DPR",
    "dpr korea": "Korea DPR",
    "korea, dpr": "Korea DPR",
    # IR Iran
    "iran": "IR Iran",
    "islamic republic of iran": "IR Iran",
    # Republic of Ireland  (not in WC2026 but normalize for Elo history)
    "ireland": "Republic of Ireland",
    "ireland republic": "Republic of Ireland",
    "eire": "Republic of Ireland",
    "roi": "Republic of Ireland",
    # Côte d'Ivoire  (not in WC2026 but normalize for Elo history)
    "ivory coast": "Côte d'Ivoire",
    "cote d'ivoire": "Côte d'Ivoire",
    "cote divoire": "Côte d'Ivoire",
    # Czechia
    "czech republic": "Czechia",
    "czech rep.": "Czechia",
    # Cabo Verde  (not in WC2026)
    "cape verde": "Cabo Verde",
    "cape verde islands": "Cabo Verde",
    # China PR  (not in WC2026)
    "china": "China PR",
    "p.r. china": "China PR",
    "chinese": "China PR",
    # DR Congo  (not in WC2026)
    "democratic republic of the congo": "DR Congo",
    "congo dr": "DR Congo",
    "congo-kinshasa": "DR Congo",
    # Congo  (not in WC2026)
    "republic of the congo": "Congo",
    "congo-brazzaville": "Congo",
    # North Macedonia  (not in WC2026)
    "macedonia": "North Macedonia",
    "fyr macedonia": "North Macedonia",
    "fyrom": "North Macedonia",
    # Bosnia and Herzegovina  (not in WC2026)
    "bosnia": "Bosnia and Herzegovina",
    "bosnia-herzegovina": "Bosnia and Herzegovina",
    "bih": "Bosnia and Herzegovina",
    # UAE  (not in WC2026)
    "uae": "United Arab Emirates",
    # Saudi Arabia
    "ksa": "Saudi Arabia",
    "saudi": "Saudi Arabia",
    # Curaçao  (not in WC2026)
    "curacao": "Curaçao",
    # Trinidad and Tobago  (not in WC2026)
    "trinidad & tobago": "Trinidad and Tobago",
    "t&t": "Trinidad and Tobago",
    # Antigua and Barbuda  (not in WC2026)
    "antigua & barbuda": "Antigua and Barbuda",
    # United States Virgin Islands  (not in WC2026)
    "us virgin islands": "United States Virgin Islands",
    "u.s. virgin islands": "United States Virgin Islands",
}


def normalize_team(name: str, canonical_lower: dict[str, str]) -> tuple[str, bool]:
    """
    Map a team string to its canonical form.

    Args:
        name: Raw team name from an external source.
        canonical_lower: Pre-built {lowercase_canonical -> canonical} lookup dict.

    Returns:
        (canonical_name, was_mapped) where was_mapped=False means the name
        passed through unchanged (either already canonical or unknown).
    """
    lname = name.lower()

    # 1. Direct canonical match (case-insensitive, O(1))
    if lname in canonical_lower:
        return canonical_lower[lname], True

    # 2. Alias table lookup; re-check canonical set for the resolved target
    if lname in ALIAS_MAP:
        mapped = ALIAS_MAP[lname]
        mapped_lower = mapped.lower()
        if mapped_lower in canonical_lower:
            return canonical_lower[mapped_lower], True
        return mapped, True

    # 3. Return as-is (unknown mapping)
    return name, False


# ---------------------------------------------------------------------------
# K-factor classification
# ---------------------------------------------------------------------------

def tournament_importance(tournament: str) -> int:
    """Return K-factor for a given tournament string."""
    t = tournament.strip()

    # K=60: World Cup finals
    if t == "FIFA World Cup":
        return 60

    # K=50: continental championship finals
    if t in {
        "UEFA Euro",
        "Copa América",
        "African Cup of Nations",
        "Gold Cup",
        "AFC Asian Cup",
        "Confederations Cup",
        "CONCACAF Championship",
        "Pan American Championship",
        "CONMEBOL–UEFA Cup of Champions",
    }:
        return 50

    # K=40: World Cup / continental qualifiers, Nations League
    if any(
        keyword in t
        for keyword in [
            "qualification",
            "qualifier",
            "Nations League",
            "Nations Cup",
        ]
    ):
        return 40

    # K=30: other official tournaments
    if t != "Friendly":
        return 30

    # K=20: friendlies
    return 20


# ---------------------------------------------------------------------------
# Goal-difference multiplier
# ---------------------------------------------------------------------------

def goal_diff_multiplier(margin: int) -> float:
    """Return G (goal-difference multiplier) given absolute goal margin."""
    if margin <= 1:
        return 1.0
    if margin == 2:
        return 1.5
    return (11 + margin) / 8.0


# ---------------------------------------------------------------------------
# Main Elo pipeline
# ---------------------------------------------------------------------------

def load_canonical_teams() -> set[str]:
    """Load canonical team names from data/groups.json."""
    groups_path = PROJECT_ROOT / "data" / "groups.json"
    if not groups_path.exists():
        return set()
    with open(groups_path) as f:
        data = json.load(f)
    teams: set[str] = set()
    for group in data.get("groups", []):
        teams.update(group["teams"])
    return teams


def download_results() -> Path:
    """Download martj42 results.csv to data/raw/. Returns path to file."""
    raw_dir = PROJECT_ROOT / "data" / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    dest = raw_dir / "results.csv"

    primary_url = (
        "https://raw.githubusercontent.com/martj42/international_results/master/results.csv"
    )
    fallback_url = (
        "https://github.com/martj42/international_results/raw/master/results.csv"
    )

    for url in [primary_url, fallback_url]:
        result = subprocess.run(
            ["curl", "-sf", url, "-o", str(dest)],
            capture_output=True,
        )
        if result.returncode == 0 and dest.exists() and dest.stat().st_size > 10000:
            print(f"Downloaded results.csv from: {url}")
            return dest
        print(f"Failed to download from: {url}")

    if dest.exists() and dest.stat().st_size > 10000:
        print("Using cached results.csv (download failed)")
        return dest

    raise RuntimeError("Could not download results.csv and no cached copy found.")


def run_elo_pipeline(verbose: bool = True) -> dict:
    """
    Full pipeline:
      1. Download results.csv
      2. Normalize team names
      3. Build Elo ratings from 1994
      4. Write data/elo_current.csv and data/training_matches.parquet

    Returns a dict with stats for reporting.
    """
    try:
        import pandas as pd
    except ImportError as e:
        raise ImportError("pandas required: uv add pandas") from e

    # ------------------------------------------------------------------
    # 1. Download / load
    # ------------------------------------------------------------------
    csv_path = download_results()
    df = pd.read_csv(csv_path, parse_dates=["date"])

    raw_rows = len(df)
    if verbose:
        print(f"Raw rows: {raw_rows}")

    # Drop rows with missing scores (future scheduled matches)
    df = df.dropna(subset=["home_score", "away_score"])
    if verbose:
        print(f"Rows with scores: {len(df)} (dropped {raw_rows - len(df)} future/no-score rows)")

    # ------------------------------------------------------------------
    # 2. Load canonical names and build O(1) lookup
    # ------------------------------------------------------------------
    canonical_teams = load_canonical_teams()
    canonical_lower: dict[str, str] = {ct.lower(): ct for ct in canonical_teams}

    # ------------------------------------------------------------------
    # 3. Normalize team names via the single normalize_team() function
    # ------------------------------------------------------------------
    unmapped_teams: set[str] = set()

    def normalize(name: str) -> str:
        canonical, was_mapped = normalize_team(name, canonical_lower)
        if not was_mapped:
            unmapped_teams.add(name)
        return canonical

    df["home_team"] = df["home_team"].apply(normalize)
    df["away_team"] = df["away_team"].apply(normalize)

    # ------------------------------------------------------------------
    # 4. Filter to 1994+ for Elo building
    # ------------------------------------------------------------------
    df_elo = df[df["date"] >= "1994-01-01"].copy()
    df_elo = df_elo.sort_values("date").reset_index(drop=True)

    elo_rows = len(df_elo)
    if verbose:
        print(f"1994+ rows: {elo_rows}")

    # ------------------------------------------------------------------
    # 5. Build Elo ratings
    # ------------------------------------------------------------------
    HOME_ADVANTAGE = 100.0
    INITIAL_RATING = 1500.0

    ratings: dict[str, float] = {}

    # Pre-match Elo storage for training set
    pre_home_elo: list[float] = []
    pre_away_elo: list[float] = []
    importance_list: list[int] = []

    def get_rating(team: str) -> float:
        return ratings.get(team, INITIAL_RATING)

    for _, row in df_elo.iterrows():
        home = row["home_team"]
        away = row["away_team"]
        neutral = str(row["neutral"]).strip().upper() in ("TRUE", "1", "YES")
        tournament = row["tournament"]
        home_score = int(row["home_score"])
        away_score = int(row["away_score"])

        r_home = get_rating(home)
        r_away = get_rating(away)

        # Home advantage
        H = 0.0 if neutral else HOME_ADVANTAGE

        # Expected outcome
        dr = r_home - r_away + H
        W_e = 1.0 / (1.0 + 10.0 ** (-dr / 400.0))

        # Actual outcome
        if home_score > away_score:
            W = 1.0
        elif home_score == away_score:
            W = 0.5
        else:
            W = 0.0

        # K-factor
        K = tournament_importance(tournament)

        # Goal difference multiplier
        margin = abs(home_score - away_score)
        G = goal_diff_multiplier(margin)

        # Record pre-match state
        pre_home_elo.append(r_home)
        pre_away_elo.append(r_away)
        importance_list.append(K)

        # Update ratings
        delta = K * G * (W - W_e)
        ratings[home] = r_home + delta
        ratings[away] = r_away - delta

    # ------------------------------------------------------------------
    # 6. Attach pre-match Elo to df_elo
    # ------------------------------------------------------------------
    df_elo = df_elo.copy()
    df_elo["elo_home"] = pre_home_elo
    df_elo["elo_away"] = pre_away_elo
    df_elo["importance"] = importance_list
    df_elo["neutral"] = df_elo["neutral"].apply(
        lambda x: str(x).strip().upper() in ("TRUE", "1", "YES")
    )

    # ------------------------------------------------------------------
    # 7. Training set: 2010+
    # ------------------------------------------------------------------
    df_train = df_elo[df_elo["date"] >= "2010-01-01"].copy()
    train_rows = len(df_train)
    if verbose:
        print(f"2010+ rows: {train_rows}")

    # Min-rows guard
    if train_rows < 500:
        raise RuntimeError(
            f"BLOCKER: training set has only {train_rows} rows (< 500). "
            "Download or parse may have failed."
        )

    # ------------------------------------------------------------------
    # 8. Write outputs
    # ------------------------------------------------------------------
    data_dir = PROJECT_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    # elo_current.csv
    elo_csv_path = data_dir / "elo_current.csv"
    elo_records = sorted(ratings.items(), key=lambda x: -x[1])
    with open(elo_csv_path, "w") as f:
        f.write("team,rating\n")
        for team, rating in elo_records:
            f.write(f"{team},{rating:.4f}\n")

    if verbose:
        print(f"Wrote {len(elo_records)} teams to {elo_csv_path}")

    # training_matches.parquet
    parquet_path = data_dir / "training_matches.parquet"
    df_train.to_parquet(parquet_path, index=False)

    if verbose:
        print(f"Wrote {train_rows} rows to {parquet_path}")

    # unmapped_elo.txt
    unmapped_path = PROJECT_ROOT / "data" / "raw" / "unmapped_elo.txt"
    unmapped_sorted = sorted(unmapped_teams)
    with open(unmapped_path, "w") as f:
        for name in unmapped_sorted:
            f.write(name + "\n")

    if verbose:
        print(f"Unmapped teams: {len(unmapped_sorted)}")
        if unmapped_sorted:
            for name in unmapped_sorted[:20]:
                print(f"  UNMAPPED: {name!r}")

    # Top-10 Elo sanity check
    top10 = elo_records[:10]
    if verbose:
        print("\nTop-10 Elo ratings:")
        for i, (team, rating) in enumerate(top10, 1):
            print(f"  {i:2}. {team}: {rating:.1f}")

    # Sanity flag: check Spain/Argentina/France/Brazil are in top 10
    top10_names = {t for t, _ in top10}
    expected_top = {"Spain", "Argentina", "France", "Brazil"}
    missing_from_top10 = expected_top - top10_names
    if missing_from_top10:
        print(
            f"\nWARNING: Expected top teams missing from top-10: {missing_from_top10}"
        )
    else:
        print("\nSanity check PASSED: Spain/Argentina/France/Brazil all in top 10")

    return {
        "raw_rows": raw_rows,
        "elo_rows": elo_rows,
        "train_rows": train_rows,
        "unmapped_count": len(unmapped_sorted),
        "unmapped_teams": unmapped_sorted,
        "top10": top10,
        "elo_csv_path": str(elo_csv_path),
        "parquet_path": str(parquet_path),
        "unmapped_path": str(unmapped_path),
        "total_rated_teams": len(elo_records),
    }


def main() -> None:
    """CLI entrypoint: python -m src.elo refresh"""
    if len(sys.argv) < 2 or sys.argv[1] != "refresh":
        print("Usage: python -m src.elo refresh")
        sys.exit(1)

    print(f"=== Elo pipeline start: {datetime.now(timezone.utc).isoformat()} ===")
    stats = run_elo_pipeline(verbose=True)
    print(f"\n=== Elo pipeline complete: {datetime.now(timezone.utc).isoformat()} ===")
    print(f"Raw rows: {stats['raw_rows']}")
    print(f"1994+ Elo rows: {stats['elo_rows']}")
    print(f"2010+ Training rows: {stats['train_rows']}")
    print(f"Unmapped teams: {stats['unmapped_count']}")


if __name__ == "__main__":
    main()
