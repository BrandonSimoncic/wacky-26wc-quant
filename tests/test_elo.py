"""
Unit tests for src/elo.py — pure-function coverage, no network I/O.

Covers:
1. goal_diff_multiplier — boundary cases (≤1, 2, ≥3)
2. tournament_importance — all five K-factor tiers
3. normalize_team — canonical pass-through, alias mapping, unmapped pass-through
"""

import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from elo import goal_diff_multiplier, tournament_importance, normalize_team


# ---------------------------------------------------------------------------
# 1. goal_diff_multiplier
# ---------------------------------------------------------------------------

class TestGoalDiffMultiplier:
    """G = 1.0 if margin ≤ 1; 1.5 if margin == 2; (11+margin)/8 if margin ≥ 3."""

    def test_margin_0_returns_1(self):
        assert goal_diff_multiplier(0) == 1.0

    def test_margin_1_returns_1(self):
        assert goal_diff_multiplier(1) == 1.0

    def test_margin_2_returns_1_5(self):
        assert goal_diff_multiplier(2) == 1.5

    def test_margin_3_boundary(self):
        # (11 + 3) / 8 = 14 / 8 = 1.75
        assert goal_diff_multiplier(3) == pytest.approx(14 / 8)

    def test_margin_4(self):
        # (11 + 4) / 8 = 15 / 8 = 1.875
        assert goal_diff_multiplier(4) == pytest.approx(15 / 8)

    def test_margin_8(self):
        # (11 + 8) / 8 = 19 / 8 = 2.375
        assert goal_diff_multiplier(8) == pytest.approx(19 / 8)

    def test_large_margin_scales_linearly(self):
        # (11 + 20) / 8 = 31 / 8
        assert goal_diff_multiplier(20) == pytest.approx(31 / 8)


# ---------------------------------------------------------------------------
# 2. tournament_importance
# ---------------------------------------------------------------------------

class TestTournamentImportance:
    """K-factor tiers per the pipeline spec."""

    # K = 60: World Cup finals
    def test_world_cup_finals(self):
        assert tournament_importance("FIFA World Cup") == 60

    # K = 50: continental championship finals
    def test_uefa_euro(self):
        assert tournament_importance("UEFA Euro") == 50

    def test_copa_america(self):
        assert tournament_importance("Copa América") == 50

    def test_afcon(self):
        assert tournament_importance("African Cup of Nations") == 50

    def test_gold_cup(self):
        assert tournament_importance("Gold Cup") == 50

    def test_afc_asian_cup(self):
        assert tournament_importance("AFC Asian Cup") == 50

    # K = 40: qualifiers and Nations Leagues
    def test_world_cup_qualification(self):
        assert tournament_importance("FIFA World Cup qualification") == 40

    def test_uefa_euro_qualifier(self):
        assert tournament_importance("UEFA Euro qualifier") == 40

    def test_nations_league(self):
        assert tournament_importance("UEFA Nations League") == 40

    def test_concacaf_nations_league(self):
        assert tournament_importance("CONCACAF Nations League") == 40

    def test_nations_cup(self):
        assert tournament_importance("COSAFA Nations Cup") == 40

    # K = 30: other official tournaments (not friendly, not the above)
    def test_other_tournament(self):
        assert tournament_importance("King's Cup") == 30

    def test_confederations_cup_k50(self):
        # Confederations Cup is explicitly in the K=50 set
        assert tournament_importance("Confederations Cup") == 50

    # K = 20: friendlies
    def test_friendly(self):
        assert tournament_importance("Friendly") == 20

    def test_friendly_with_leading_whitespace(self):
        # strip() must handle leading/trailing spaces
        assert tournament_importance("  Friendly  ") == 20


# ---------------------------------------------------------------------------
# 3. normalize_team
# ---------------------------------------------------------------------------

CANONICAL_LOWER: dict[str, str] = {
    "argentina": "Argentina",
    "brazil": "Brazil",
    "france": "France",
    "spain": "Spain",
    "korea republic": "Korea Republic",
    "ir iran": "IR Iran",
    "türkiye": "Türkiye",
    "côte d'ivoire": "Côte d'Ivoire",
    "usa": "USA",
}


class TestNormalizeTeam:
    """normalize_team(name, canonical_lower) → (canonical, was_mapped)."""

    # Already-canonical names
    def test_canonical_exact_match(self):
        result, was_mapped = normalize_team("Argentina", CANONICAL_LOWER)
        assert result == "Argentina"
        assert was_mapped is True

    def test_canonical_case_insensitive(self):
        result, was_mapped = normalize_team("FRANCE", CANONICAL_LOWER)
        assert result == "France"
        assert was_mapped is True

    def test_canonical_mixed_case(self):
        result, was_mapped = normalize_team("bRaZiL", CANONICAL_LOWER)
        assert result == "Brazil"
        assert was_mapped is True

    # Alias → canonical
    def test_south_korea_maps_to_korea_republic(self):
        result, was_mapped = normalize_team("South Korea", CANONICAL_LOWER)
        assert result == "Korea Republic"
        assert was_mapped is True

    def test_iran_maps_to_ir_iran(self):
        result, was_mapped = normalize_team("Iran", CANONICAL_LOWER)
        assert result == "IR Iran"
        assert was_mapped is True

    def test_turkey_maps_to_turkiye(self):
        result, was_mapped = normalize_team("Turkey", CANONICAL_LOWER)
        assert result == "Türkiye"
        assert was_mapped is True

    def test_ivory_coast_maps_to_cote_divoire(self):
        result, was_mapped = normalize_team("Ivory Coast", CANONICAL_LOWER)
        assert result == "Côte d'Ivoire"
        assert was_mapped is True

    def test_united_states_maps_to_usa(self):
        result, was_mapped = normalize_team("United States", CANONICAL_LOWER)
        assert result == "USA"
        assert was_mapped is True

    def test_alias_case_insensitive(self):
        # Alias keys are lowercase; input may be mixed case
        result, was_mapped = normalize_team("SOUTH KOREA", CANONICAL_LOWER)
        assert result == "Korea Republic"
        assert was_mapped is True

    # Unmapped names pass through unchanged
    def test_unmapped_passes_through(self):
        result, was_mapped = normalize_team("Ruritania", CANONICAL_LOWER)
        assert result == "Ruritania"
        assert was_mapped is False

    def test_unmapped_returns_original_casing(self):
        # Original casing must be preserved when unmapped
        result, was_mapped = normalize_team("Unknown FC", CANONICAL_LOWER)
        assert result == "Unknown FC"
        assert was_mapped is False

    # Alias that resolves to a target also in canonical set
    def test_alias_target_is_resolved_through_canonical(self):
        # "Iran" → ALIAS_MAP → "IR Iran" → canonical_lower lookup → "IR Iran"
        result, was_mapped = normalize_team("Iran", CANONICAL_LOWER)
        assert result == "IR Iran"
        assert was_mapped is True

    # Empty canonical set — alias still works (returns alias target)
    def test_alias_with_empty_canonical_set(self):
        result, was_mapped = normalize_team("South Korea", {})
        # No canonical set → alias resolves to raw ALIAS_MAP value
        assert result == "Korea Republic"
        assert was_mapped is True

    def test_direct_match_with_empty_canonical_set_misses(self):
        # Without canonical set, direct match won't fire; name passes through
        result, was_mapped = normalize_team("Korea Republic", {})
        assert result == "Korea Republic"
        assert was_mapped is False
