"""
weather.py -- Open-Meteo weather features for WC 2026 fixtures.

CLI: python -m src.weather refresh
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCHEDULE_PATH = DATA / "schedule.json"
GROUPS_PATH = DATA / "groups.json"
OUTPUT_PATH = DATA / "weather_features.csv"

# ---------------------------------------------------------------------------
# City lookup: (latitude, longitude, timezone_str, altitude_m)
# ---------------------------------------------------------------------------
CITY_GEO: dict[str, tuple[float, float, str, int]] = {
    "Mexico City":      (19.4326,  -99.1332, "America/Mexico_City",  2240),
    "Zapopan":          (20.7214, -103.3906, "America/Mexico_City",  1566),
    "Guadalupe":        (25.6751, -100.2683, "America/Monterrey",     538),
    "Toronto":          (43.6532,  -79.3832, "America/Toronto",        76),
    "Vancouver":        (49.2827, -123.1207, "America/Vancouver",      70),
    "Inglewood":        (33.9535, -118.3281, "America/Los_Angeles",    38),
    "Santa Clara":      (37.3541, -121.9552, "America/Los_Angeles",    20),
    "Foxborough":       (42.0909,  -71.2643, "America/New_York",       40),
    "East Rutherford":  (40.8135,  -74.0743, "America/New_York",        2),
    "Philadelphia":     (39.9526,  -75.1652, "America/New_York",       12),
    "Houston":          (29.7604,  -95.3698, "America/Chicago",        15),
    "Arlington":        (32.7357,  -97.1081, "America/Chicago",       190),
    "Kansas City":      (39.0997,  -94.5786, "America/Chicago",       270),
    "Atlanta":          (33.7490,  -84.3880, "America/New_York",      320),
    "Miami Gardens":    (25.9420,  -80.2456, "America/New_York",        2),
    "Seattle":          (47.6062, -122.3321, "America/Los_Angeles",    52),
}

# ---------------------------------------------------------------------------
# Home-climate June norms (°C heat-index baseline) for ~30 nations
# Default for unmatched teams: 22.0
# ---------------------------------------------------------------------------
HOME_NORM_LOOKUP: dict[str, float] = {
    # Americas
    "Mexico":                  28.0,
    "USA":                     27.0,
    "Canada":                  21.0,
    "Brazil":                  25.0,
    "Argentina":               13.0,
    "Colombia":                26.0,
    "Ecuador":                 20.0,
    "Uruguay":                 12.0,
    "Paraguay":                18.0,
    "Panama":                  30.0,
    "Haiti":                   30.0,
    "Curaçao":                 31.0,
    # Europe
    "France":                  20.0,
    "Germany":                 18.0,
    "Spain":                   24.0,
    "Portugal":                22.0,
    "Netherlands":             17.0,
    "Belgium":                 17.0,
    "England":                 16.0,
    "Scotland":                14.0,
    "Sweden":                  18.0,
    "Norway":                  15.0,
    "Switzerland":             17.0,
    "Austria":                 20.0,
    "Croatia":                 23.0,
    "Bosnia and Herzegovina":  22.0,
    "Czechia":                 19.0,
    "Türkiye":                 25.0,
    # Africa
    "Morocco":                 24.0,
    "Senegal":                 28.0,
    "Côte d'Ivoire":           27.0,
    "Ghana":                   27.0,
    "Egypt":                   34.0,
    "Algeria":                 28.0,
    "Tunisia":                 28.0,
    "South Africa":            16.0,
    "DR Congo":                26.0,
    "Cabo Verde":              24.0,
    # Asia / Oceania
    "Japan":                   22.0,
    "Korea Republic":          22.0,
    "Australia":               13.0,
    "New Zealand":             11.0,
    "Saudi Arabia":            38.0,
    "IR Iran":                 30.0,
    "Iraq":                    38.0,
    "Jordan":                  30.0,
    "Qatar":                   38.0,
    "Uzbekistan":              28.0,
}
HOME_NORM_DEFAULT = 22.0

# ---------------------------------------------------------------------------
# Hardcoded seasonal-normals fallback (June-July avg) if climate API fails
# ---------------------------------------------------------------------------
CLIM_FALLBACK: dict[str, tuple[float, float]] = {
    # (temp_c, humidity%)
    "Mexico City":      (17.5, 62),
    "Zapopan":          (21.0, 65),
    "Guadalupe":        (27.0, 60),
    "Toronto":          (21.0, 68),
    "Vancouver":        (17.0, 72),
    "Inglewood":        (21.0, 75),
    "Santa Clara":      (19.0, 72),
    "Foxborough":       (21.0, 70),
    "East Rutherford":  (24.0, 68),
    "Philadelphia":     (25.0, 67),
    "Houston":          (29.0, 72),
    "Arlington":        (32.0, 55),
    "Kansas City":      (27.0, 65),
    "Atlanta":          (27.0, 70),
    "Miami Gardens":    (30.0, 76),
    "Seattle":          (18.0, 68),
}

# In-process cache for climate API responses (keyed by city)
_clim_cache: dict[str, dict[str, Any]] = {}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _curl_json(url: str, retries: int = 3, backoff: float = 2.0) -> dict[str, Any] | None:
    """Fetch URL via curl and parse JSON. Returns None on failure."""
    for attempt in range(retries):
        try:
            result = subprocess.run(
                ["curl", "-s", "--max-time", "30", url],
                capture_output=True, text=True, check=True,
            )
            data = json.loads(result.stdout)
            if data.get("error"):
                reason = data.get("reason", "?")
                # Rate-limit: wait and retry
                if "limit exceeded" in reason.lower():
                    wait = backoff * (attempt + 1) * 30
                    print(f"  Rate limit hit; waiting {wait:.0f}s ...", file=sys.stderr)
                    time.sleep(wait)
                    continue
                print(f"  API error ({url[:80]}...): {reason}", file=sys.stderr)
                return None
            return data
        except (subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            print(f"  Attempt {attempt + 1} failed: {exc}", file=sys.stderr)
            if attempt < retries - 1:
                time.sleep(backoff)
    return None


def _approx_local_hour(lon: float, kickoff_utc: str) -> int:
    """Approximate local hour from kickoff UTC + longitude-based UTC offset."""
    ko = datetime.fromisoformat(kickoff_utc.replace("Z", "+00:00"))
    offset_h = round(lon / 15)
    return (ko.hour + offset_h) % 24


def _heat_index(temp_c: float, rh: float) -> float:
    """Rothfusz heat index (degC). Returns temp_c unchanged if below 27 degC."""
    if temp_c < 27.0:
        return temp_c
    tf = temp_c * 9 / 5 + 32
    hi = (
        -42.379
        + 2.04901523 * tf
        + 10.14333127 * rh
        - 0.22475541 * tf * rh
        - 0.00683783 * tf * tf
        - 0.05481717 * rh * rh
        + 0.00122874 * tf * tf * rh
        + 0.00085282 * tf * rh * rh
        - 0.00000199 * tf * tf * rh * rh
    )
    return (hi - 32) * 5 / 9


# ---------------------------------------------------------------------------
# Forecast fetch (Open-Meteo forecast API)
# ---------------------------------------------------------------------------

def fetch_forecast(city: str, kickoff_utc: str) -> dict[str, Any] | None:
    """Return fixture weather from forecast API, or None if outside horizon."""
    geo = CITY_GEO.get(city)
    if geo is None:
        return None
    lat, lon, tz, _alt = geo

    ko = datetime.fromisoformat(kickoff_utc.replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    days_ahead = (ko - now).total_seconds() / 86400
    if days_ahead < 0 or days_ahead > 15.5:
        return None

    date_str = ko.strftime("%Y-%m-%d")
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&hourly=temperature_2m,relative_humidity_2m"
        f"&start_date={date_str}&end_date={date_str}"
        f"&timezone={tz}"
    )
    data = _curl_json(url)
    if data is None:
        return None

    times = data["hourly"]["time"]
    temps = data["hourly"]["temperature_2m"]
    rhs = data["hourly"]["relative_humidity_2m"]

    utc_offset_s = data.get("utc_offset_seconds", 0)
    local_ko = ko + timedelta(seconds=utc_offset_s)
    local_hour = local_ko.hour
    local_date = local_ko.strftime("%Y-%m-%d")

    target = f"{local_date}T{local_hour:02d}:00"
    idx = times.index(target) if target in times else min(12, len(times) - 1)

    temp_c = float(temps[idx]) if temps[idx] is not None else 25.0
    rh = float(rhs[idx]) if rhs[idx] is not None else 60.0

    return {
        "temp_c": round(temp_c, 1),
        "humidity": round(rh, 1),
        "local_hour": local_hour,
        "is_forecast": True,
    }


# ---------------------------------------------------------------------------
# Climatology fetch (Open-Meteo climate API with per-city caching)
# ---------------------------------------------------------------------------

def _fetch_city_climatology(city: str) -> None:
    """Populate _clim_cache[city] from the climate API (or mark api_failed)."""
    geo = CITY_GEO.get(city)
    if geo is None:
        _clim_cache[city] = {"api_failed": True}
        return

    lat, lon, _tz, _alt = geo
    url = (
        f"https://climate-api.open-meteo.com/v1/climate"
        f"?latitude={lat}&longitude={lon}"
        f"&start_date=2000-06-01&end_date=2020-07-31"
        f"&models=EC_Earth3P_HR"
        f"&daily=temperature_2m_mean,relative_humidity_2m_mean"
    )
    data = _curl_json(url)
    if data is None:
        _clim_cache[city] = {"api_failed": True}
        return

    dates = data["daily"]["time"]
    temps = data["daily"].get("temperature_2m_mean", [])
    rh_vals = data["daily"].get("relative_humidity_2m_mean", [])
    jun_jul_t: list[float] = []
    jun_jul_rh: list[float] = []
    for i, d in enumerate(dates):
        if int(d[5:7]) in (6, 7):
            if i < len(temps) and temps[i] is not None:
                jun_jul_t.append(float(temps[i]))
            if i < len(rh_vals) and rh_vals[i] is not None:
                jun_jul_rh.append(float(rh_vals[i]))

    avg_t = sum(jun_jul_t) / len(jun_jul_t) if len(jun_jul_t) > 0 else None
    avg_rh = sum(jun_jul_rh) / len(jun_jul_rh) if len(jun_jul_rh) > 0 else None
    _clim_cache[city] = {"api_failed": False, "avg_temp": avg_t, "avg_rh": avg_rh}


def fetch_climatology(city: str, kickoff_utc: str) -> dict[str, Any]:
    """Return climatology estimate for a fixture (never returns None)."""
    geo = CITY_GEO.get(city)
    lon = geo[1] if geo else 0.0
    local_hour = _approx_local_hour(lon, kickoff_utc)

    if city not in _clim_cache:
        _fetch_city_climatology(city)

    cached = _clim_cache.get(city, {"api_failed": True})
    if cached.get("api_failed") or cached.get("avg_temp") is None:
        t, rh = CLIM_FALLBACK.get(city, (25.0, 65.0))
    else:
        t = cached["avg_temp"]
        rh = cached.get("avg_rh") or 65.0

    return {
        "temp_c": round(float(t), 1),
        "humidity": round(float(rh), 1),
        "local_hour": local_hour,
        "is_forecast": False,
    }


# ---------------------------------------------------------------------------
# Pre-fetch all city climatologies (with throttle)
# ---------------------------------------------------------------------------

def prefetch_all_climatologies(cities: list[str]) -> None:
    """Pre-populate the climate cache for all cities; sleeps to avoid rate limits."""
    unique = [c for c in dict.fromkeys(cities) if c not in _clim_cache]
    print(f"  Fetching climatology for {len(unique)} cities (throttled)...")
    for i, city in enumerate(unique):
        if i > 0:
            time.sleep(3)  # ~20 req/min limit on free tier
        print(f"    [{i+1}/{len(unique)}] {city}", end=" ", flush=True)
        _fetch_city_climatology(city)
        status = "ok" if not _clim_cache.get(city, {}).get("api_failed") else "fallback"
        print(status)


# ---------------------------------------------------------------------------
# Main pipeline
# ---------------------------------------------------------------------------

def build_fixture_features(schedule: list[dict], timestamp: str) -> list[dict]:
    """Produce one row per fixture with all weather features."""
    # Identify which cities need climatology (beyond forecast horizon)
    now = datetime.now(timezone.utc)
    clim_cities: list[str] = []
    for match in schedule:
        ko = datetime.fromisoformat(match["kickoff_utc"].replace("Z", "+00:00"))
        days_ahead = (ko - now).total_seconds() / 86400
        if days_ahead > 15.5 or days_ahead < 0:
            clim_cities.append(match["host_city"])

    if len(clim_cities) > 0:
        prefetch_all_climatologies(clim_cities)

    rows: list[dict] = []
    n_forecast = 0
    n_clim = 0

    for match in schedule:
        city = match["host_city"]
        kickoff = match["kickoff_utc"]
        geo = CITY_GEO.get(city)
        alt = geo[3] if geo else 0

        wx = fetch_forecast(city, kickoff)
        if wx is None:
            wx = fetch_climatology(city, kickoff)
            n_clim += 1
        else:
            n_forecast += 1

        local_hour = wx["local_hour"]
        is_afternoon = 1 if 11 <= local_hour < 17 else 0
        hi = round(_heat_index(wx["temp_c"], wx["humidity"]), 1)

        rows.append({
            "row_type": "fixture",
            "match_num": match["match_num"],
            "round": match.get("round", ""),
            "group": match.get("group", ""),
            "home": match.get("home", ""),
            "away": match.get("away", ""),
            "kickoff_utc": kickoff,
            "host_city": city,
            "venue": match.get("venue", ""),
            "altitude_m": alt,
            "temp_c": wx["temp_c"],
            "humidity": wx["humidity"],
            "heat_index": hi,
            "is_afternoon": is_afternoon,
            "local_hour": local_hour,
            "is_forecast": wx["is_forecast"],
            "fetched_at": timestamp,
        })

    print(f"  Fixtures: {len(rows)} total, {n_forecast} forecast, {n_clim} climatology")
    return rows


def build_team_features(fixture_rows: list[dict], groups: list[dict]) -> list[dict]:
    """Derive per-team heat/altitude features from their group-stage games."""
    team_group: dict[str, str] = {
        team: g["name"] for g in groups for team in g["teams"]
    }
    all_teams: list[str] = [team for g in groups for team in g["teams"]]

    group_fixtures = [
        r for r in fixture_rows
        if r["row_type"] == "fixture" and r["round"] == "group"
    ]

    team_games: dict[str, list[dict]] = {t: [] for t in all_teams}
    for fx in group_fixtures:
        for side in ("home", "away"):
            t = fx.get(side, "")
            if t in team_games:
                team_games[t].append(fx)

    rows: list[dict] = []
    for team in sorted(all_teams):
        games = team_games[team]
        home_norm = HOME_NORM_LOOKUP.get(team, HOME_NORM_DEFAULT)
        home_norm_source = "lookup" if team in HOME_NORM_LOOKUP else "default"

        if len(games) == 0:
            heat_exposure = float(home_norm)
            altitude_games = 0
            climate_mismatch = 0.0
        else:
            weighted_sum = 0.0
            weight_total = 0.0
            alt_count = 0
            for g in games:
                w = 2.0 if g["is_afternoon"] else 1.0
                weighted_sum += g["heat_index"] * w
                weight_total += w
                if g["altitude_m"] >= 1000:
                    alt_count += 1
            heat_exposure = round(weighted_sum / weight_total, 2) if weight_total > 0 else 0.0
            altitude_games = alt_count
            climate_mismatch = round(heat_exposure - home_norm, 2)

        rows.append({
            "row_type": "team",
            "team": team,
            "group": team_group.get(team, ""),
            "heat_exposure": heat_exposure,
            "altitude_games": altitude_games,
            "home_norm_c": home_norm,
            "home_norm_source": home_norm_source,
            "climate_mismatch": climate_mismatch,
        })

    return rows


def write_csv(fixture_rows: list[dict], team_rows: list[dict], path: Path) -> None:
    """Write combined CSV (fixture rows first, then team rows)."""
    import csv

    all_rows = fixture_rows + team_rows
    all_keys: list[str] = []
    seen: set[str] = set()
    for row in all_rows:
        for k in row:
            if k not in seen:
                all_keys.append(k)
                seen.add(k)

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=all_keys, extrasaction="ignore")
        writer.writeheader()
        for row in all_rows:
            writer.writerow({k: row.get(k, "") for k in all_keys})

    print(
        f"  Written {len(all_rows)} rows "
        f"({len(fixture_rows)} fixture + {len(team_rows)} team) to {path}"
    )


def refresh() -> None:
    """Full pipeline: fetch weather for all 104 fixtures, derive team features."""
    timestamp = datetime.now(timezone.utc).isoformat()
    print(f"[weather-scout] refresh started at {timestamp}")

    schedule = json.loads(SCHEDULE_PATH.read_text())["matches"]
    groups_data = json.loads(GROUPS_PATH.read_text())["groups"]
    print(f"  Schedule: {len(schedule)} matches")

    fixture_rows = build_fixture_features(schedule, timestamp)
    team_rows = build_team_features(fixture_rows, groups_data)
    print(f"  Teams: {len(team_rows)}")

    write_csv(fixture_rows, team_rows, OUTPUT_PATH)
    print(f"[weather-scout] done. Output: {OUTPUT_PATH}")


def main() -> None:
    """CLI entrypoint: python -m src.weather refresh"""
    if len(sys.argv) > 1 and sys.argv[1] == "refresh":
        refresh()
    else:
        print("Usage: python -m src.weather refresh")
        sys.exit(1)


if __name__ == "__main__":
    main()
