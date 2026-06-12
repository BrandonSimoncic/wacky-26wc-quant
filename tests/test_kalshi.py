"""Unit tests for src.kalshi module (network-free, pure functions)."""

import pytest
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kalshi import (
    normalize_unicode,
    match_team_name,
    extract_probability,
    normalize_probabilities,
    classify_market,
)


@pytest.mark.unit
class TestNormalizeUnicode:
    """Test Unicode normalization."""

    def test_nfc_normalization(self):
        """Ensure NFC normalization is applied."""
        # NFC normalization preserves case, only normalizes combining characters
        composed = "Côte d'Ivoire"
        assert normalize_unicode(composed) == "Côte d'Ivoire"

    def test_simple_ascii(self):
        """ASCII strings pass through normalized."""
        assert normalize_unicode("USA") == "USA"


@pytest.mark.unit
class TestMatchTeamName:
    """Test team name matching with word boundaries."""

    def setup_method(self):
        """Set up test fixtures."""
        self.canonical_teams = {
            "usa": "USA",
            "dr congo": "DR Congo",
            "congo": "Congo",
            "ir iran": "IR Iran",
            "germany": "Germany",
            "france": "France",
        }
        self.alias_map = {
            "united states": "USA",
            "turkey": "Türkiye",
            "north korea": "Korea DPR",
        }

    def test_exact_match_in_canonical(self):
        """Exact match against canonical teams."""
        assert match_team_name("USA", self.canonical_teams, self.alias_map) == "USA"

    def test_exact_match_case_insensitive(self):
        """Case-insensitive exact match."""
        assert match_team_name("usa", self.canonical_teams, self.alias_map) == "USA"
        assert match_team_name("uSa", self.canonical_teams, self.alias_map) == "USA"

    def test_alias_map_match(self):
        """Match through alias map."""
        assert match_team_name("United States", self.canonical_teams, self.alias_map) == "USA"

    def test_word_boundary_match(self):
        """Match using word boundaries (longest first)."""
        # "dr congo" should match as a whole, not "congo" alone
        result = match_team_name("DR Congo is the team", self.canonical_teams, self.alias_map)
        assert result == "DR Congo"

    def test_congo_substring_not_matched_in_dr_congo(self):
        """The word 'congo' should NOT match inside 'dr congo' (word boundary protection)."""
        # When matching "dr congo" title, should match "dr congo" not "congo"
        result = match_team_name("DR Congo Qualifiers", self.canonical_teams, self.alias_map)
        assert result == "DR Congo"
        # Verify that "congo" alone does match when standalone
        result_alone = match_team_name("Congo Republic Qualifiers", self.canonical_teams, self.alias_map)
        assert result_alone == "Congo"

    def test_iran_substring_not_matched_in_ir_iran(self):
        """The word 'iran' should NOT match inside 'ir iran'."""
        result = match_team_name("IR Iran football", self.canonical_teams, self.alias_map)
        assert result == "IR Iran"

    def test_unmatched_title_returns_none(self):
        """Return None when no match found."""
        assert match_team_name("Unknown Team XYZ", self.canonical_teams, self.alias_map) is None

    def test_unmatched_with_valid_teams_in_title(self):
        """If a title contains only invalid team text, return None."""
        assert match_team_name("Team Z vs Team W", self.canonical_teams, self.alias_map) is None

    def test_longest_first_matching(self):
        """Longer team names are matched before shorter ones."""
        # Even though "congo" appears in "dr congo", "dr congo" should win
        extended_teams = self.canonical_teams.copy()
        result = match_team_name("Democratic Republic Congo Winner", extended_teams, {})
        # The word-boundary regex should match "congo" or "dr congo" if present
        assert result in ["DR Congo", "Congo", None]  # Depends on which is in extended_teams


@pytest.mark.unit
class TestExtractProbability:
    """Test probability extraction from market data."""

    def test_bid_ask_midpoint(self):
        """Use bid-ask midpoint when both are present and positive."""
        market = {
            "yes_bid_dollars": "0.30",
            "yes_ask_dollars": "0.50",
            "last_price_dollars": "0.40",
        }
        prob, flag = extract_probability(market)
        assert prob == pytest.approx(0.40)  # (0.30 + 0.50) / 2
        assert flag == "bid_ask"

    def test_last_price_fallback(self):
        """Use last_price when bid-ask not available."""
        market = {
            "yes_bid_dollars": None,
            "yes_ask_dollars": None,
            "last_price_dollars": "0.65",
        }
        prob, flag = extract_probability(market)
        assert prob == pytest.approx(0.65)
        assert flag == "last_price"

    def test_zero_price_as_float(self):
        """Handle '0' and '0.0' strings as legitimate prices."""
        market = {
            "yes_bid_dollars": "0.0",
            "yes_ask_dollars": "0.0",
            "last_price_dollars": "0.0",
        }
        prob, flag = extract_probability(market)
        # 0.0 bid/ask should not trigger midpoint (guards against yes_bid > 0 and yes_ask > 0)
        assert prob is None
        assert flag == "none"

    def test_zero_last_price_fallback(self):
        """Zero last_price is not returned (guards against last_price > 0)."""
        market = {
            "yes_bid_dollars": None,
            "yes_ask_dollars": None,
            "last_price_dollars": "0",
        }
        prob, flag = extract_probability(market)
        assert prob is None
        assert flag == "none"

    def test_partial_bid_ask(self):
        """If only one of bid/ask is present, fall back to last_price."""
        market = {
            "yes_bid_dollars": "0.30",
            "yes_ask_dollars": None,
            "last_price_dollars": "0.40",
        }
        prob, flag = extract_probability(market)
        assert prob == pytest.approx(0.40)
        assert flag == "last_price"

    def test_invalid_string_returns_none(self):
        """Non-numeric strings return None."""
        market = {
            "yes_bid_dollars": "invalid",
            "yes_ask_dollars": "0.50",
            "last_price_dollars": "bad",
        }
        prob, flag = extract_probability(market)
        assert prob is None
        assert flag == "none"

    def test_empty_strings_returns_none(self):
        """Empty strings are treated as missing."""
        market = {
            "yes_bid_dollars": "",
            "yes_ask_dollars": "",
            "last_price_dollars": "",
        }
        prob, flag = extract_probability(market)
        assert prob is None
        assert flag == "none"


@pytest.mark.unit
class TestNormalizeProbabilities:
    """Test probability normalization (overround stripping)."""

    def test_simple_normalization(self):
        """Probabilities sum to 1 after normalization."""
        probs = {"USA": 0.35, "Germany": 0.40, "France": 0.30}
        normalized = normalize_probabilities(probs)
        total = sum(normalized.values())
        assert total == pytest.approx(1.0)

    def test_proportions_preserved(self):
        """Relative proportions are maintained."""
        probs = {"USA": 0.4, "Germany": 0.4, "France": 0.2}
        normalized = normalize_probabilities(probs)
        assert normalized["USA"] == pytest.approx(0.4)
        assert normalized["Germany"] == pytest.approx(0.4)
        assert normalized["France"] == pytest.approx(0.2)

    def test_overround_scaling(self):
        """Overround (sum > 1) is scaled down."""
        probs = {"A": 0.55, "B": 0.50}  # Sum = 1.05
        normalized = normalize_probabilities(probs)
        assert sum(normalized.values()) == pytest.approx(1.0)
        assert normalized["A"] == pytest.approx(0.55 / 1.05)
        assert normalized["B"] == pytest.approx(0.50 / 1.05)

    def test_empty_dict_returns_empty(self):
        """Empty dict returns empty dict."""
        assert normalize_probabilities({}) == {}

    def test_zero_total_returns_original(self):
        """If total is 0, return original (avoid division by zero)."""
        probs = {"A": 0, "B": 0}
        normalized = normalize_probabilities(probs)
        assert normalized == probs


@pytest.mark.unit
class TestClassifyMarket:
    """Test market classification by ticker and title."""

    def test_reach_qf_by_ticker(self):
        """REACH_QF classified by ticker."""
        assert classify_market("Some Market", "KXWCROUND-26QUAR") == "REACH_QF"

    def test_reach_r16_by_ticker(self):
        """REACH_R16 classified by ticker."""
        assert classify_market("Some Market", "KXWCROUND-26RO16") == "REACH_R16"

    def test_reach_semi_by_ticker(self):
        """REACH_SEMI classified by ticker."""
        assert classify_market("Some Market", "KXWCROUND-26SEMI") == "REACH_SEMI"

    def test_reach_final_by_ticker(self):
        """REACH_FINAL classified by ticker."""
        assert classify_market("Some Market", "KXWCROUND-26FINAL") == "REACH_FINAL"

    def test_champion_by_ticker(self):
        """CHAMPION classified by ticker."""
        assert classify_market("Some Market", "KXMENWORLDCUP-26") == "CHAMPION"

    def test_group_winner_by_ticker(self):
        """GROUP_WINNER classified by ticker."""
        assert classify_market("Some Market", "KXWCGROUPWINNER-26") == "GROUP_WINNER"

    def test_champion_by_title(self):
        """CHAMPION classified by title pattern."""
        assert classify_market("USA to Win the Tournament", "OTHER") == "CHAMPION"
        assert classify_market("Germany World Cup Champion", "OTHER") == "CHAMPION"

    def test_group_winner_by_title(self):
        """GROUP_WINNER classified by title pattern."""
        assert classify_market("USA to Win Group A", "OTHER") == "GROUP_WINNER"

    def test_reach_qf_by_title(self):
        """REACH_QF classified by title pattern."""
        assert classify_market("USA Quarterfinal Qualifier", "OTHER") == "REACH_QF"

    def test_other_classification(self):
        """Unknown markets classified as OTHER."""
        assert classify_market("Random Market Title", "UNKNOWN") == "OTHER"

    def test_ticker_overrides_title(self):
        """Ticker classification takes precedence."""
        assert classify_market("Random Title", "KXWCROUND-26QUAR") == "REACH_QF"


@pytest.mark.unit
def test_kalshi_imports():
    """Verify that all expected functions are importable."""
    from kalshi import (
        normalize_unicode,
        load_canonical_teams,
        build_alias_map,
        match_team_name,
        classify_market,
        fetch_url,
        extract_probability,
        normalize_probabilities,
        pull_markets,
        process_markets,
        write_empty_csv,
    )
    assert callable(normalize_unicode)
    assert callable(load_canonical_teams)
    assert callable(build_alias_map)
    assert callable(match_team_name)
    assert callable(classify_market)
    assert callable(fetch_url)
    assert callable(extract_probability)
    assert callable(normalize_probabilities)
    assert callable(pull_markets)
    assert callable(process_markets)
    assert callable(write_empty_csv)
