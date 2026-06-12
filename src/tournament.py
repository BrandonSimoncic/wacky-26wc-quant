"""
2026 FIFA World Cup tournament resolver.

Implements:
- Group standings with official tiebreakers
- Third-place ranking across groups
- R32 slot assignment per the official FIFA table (495 combos)
- Knockout progression: R32 → R16 → QF
- fetch_played_results(): scrapes actual match results from Wikipedia
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

# Re-export fetch_played_results from results_fetcher for convenience
from results_fetcher import fetch_played_results as fetch_played_results  # noqa: F401

# ─────────────────────────────────────────────
# Paths
# ─────────────────────────────────────────────
_DATA_DIR = Path(__file__).parent.parent / "data"
_GROUPS_FILE = _DATA_DIR / "groups.json"
_SCHEDULE_FILE = _DATA_DIR / "schedule.json"
_COMBOS_FILE = _DATA_DIR / "raw" / "third_place_combos.json"

# ─────────────────────────────────────────────
# Data loading
# ─────────────────────────────────────────────

def load_groups() -> list[dict]:
    """Return list of {"name": "A", "teams": [...]} dicts (12 groups)."""
    with open(_GROUPS_FILE, encoding="utf-8") as fh:
        return json.load(fh)["groups"]


def load_schedule() -> list[dict]:
    """Return list of match dicts (104 matches)."""
    with open(_SCHEDULE_FILE, encoding="utf-8") as fh:
        return json.load(fh)["matches"]


def load_third_place_combos() -> dict[str, dict[str, str]]:
    """Return {combo_key → {slot → '3X'}} for all 495 combinations.

    combo_key is the sorted concatenation of 8 group letters, e.g. 'ABCDEFGH'.
    slot is one of '1A','1B','1D','1E','1G','1I','1K','1L'.
    value is the 3rd-place group source, e.g. '3C'.
    """
    with open(_COMBOS_FILE, encoding="utf-8") as fh:
        return json.load(fh)


# ─────────────────────────────────────────────
# Group standings
# ─────────────────────────────────────────────

def _init_record(team: str) -> dict:
    return {
        "team": team,
        "played": 0,
        "won": 0,
        "drawn": 0,
        "lost": 0,
        "gf": 0,
        "ga": 0,
        "gd": 0,
        "pts": 0,
        "yc": 0,       # yellow cards (fair-play)
        "rc_ind": 0,   # indirect reds (2nd yellow)
        "rc_dir": 0,   # direct reds
        "rc_ydir": 0,  # yellow + direct red
    }


def _apply_result(rec: dict, gf: int, ga: int, won: bool, drawn: bool,
                  yc: int = 0, rc_ind: int = 0, rc_dir: int = 0, rc_ydir: int = 0) -> None:
    rec["played"] += 1
    rec["gf"] += gf
    rec["ga"] += ga
    rec["gd"] += gf - ga
    rec["yc"] += yc
    rec["rc_ind"] += rc_ind
    rec["rc_dir"] += rc_dir
    rec["rc_ydir"] += rc_ydir
    if won:
        rec["won"] += 1
        rec["pts"] += 3
    elif drawn:
        rec["drawn"] += 1
        rec["pts"] += 1
    else:
        rec["lost"] += 1


def _fair_play_score(rec: dict) -> int:
    """Lower is better (deductions are negative points).

    Yellow card: -1
    Indirect red (2nd yellow): -3
    Direct red: -4
    Yellow + direct red: -5
    """
    return (
        -1 * rec["yc"]
        + -3 * rec["rc_ind"]
        + -4 * rec["rc_dir"]
        + -5 * rec["rc_ydir"]
    )


def compute_all_standings(
    groups: list[dict],
    results: list[dict],
    fifa_ranking: dict[str, int] | None = None,
) -> dict[str, list[dict]]:
    """Return standings for all 12 groups, keyed by group name.

    Applies the full official tiebreaker chain:
    a) Points in all group matches
    b-d) H2H: points, GD, goals — among tied teams only
    Reapply b-d among still-tied subset
    e) Global GD
    f) Global goals scored
    g) Fair-play (yellow/red cards)
    h-i) FIFA ranking (current, then older)
    j) Drawing of lots (randomly broken, stable sort fallback)
    """
    group_results: dict[str, list[dict]] = {}
    for g in groups:
        name = g["name"]
        grp_matches = [
            m for m in results
            if m.get("group") == name and "home_goals" in m
        ]
        group_results[name] = grp_matches

    all_standings: dict[str, list[dict]] = {}
    for g in groups:
        name = g["name"]
        teams = g["teams"]
        grp_matches = group_results[name]
        standings = _compute_group_standing(name, teams, grp_matches, fifa_ranking)
        all_standings[name] = standings
    return all_standings


def _compute_group_standing(
    group_name: str,
    teams: list[str],
    results: list[dict],
    fifa_ranking: dict[str, int] | None,
) -> list[dict]:
    """Full tiebreaker resolution for one group."""
    records: dict[str, dict] = {t: _init_record(t) for t in teams}

    for match in results:
        home, away = match["home"], match["away"]
        if home not in records or away not in records:
            continue
        hg, ag = match["home_goals"], match["away_goals"]
        drawn = hg == ag

        _apply_result(
            records[home], hg, ag, won=(hg > ag), drawn=drawn,
            yc=match.get("home_yc", 0),
            rc_ind=match.get("home_rc_ind", 0),
            rc_dir=match.get("home_rc_dir", 0),
            rc_ydir=match.get("home_rc_ydir", 0),
        )
        _apply_result(
            records[away], ag, hg, won=(ag > hg), drawn=drawn,
            yc=match.get("away_yc", 0),
            rc_ind=match.get("away_rc_ind", 0),
            rc_dir=match.get("away_rc_dir", 0),
            rc_ydir=match.get("away_rc_ydir", 0),
        )

    ordered = _rank_teams(teams, records, results, fifa_ranking)

    standings = []
    for rank, team in enumerate(ordered, 1):
        row = dict(records[team])
        row["rank"] = rank
        row["group"] = group_name
        standings.append(row)
    return standings


def _rank_teams(
    teams: list[str],
    records: dict[str, dict],
    results: list[dict],
    fifa_ranking: dict[str, int] | None,
) -> list[str]:
    """Sort teams using the complete tiebreaker chain. Returns ordered list."""
    # Step 1: sort by points
    by_pts: dict[int, list[str]] = {}
    for t in teams:
        p = records[t]["pts"]
        by_pts.setdefault(p, []).append(t)

    ordered: list[str] = []
    for pts in sorted(by_pts.keys(), reverse=True):
        tied = by_pts[pts]
        if len(tied) == 1:
            ordered.extend(tied)
        else:
            # Apply H2H tiebreakers within this pts group
            ordered.extend(_break_h2h(tied, records, results, fifa_ranking))
    return ordered


def _break_h2h(
    tied: list[str],
    all_records: dict[str, dict],
    all_results: list[dict],
    fifa_ranking: dict[str, int] | None,
) -> list[str]:
    """Break ties among teams with equal points via H2H, then overall criteria."""
    if len(tied) == 1:
        return tied

    # Build H2H records among just these teams
    h2h_records: dict[str, dict] = {t: _init_record(t) for t in tied}
    h2h_results = [
        m for m in all_results
        if m.get("home") in h2h_records and m.get("away") in h2h_records
        and "home_goals" in m
    ]

    for m in h2h_results:
        home, away = m["home"], m["away"]
        hg, ag = m["home_goals"], m["away_goals"]
        drawn = hg == ag
        _apply_result(h2h_records[home], hg, ag, won=(hg > ag), drawn=drawn)
        _apply_result(h2h_records[away], ag, hg, won=(ag > hg), drawn=drawn)

    def _h2h_sort_key(t: str) -> tuple:
        r = h2h_records[t]
        ar = all_records[t]
        fp = _fair_play_score(ar)
        ranking = fifa_ranking.get(t, 999) if fifa_ranking else 999
        return (
            -r["pts"],     # a) H2H points
            -r["gd"],      # b) H2H GD
            -r["gf"],      # c) H2H goals scored
            -ar["gd"],     # d) overall GD
            -ar["gf"],     # e) overall goals scored
            -fp,           # f) fair-play (lower deductions = better = more negative)
            ranking,       # g) FIFA ranking
            t,             # h) drawing of lots (stable alphabetic fallback)
        )

    sorted_tied = sorted(tied, key=_h2h_sort_key)

    # Now check if any subset is STILL tied after H2H — reapply H2H within that subset
    result: list[str] = []
    i = 0
    while i < len(sorted_tied):
        j = i + 1
        while j < len(sorted_tied):
            if _h2h_sort_key(sorted_tied[i]) == _h2h_sort_key(sorted_tied[j]):
                j += 1
            else:
                break
        group = sorted_tied[i:j]
        if len(group) > 1:
            # Reapply H2H strictly within this subset
            result.extend(_break_h2h_strict(group, all_results, all_records, fifa_ranking))
        else:
            result.extend(group)
        i = j
    return result


def _break_h2h_strict(
    subset: list[str],
    all_results: list[dict],
    all_records: dict[str, dict],
    fifa_ranking: dict[str, int] | None,
) -> list[str]:
    """Reapply H2H criteria among a still-tied subset."""
    h2h_records: dict[str, dict] = {t: _init_record(t) for t in subset}
    for m in all_results:
        home, away = m.get("home"), m.get("away")
        if home in h2h_records and away in h2h_records and "home_goals" in m:
            hg, ag = m["home_goals"], m["away_goals"]
            drawn = hg == ag
            _apply_result(h2h_records[home], hg, ag, won=(hg > ag), drawn=drawn)
            _apply_result(h2h_records[away], ag, hg, won=(ag > hg), drawn=drawn)

    def key(t: str) -> tuple:
        r = h2h_records[t]
        ar = all_records[t]
        fp = _fair_play_score(ar)
        ranking = fifa_ranking.get(t, 999) if fifa_ranking else 999
        return (-r["pts"], -r["gd"], -r["gf"], -ar["gd"], -ar["gf"], -fp, ranking, t)

    return sorted(subset, key=key)


# ─────────────────────────────────────────────
# Third-place ranking
# ─────────────────────────────────────────────

def rank_third_place(
    all_standings: dict[str, list[dict]],
    fifa_ranking: dict[str, int] | None = None,
) -> list[dict]:
    """Rank all 12 third-placed teams; return top 8 in order.

    Official criteria:
    1. Points
    2. Goal difference
    3. Goals scored
    4. Fair-play (same deduction table as group stage)
    5. FIFA ranking
    """
    third_placed: list[dict] = []
    for grp_name, standings in all_standings.items():
        # rank 3 is index 2
        if len(standings) >= 3:
            row = dict(standings[2])
            third_placed.append(row)

    def _3rd_key(r: dict) -> tuple:
        fp = _fair_play_score(r)
        ranking = fifa_ranking.get(r["team"], 999) if fifa_ranking else 999
        return (-r["pts"], -r["gd"], -r["gf"], -fp, ranking, r["team"])

    ranked = sorted(third_placed, key=_3rd_key)
    return ranked  # All 12 — caller takes [:8] for qualifiers


# ─────────────────────────────────────────────
# R32 slot assignment
# ─────────────────────────────────────────────

# Slot → R32 match number mapping
# The 8 slots where 3rd-place teams play are:
THIRD_PLACE_SLOTS: dict[str, int] = {
    "1A": 79,   # Match 79: 1A vs 3rd C/E/F/H/I
    "1B": 85,   # Match 85: 1B vs 3rd E/F/G/I/J
    "1D": 81,   # Match 81: 1D vs 3rd B/E/F/I/J
    "1E": 74,   # Match 74: 1E vs 3rd A/B/C/D/F
    "1G": 82,   # Match 82: 1G vs 3rd A/E/H/I/J
    "1I": 77,   # Match 77: 1I vs 3rd C/D/F/G/H
    "1K": 87,   # Match 87: 1K vs 3rd D/E/I/J/L
    "1L": 80,   # Match 80: 1L vs 3rd E/H/I/J/K
}


def get_third_place_slot_assignment(qualifying_groups: list[str]) -> dict[str, str]:
    """Return the official slot assignment for a given set of 8 qualifying 3rd-place groups.

    Args:
        qualifying_groups: List of 8 group letters (e.g. ['A','B','C','D','E','F','G','H']).

    Returns:
        Dict mapping slot → '3X' (e.g. {'1A': '3C', '1B': '3F', ...}).

    Raises:
        KeyError: If the combination isn't in the official 495-entry table.
    """
    if len(qualifying_groups) != 8:
        raise ValueError(f"Expected 8 qualifying groups, got {len(qualifying_groups)}")
    combo_key = "".join(sorted(qualifying_groups))
    combos = load_third_place_combos()
    if combo_key not in combos:
        raise KeyError(f"Combination '{combo_key}' not found in official table")
    return combos[combo_key]


# ─────────────────────────────────────────────
# Knockout bracket progression
# ─────────────────────────────────────────────

# R32 match bracket: match_num → (home_source, away_source)
# Source codes: '1X' = winner group X, '2X' = runner-up group X,
#               'W<n>' = winner of match n
R32_BRACKET: dict[int, tuple[str, str]] = {
    73: ("2A", "2B"),
    74: ("1E", "3ABCDF"),   # 3rd-place slot resolved via table
    75: ("1F", "2C"),
    76: ("1C", "2F"),
    77: ("1I", "3CDFGH"),
    78: ("2E", "2I"),
    79: ("1A", "3CEFHI"),
    80: ("1L", "3EHIJK"),
    81: ("1D", "3BEFIJ"),
    82: ("1G", "3AEHIJ"),
    83: ("2K", "2L"),
    84: ("1H", "2J"),
    85: ("1B", "3EFGIJ"),
    86: ("1J", "2H"),
    87: ("1K", "3DEIJL"),
    88: ("2D", "2G"),
}

R16_BRACKET: dict[int, tuple[str, str]] = {
    89: ("W74", "W77"),
    90: ("W73", "W75"),
    91: ("W76", "W78"),
    92: ("W79", "W80"),
    93: ("W83", "W84"),
    94: ("W81", "W82"),
    95: ("W86", "W88"),
    96: ("W85", "W87"),
}

QF_BRACKET: dict[int, tuple[str, str]] = {
    97: ("W89", "W90"),
    98: ("W91", "W92"),
    99: ("W93", "W94"),
    100: ("W95", "W96"),
}

SF_BRACKET: dict[int, tuple[str, str]] = {
    101: ("W97", "W98"),
    102: ("W99", "W100"),
}

FINAL_BRACKET: dict[int, tuple[str, str]] = {
    103: ("L101", "L102"),   # 3rd-place match
    104: ("W101", "W102"),   # Final
}


def simulate_knockout(
    group_standings: dict[str, list[dict]],
    third_ranked: list[dict],
    win_prob_fn,
) -> dict[str, Any]:
    """Simulate the full knockout stage.

    Args:
        group_standings: {group_letter → [standing_dicts...]} (rank 1 = index 0)
        third_ranked: All 12 3rd-place teams sorted best→worst; top 8 qualify.
        win_prob_fn: Callable(team_a, team_b) → float probability team_a wins.

    Returns:
        Dict with keys:
          'r32_winners': {match_num → team}
          'r16_winners': {match_num → team}
          'qf_winners':  {match_num → team}
          'qf_teams':    list of 8 QF teams (winners of r16)
          'sf_teams':    list of 4 SF teams
          'finalists':   list of 2 finalist teams
          'champion':    string — the winner
    """
    top8_third = third_ranked[:8]
    qualifying_groups = [r["group"] for r in top8_third]
    slot_assignment = get_third_place_slot_assignment(qualifying_groups)

    def _resolve_slot(slot: str, match_winners: dict[int, str]) -> str:
        if slot.startswith("W"):
            m = int(slot[1:])
            return match_winners[m]
        if slot.startswith("L"):
            raise ValueError("Loser slots not supported in simulate_knockout")
        if slot[0].isdigit() and slot[1].isalpha():
            rank = int(slot[0])
            grp = slot[1]
            return group_standings[grp][rank - 1]["team"]
        if slot.startswith("3"):
            # third-place slot — resolved via slot_assignment
            # e.g. "3ABCDF" is the away_slot description; actual team from top8
            # The slot key format in bracket is like "3ABCDF" but that's the
            # eligible groups description, not a direct lookup.
            # The actual team is determined by which slot they're assigned to.
            raise ValueError(f"Use _resolve_third_slot for slot {slot}")
        raise ValueError(f"Unknown slot format: {slot}")

    def _resolve_third_slot_for_match(match_num: int, match_winners: dict) -> str:
        """Find which 3rd-place team is assigned to the given R32 match."""
        # THIRD_PLACE_SLOTS maps slot code (e.g. '1A') to match_num
        slot_code = next(k for k, v in THIRD_PLACE_SLOTS.items() if v == match_num)
        third_group_src = slot_assignment[slot_code]  # e.g. '3C'
        third_group = third_group_src[1]  # e.g. 'C'
        # Find that team in top8_third
        for rec in top8_third:
            if rec["group"] == third_group:
                return rec["team"]
        raise ValueError(f"No 3rd-place team found for group {third_group}")

    def _pick_winner(a: str, b: str) -> str:
        p = win_prob_fn(a, b)
        import random
        return a if random.random() < p else b

    match_winners: dict[int, str] = {}

    # R32
    for m_num, (home_slot, away_slot) in R32_BRACKET.items():
        # Resolve home
        if home_slot[0].isdigit():
            rank, grp = int(home_slot[0]), home_slot[1]
            home_team = group_standings[grp][rank - 1]["team"]
        else:
            home_team = _resolve_slot(home_slot, match_winners)

        # Resolve away — may be a 3rd-place slot
        if away_slot.startswith("3") and len(away_slot) > 2:
            # This is a 3rd-place eligibility descriptor (e.g. "3ABCDF")
            away_team = _resolve_third_slot_for_match(m_num, match_winners)
        elif away_slot[0].isdigit():
            rank, grp = int(away_slot[0]), away_slot[1]
            away_team = group_standings[grp][rank - 1]["team"]
        else:
            away_team = _resolve_slot(away_slot, match_winners)

        match_winners[m_num] = _pick_winner(home_team, away_team)

    # R16
    for m_num, (hs, as_) in R16_BRACKET.items():
        home_team = match_winners[int(hs[1:])]
        away_team = match_winners[int(as_[1:])]
        match_winners[m_num] = _pick_winner(home_team, away_team)

    # QF
    qf_teams: list[str] = []
    for m_num, (hs, as_) in QF_BRACKET.items():
        home_team = match_winners[int(hs[1:])]
        away_team = match_winners[int(as_[1:])]
        winner = _pick_winner(home_team, away_team)
        match_winners[m_num] = winner
        qf_teams.extend([home_team, away_team])


    # SF
    sf_teams: list[str] = []
    for m_num, (hs, as_) in SF_BRACKET.items():
        home_team = match_winners[int(hs[1:])]
        away_team = match_winners[int(as_[1:])]
        winner = _pick_winner(home_team, away_team)
        match_winners[m_num] = winner
        sf_teams.extend([home_team, away_team])

    finalists = [match_winners[101], match_winners[102]]
    champion = _pick_winner(finalists[0], finalists[1])

    return {
        "r32_winners": {k: v for k, v in match_winners.items() if k in R32_BRACKET},
        "r16_winners": {k: v for k, v in match_winners.items() if k in R16_BRACKET},
        "qf_winners":  {k: v for k, v in match_winners.items() if k in QF_BRACKET},
        "qf_teams":    sorted(set(qf_teams)),
        "sf_teams":    sorted(set(sf_teams)),
        "finalists":   finalists,
        "champion":    champion,
    }


# ─────────────────────────────────────────────
# Convenience helpers
# ─────────────────────────────────────────────

def get_group_for_team(team: str, groups: list[dict]) -> str | None:
    """Return the group letter for a given team, or None if not found."""
    for g in groups:
        if team in g["teams"]:
            return g["name"]
    return None
