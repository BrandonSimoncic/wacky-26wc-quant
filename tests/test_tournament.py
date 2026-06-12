"""
Tests for src/tournament.py

Covers:
1. 3-way points tie resolves via the official tiebreaker chain
2. Third-place group combinations map to correct R32 slots (≥ 3 combos)
3. A fully simulated tournament yields exactly 8 QF teams
"""

import pytest
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from tournament import (
    _compute_group_standing,
    get_third_place_slot_assignment,
    simulate_knockout,
    load_groups,
    load_schedule,
)


# ─────────────────────────────────────────────
# Test 1: 3-way points tie resolution
# ─────────────────────────────────────────────

class TestTiebreakerChain:
    """Group stage tiebreaker: points → H2H GD → H2H goals → overall GD → fair-play."""

    def test_three_way_tie_resolves_by_h2h_goal_difference(self):
        """3 teams all on 6 pts; H2H GD separates 1st, then re-applied H2H resolves 2nd/3rd."""
        teams = ["P", "Q", "R", "S"]
        # All three-way tie on 6 pts (each beats S 1-0, then circular H2H results)
        # H2H among P, Q, R:
        #   P 3-0 Q → P H2H gd relative to Q: +3
        #   Q 2-0 R → Q H2H gd relative to R: +2
        #   R 1-0 P → R H2H gd relative to P: +1
        # H2H pts: all equal (3 each — each wins 1 H2H game)
        # H2H GD: P gf=3,ga=1 → gd=+2; Q gf=2,ga=3 → gd=-1; R gf=1,ga=2 → gd=-1
        # P wins on H2H GD; Q and R re-apply H2H: Q beat R 2-0 → Q second, R third
        results = [
            {"home": "P", "away": "Q", "home_goals": 3, "away_goals": 0},
            {"home": "Q", "away": "R", "home_goals": 2, "away_goals": 0},
            {"home": "R", "away": "P", "home_goals": 1, "away_goals": 0},
            {"home": "P", "away": "S", "home_goals": 1, "away_goals": 0},
            {"home": "Q", "away": "S", "home_goals": 1, "away_goals": 0},
            {"home": "R", "away": "S", "home_goals": 1, "away_goals": 0},
        ]
        standings = _compute_group_standing("T", teams, results, None)
        ordered = [s["team"] for s in standings]
        assert ordered[0] == "P", f"Expected P first (best H2H GD +2), got {ordered}"
        assert ordered[1] == "Q", f"Expected Q second (re-applied H2H beat R), got {ordered}"
        assert ordered[2] == "R", f"Expected R third, got {ordered}"
        assert ordered[3] == "S", f"Expected S last (0 pts), got {ordered}"

    def test_three_way_tie_resolves_by_fair_play_when_h2h_and_gd_equal(self):
        """All tiebreakers equal except fair-play; fewer cards wins."""
        teams = ["X", "Y", "Z", "W"]
        # X, Y, Z each on 3 pts with identical results
        # W is last
        # X beats W 1-0, Y beats W 1-0, Z beats W 1-0
        # X-Y draw 0-0, X-Z draw 0-0, Y-Z draw 0-0
        results = [
            {"home": "X", "away": "Y", "home_goals": 0, "away_goals": 0},
            {"home": "X", "away": "Z", "home_goals": 0, "away_goals": 0},
            {"home": "Y", "away": "Z", "home_goals": 0, "away_goals": 0},
            {"home": "X", "away": "W", "home_goals": 1, "away_goals": 0,
             "home_yc": 1},  # X gets a yellow card
            {"home": "Y", "away": "W", "home_goals": 1, "away_goals": 0},
            {"home": "Z", "away": "W", "home_goals": 1, "away_goals": 0},
        ]
        standings = _compute_group_standing("U", teams, results, None)
        ordered = [s["team"] for s in standings]
        # Y and Z have 0 cards, X has 1 yellow → X ranks below Y and Z
        assert ordered[0] in ("Y", "Z"), f"Expected Y or Z first, got {ordered[0]}"
        assert ordered[1] in ("Y", "Z"), f"Expected Y or Z second, got {ordered[1]}"
        assert ordered[2] == "X", f"Expected X third (more cards), got {ordered}"
        assert ordered[3] == "W", f"Expected W last, got {ordered}"

    def test_two_way_tie_h2h_points_first(self):
        """2-way tie on 6 pts; H2H points (P beat Q 2-0) directly resolves ranking."""
        teams = ["P", "Q", "R", "S"]
        # P and Q both on 6 pts
        # P: beat Q 2-0 (3pts), beat R 2-0 (3pts), lost to S 0-1 (0pts) = 6 pts
        # Q: lost to P 0-2 (0pts), beat R 2-0 (3pts), beat S 2-0 (3pts) = 6 pts
        # H2H between P and Q: P beat Q 2-0 → P has H2H pts=3, Q has H2H pts=0
        # P ranks above Q via H2H points
        results = [
            {"home": "P", "away": "Q", "home_goals": 2, "away_goals": 0},
            {"home": "P", "away": "R", "home_goals": 2, "away_goals": 0},
            {"home": "P", "away": "S", "home_goals": 0, "away_goals": 1},
            {"home": "Q", "away": "R", "home_goals": 2, "away_goals": 0},
            {"home": "Q", "away": "S", "home_goals": 2, "away_goals": 0},
            {"home": "R", "away": "S", "home_goals": 0, "away_goals": 0},
        ]
        standings = _compute_group_standing("V", teams, results, None)
        ordered = [s["team"] for s in standings]
        assert ordered[0] == "P", f"Expected P first (beat Q H2H 2-0), got {ordered}"
        assert ordered[1] == "Q", f"Expected Q second, got {ordered}"


# ─────────────────────────────────────────────
# Test 2: Third-place combination → R32 slot
# ─────────────────────────────────────────────

class TestThirdPlaceSlotAssignment:
    """Official FIFA R32 slot assignment for 8 qualifying 3rd-placed teams."""

    def test_combo_EFGHIJKL(self):
        """Groups E,F,G,H,I,J,K,L qualify → check 1E slot gets 3F."""
        slots = get_third_place_slot_assignment(list("EFGHIJKL"))
        # Verifiable from the table: combo EFGHIJKL → 1A=3E, 1B=3J, 1D=3I, 1E=3F, ...
        assert "1E" in slots
        assert slots["1E"] == "3F", f"Expected 1E→3F, got {slots['1E']}"
        # All 8 slot headers must be present
        for header in ("1A", "1B", "1D", "1E", "1G", "1I", "1K", "1L"):
            assert header in slots, f"Missing slot header {header}"

    def test_combo_ABCDEFGH(self):
        """Groups A,B,C,D,E,F,G,H qualify — first possible combo."""
        slots = get_third_place_slot_assignment(list("ABCDEFGH"))
        # Must have all slot headers
        for header in ("1A", "1B", "1D", "1E", "1G", "1I", "1K", "1L"):
            assert header in slots
        # All values must be 3X where X is in qualifying groups
        qualifying = set("ABCDEFGH")
        for slot, val in slots.items():
            src_grp = val[1]  # e.g. '3C' → 'C'
            assert src_grp in qualifying, f"Slot {slot}={val} references non-qualifying group {src_grp}"

    def test_combo_DEGHIJKL(self):
        """Groups D,E,G,H,I,J,K,L qualify — verify consistency."""
        slots = get_third_place_slot_assignment(list("DEGHIJKL"))
        for header in ("1A", "1B", "1D", "1E", "1G", "1I", "1K", "1L"):
            assert header in slots
        qualifying = set("DEGHIJKL")
        for slot, val in slots.items():
            src_grp = val[1]
            assert src_grp in qualifying, f"Slot {slot}={val} references non-qualifying group"

    def test_combo_ABCDEFIJ(self):
        """Another valid combo from the middle of the table."""
        slots = get_third_place_slot_assignment(list("ABCDEFIJ"))
        for header in ("1A", "1B", "1D", "1E", "1G", "1I", "1K", "1L"):
            assert header in slots
        qualifying = set("ABCDEFIJ")
        for slot, val in slots.items():
            src_grp = val[1]
            assert src_grp in qualifying, f"Slot {slot}={val} references non-qualifying group"

    def test_invalid_combination_raises(self):
        """7 groups should raise ValueError."""
        with pytest.raises(ValueError):
            get_third_place_slot_assignment(list("ABCDEFG"))

    def test_all_495_combos_have_8_unique_slots(self):
        """Every combination in the table yields 8 distinct slot assignments."""
        from tournament import load_third_place_combos
        combos = load_third_place_combos()
        assert len(combos) == 495, f"Expected 495 combinations, got {len(combos)}"
        for key, slots in combos.items():
            assert len(slots) == 8, f"Combo {key} has {len(slots)} slots"
            values = list(slots.values())
            assert len(set(values)) == 8, f"Combo {key} has duplicate slot assignments: {values}"


# ─────────────────────────────────────────────
# Test 3: Full tournament simulation → exactly 8 QF teams
# ─────────────────────────────────────────────

class TestFullSimulation:
    """Simulate complete tournament; verify 8 QF teams."""

    def _make_group_standings(self, groups: list[dict]) -> dict:
        """Create mock standings with each group's teams ranked as given."""
        standings = {}
        for g in groups:
            name = g["name"]
            teams = g["teams"]
            standings[name] = [
                {
                    "team": t,
                    "rank": i + 1,
                    "group": name,
                    "pts": 6 - i * 2,
                    "gd": 3 - i,
                    "gf": 4 - i,
                    "ga": i,
                    "played": 3,
                    "won": 2 - i // 2,
                    "drawn": 0,
                    "lost": i // 2,
                    "yc": 0,
                    "rc_ind": 0,
                    "rc_dir": 0,
                    "rc_ydir": 0,
                }
                for i, t in enumerate(teams)
            ]
        return standings

    def _make_third_ranked(self, groups: list[dict]) -> list[dict]:
        """Create mock 3rd-place ranking using the 3rd team from each group."""
        thirds = []
        for g in groups:
            team = g["teams"][2]  # index 2 = 3rd place
            thirds.append({
                "team": team,
                "group": g["name"],
                "rank": 3,
                "pts": 3,
                "gd": 0,
                "gf": 2,
                "ga": 2,
                "played": 3,
                "won": 1,
                "drawn": 0,
                "lost": 2,
                "yc": 0,
                "rc_ind": 0,
                "rc_dir": 0,
                "rc_ydir": 0,
            })
        # Sort to pick the "best" 8 — use first 8 alphabetically for determinism
        return sorted(thirds, key=lambda r: r["team"])

    def test_full_simulation_yields_exactly_8_qf_teams(self):
        """A complete simulated tournament must have exactly 8 QF participants."""
        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        # Simple deterministic win probability: home always wins
        def always_home_wins(a: str, b: str) -> float:
            return 1.0

        result = simulate_knockout(group_standings, third_ranked, always_home_wins)
        qf_teams = result["qf_teams"]
        assert len(qf_teams) == 8, f"Expected 8 QF teams, got {len(qf_teams)}: {qf_teams}"

    def test_full_simulation_yields_exactly_8_qf_teams_random(self):
        """With random outcomes, must still yield exactly 8 QF teams."""
        import random
        random.seed(42)

        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        def random_50_50(a: str, b: str) -> float:
            return 0.5

        # Run 10 times to check consistency
        for _ in range(10):
            result = simulate_knockout(group_standings, third_ranked, random_50_50)
            qf_teams = result["qf_teams"]
            assert len(qf_teams) == 8, f"Expected 8 QF teams, got {len(qf_teams)}"

    def test_full_simulation_all_teams_unique(self):
        """Each QF team is distinct (no team appears twice)."""
        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        def always_away_wins(a: str, b: str) -> float:
            return 0.0

        result = simulate_knockout(group_standings, third_ranked, always_away_wins)
        qf_teams = result["qf_teams"]
        assert len(set(qf_teams)) == 8, f"Duplicate QF teams: {qf_teams}"

    def test_champion_is_in_qf_teams(self):
        """The eventual champion must have been a QF team."""
        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        def always_home_wins(a: str, b: str) -> float:
            return 1.0

        result = simulate_knockout(group_standings, third_ranked, always_home_wins)
        assert result["champion"] in result["qf_teams"], (
            f"Champion {result['champion']} not in QF teams {result['qf_teams']}"
        )

    def test_r32_produces_16_winners(self):
        """R32 must produce exactly 16 match winners."""
        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        def always_home_wins(a: str, b: str) -> float:
            return 1.0

        result = simulate_knockout(group_standings, third_ranked, always_home_wins)
        assert len(result["r32_winners"]) == 16, f"Expected 16 R32 winners, got {len(result['r32_winners'])}"

    def test_r16_produces_8_winners(self):
        """R16 must produce exactly 8 match winners."""
        groups = load_groups()
        group_standings = self._make_group_standings(groups)
        third_ranked = self._make_third_ranked(groups)

        def always_home_wins(a: str, b: str) -> float:
            return 1.0

        result = simulate_knockout(group_standings, third_ranked, always_home_wins)
        assert len(result["r16_winners"]) == 8, f"Expected 8 R16 winners, got {len(result['r16_winners'])}"


# ─────────────────────────────────────────────
# Test 4: Data integrity checks
# ─────────────────────────────────────────────

class TestDataIntegrity:
    """Validate groups.json and schedule.json meet the spec."""

    def test_groups_has_12_groups(self):
        groups = load_groups()
        assert len(groups) == 12, f"Expected 12 groups, got {len(groups)}"

    def test_groups_has_48_teams(self):
        groups = load_groups()
        all_teams = [t for g in groups for t in g["teams"]]
        assert len(all_teams) == 48, f"Expected 48 teams, got {len(all_teams)}"

    def test_groups_no_duplicate_teams(self):
        groups = load_groups()
        all_teams = [t for g in groups for t in g["teams"]]
        assert len(set(all_teams)) == 48, "Duplicate teams found in groups"

    def test_groups_each_has_4_teams(self):
        groups = load_groups()
        for g in groups:
            assert len(g["teams"]) == 4, f"Group {g['name']} has {len(g['teams'])} teams"

    def test_schedule_has_104_matches(self):
        schedule = load_schedule()
        assert len(schedule) == 104, f"Expected 104 matches, got {len(schedule)}"

    def test_schedule_matches_have_required_keys(self):
        schedule = load_schedule()
        required = {"match_num", "round", "kickoff_utc", "venue", "host_city"}
        for m in schedule:
            missing = required - set(m.keys())
            assert len(missing) == 0, f"Match {m.get('match_num')} missing keys: {missing}"

    def test_schedule_group_matches_have_home_away(self):
        schedule = load_schedule()
        group_matches = [m for m in schedule if m["round"] == "group"]
        assert len(group_matches) == 72, f"Expected 72 group matches, got {len(group_matches)}"
        for m in group_matches:
            assert "home" in m, f"Group match {m.get('match_num')} missing 'home'"
            assert "away" in m, f"Group match {m.get('match_num')} missing 'away'"

    def test_schedule_no_missing_kickoff_utc(self):
        schedule = load_schedule()
        missing = [m for m in schedule if not m.get("kickoff_utc")]
        assert len(missing) == 0, f"{len(missing)} matches missing kickoff_utc"

    def test_match_numbers_1_to_104(self):
        schedule = load_schedule()
        nums = {m["match_num"] for m in schedule}
        assert nums == set(range(1, 105)), f"Match numbers don't span 1-104: {sorted(nums)}"
