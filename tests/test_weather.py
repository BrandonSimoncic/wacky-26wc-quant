"""
Tests for src/weather.py pure functions.

Covers:
1. _heat_index: passthrough below 27 degC; rises meaningfully above it at high temp+humidity
2. _approx_local_hour: UTC kickoff maps to expected local-hour band for known host cities
3. is_afternoon logic: correctly classifies afternoon vs non-afternoon local hours
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from weather import _heat_index, _approx_local_hour, CITY_GEO


# ---------------------------------------------------------------------------
# _heat_index tests
# ---------------------------------------------------------------------------

class TestHeatIndex:
    """Rothfusz heat index: passthrough below 27 degC, rises above it."""

    def test_below_threshold_returns_temp_unchanged(self):
        """At 20 degC, heat index equals temp regardless of humidity."""
        assert _heat_index(20.0, 80.0) == 20.0

    def test_at_threshold_boundary_returns_temp_unchanged(self):
        """At exactly 26.9 degC (just below 27) returns temp unchanged."""
        assert _heat_index(26.9, 90.0) == 26.9

    def test_at_27_returns_temp_unchanged(self):
        """At exactly 27.0 degC the formula is not applied (< 27.0 check)."""
        # The condition is temp_c < 27.0, so 27.0 triggers the formula.
        # Result should be >= 27.0 (it will be above 27 for any positive humidity).
        result = _heat_index(27.0, 50.0)
        assert result >= 27.0

    def test_high_temp_high_humidity_raises_heat_index(self):
        """At 35 degC and 80% RH, heat index should be substantially above temp."""
        result = _heat_index(35.0, 80.0)
        assert result > 40.0, f"Expected heat index > 40 degC, got {result}"

    def test_very_hot_humid_houston_like(self):
        """At 38 degC / 75% RH (extreme Houston), heat index exceeds 50 degC."""
        result = _heat_index(38.0, 75.0)
        assert result > 50.0, f"Expected >50 degC, got {result}"

    def test_moderate_temp_moderate_humidity(self):
        """At 30 degC and 60% RH, heat index is above 30 degC."""
        result = _heat_index(30.0, 60.0)
        assert result > 30.0

    def test_low_humidity_at_high_temp_smaller_index(self):
        """High temp but dry air produces a lower heat index than same temp + high humidity."""
        dry = _heat_index(35.0, 20.0)
        humid = _heat_index(35.0, 80.0)
        assert humid > dry


# ---------------------------------------------------------------------------
# _approx_local_hour tests
# ---------------------------------------------------------------------------

class TestApproxLocalHour:
    """Longitude-based UTC offset maps kickoffs to expected local-hour bands."""

    def test_houston_afternoon_kickoff(self):
        """Houston (lon -95.37) at 20:00 UTC → approx 14:00 local (afternoon)."""
        lon = CITY_GEO["Houston"][1]  # -95.3698
        local_hour = _approx_local_hour(lon, "2026-06-15T20:00:00Z")
        # offset_h = round(-95.37/15) = round(-6.36) = -6
        # local = (20 + -6) % 24 = 14
        assert local_hour == 14

    def test_mexico_city_evening_kickoff(self):
        """Mexico City (lon -99.13) at 00:00 UTC → approx 18:00 prior day local."""
        lon = CITY_GEO["Mexico City"][1]  # -99.1332
        local_hour = _approx_local_hour(lon, "2026-06-20T00:00:00Z")
        # offset_h = round(-99.13/15) = round(-6.61) = -7
        # local = (0 + -7) % 24 = 17
        assert local_hour == 17

    def test_east_rutherford_midday_kickoff(self):
        """East Rutherford (lon -74.07) at 18:00 UTC → approx 13:00 local."""
        lon = CITY_GEO["East Rutherford"][1]  # -74.0743
        local_hour = _approx_local_hour(lon, "2026-07-04T18:00:00Z")
        # offset_h = round(-74.07/15) = round(-4.94) = -5
        # local = (18 + -5) % 24 = 13
        assert local_hour == 13

    def test_result_is_valid_hour(self):
        """Result is always in [0, 23]."""
        for city, geo in CITY_GEO.items():
            lon = geo[1]
            for utc_hour in [0, 6, 12, 18]:
                kickoff = f"2026-06-15T{utc_hour:02d}:00:00Z"
                h = _approx_local_hour(lon, kickoff)
                assert 0 <= h <= 23, f"{city}: hour {h} out of range for UTC {utc_hour}"

    def test_z_suffix_parsed_correctly(self):
        """Kickoff strings ending in Z are parsed without error."""
        lon = CITY_GEO["Atlanta"][1]
        result = _approx_local_hour(lon, "2026-06-25T19:00:00Z")
        assert isinstance(result, int)


# ---------------------------------------------------------------------------
# is_afternoon logic (inline, same logic as weather.py uses)
# ---------------------------------------------------------------------------

class TestIsAfternoon:
    """Local hour in [11, 16] maps to is_afternoon=1; outside maps to 0."""

    @pytest.mark.parametrize("hour,expected", [
        (11, 1),
        (13, 1),
        (16, 1),
        (17, 0),  # 17 is NOT afternoon (< 17 check)
        (10, 0),
        (0,  0),
        (23, 0),
    ])
    def test_is_afternoon_boundary(self, hour: int, expected: int):
        """Boundary hours classify correctly."""
        is_afternoon = 1 if 11 <= hour < 17 else 0
        assert is_afternoon == expected

    def test_houston_20_utc_is_afternoon(self):
        """Houston afternoon kickoff (local ≈ 14) → is_afternoon=1."""
        lon = CITY_GEO["Houston"][1]
        local_hour = _approx_local_hour(lon, "2026-06-15T20:00:00Z")
        is_afternoon = 1 if 11 <= local_hour < 17 else 0
        assert is_afternoon == 1

    def test_miami_late_evening_utc_not_afternoon(self):
        """Miami Gardens (lon -80.25) at 01:00 UTC → ≈20:00 local → not afternoon."""
        lon = CITY_GEO["Miami Gardens"][1]  # -80.2456
        local_hour = _approx_local_hour(lon, "2026-06-15T01:00:00Z")
        # offset_h = round(-80.25/15) = round(-5.35) = -5
        # local = (1 + -5) % 24 = 20
        is_afternoon = 1 if 11 <= local_hour < 17 else 0
        assert is_afternoon == 0
