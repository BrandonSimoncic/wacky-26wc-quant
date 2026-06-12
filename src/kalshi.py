#!/usr/bin/env python3
"""Kalshi World Cup Market Scout - pulls public market data."""

import json
import sys
import re
import csv
import time
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional, Dict, Any
from unicodedata import normalize

try:
    import httpx
except ImportError:
    print("Error: httpx required", file=sys.stderr)
    sys.exit(1)

PROJECT_ROOT = Path(__file__).parent.parent
KALSHI_DIR = PROJECT_ROOT / "data" / "kalshi"
GROUPS_FILE = PROJECT_ROOT / "data" / "groups.json"
KALSHI_API = "https://api.elections.kalshi.com/trade-api/v2"

# Known WC2026 event tickers (belt-and-suspenders)
KNOWN_WC_TICKERS = [
    "KXMENWORLDCUP-26",      # Men's World Cup Winner (CHAMPION)
    "KXWCROUND-26QUAR",      # Quarterfinals Qualifiers (REACH_QF)
    "KXWCROUND-26RO16",      # Round of 16 Qualifiers
    "KXWCROUND-26SEMI",      # Semifinals Qualifiers
    "KXWCROUND-26FINAL",     # Final Qualifiers
    "KXWCGROUPWINNER-26",    # Group to Win the World Cup (GROUP_WINNER)
]


def normalize_unicode(s: str) -> str:
    return normalize("NFC", s)


def load_canonical_teams() -> Dict[str, str]:
    if not GROUPS_FILE.exists():
        return {}
    with open(GROUPS_FILE) as f:
        data = json.load(f)
    canonical = {}
    groups = data.get("groups", [])
    if isinstance(groups, list):
        for group in groups:
            for team in group.get("teams", []):
                canonical[normalize_unicode(team.lower())] = team
    else:
        for group, teams in groups.items():
            for team in teams:
                canonical[normalize_unicode(team.lower())] = team
    return canonical


def build_alias_map() -> Dict[str, str]:
    aliases = {
        "united states": "USA", "usa": "USA", "us": "USA",
        "turkey": "Türkiye", "turkiye": "Türkiye",
        "south korea": "Korea Republic", "korea": "Korea Republic", "korea republic": "Korea Republic",
        "north korea": "Korea DPR", "dpr korea": "Korea DPR", "korea dpr": "Korea DPR",
        "iran": "IR Iran", "islamic republic of iran": "IR Iran",
        "ireland": "Republic of Ireland", "republic of ireland": "Republic of Ireland",
        "ivory coast": "Côte d'Ivoire", "cote d'ivoire": "Côte d'Ivoire", "cote dIvoire": "Côte d'Ivoire",
        "czech republic": "Czechia", "czechia": "Czechia",
        "cape verde": "Cabo Verde", "cabo verde": "Cabo Verde",
        "china": "China PR", "p.r. china": "China PR", "china pr": "China PR",
        "congo dr": "DR Congo", "democratic republic of the congo": "DR Congo",
        "congo": "Congo", "congo-brazzaville": "Congo",
        "macedonia": "North Macedonia", "fyr macedonia": "North Macedonia",
        "bosnia": "Bosnia and Herzegovina", "bosnia-herzegovina": "Bosnia and Herzegovina",
        "uae": "United Arab Emirates", "saudi arabia": "Saudi Arabia",
        "curacao": "Curaçao", "curaçao": "Curaçao",
        "trinidad and tobago": "Trinidad and Tobago", "trinidad & tobago": "Trinidad and Tobago",
        "antigua and barbuda": "Antigua and Barbuda", "antigua & barbuda": "Antigua and Barbuda",
        "us virgin islands": "United States Virgin Islands",
    }
    return {normalize_unicode(k.lower()): v for k, v in aliases.items()}


def match_team_name(title: str, canonical_teams: Dict[str, str], alias_map: Dict[str, str]) -> Optional[str]:
    """Match a team name from market title or subtitle using word boundaries."""
    title_lower = normalize_unicode(title.lower())

    # Exact match in canonical teams
    if title_lower in canonical_teams:
        return canonical_teams[title_lower]

    # Alias match with canonical lookup
    if title_lower in alias_map:
        team = alias_map[title_lower]
        team_lower = normalize_unicode(team.lower())
        if team_lower in canonical_teams:
            return canonical_teams[team_lower]
        return team

    # Word-boundary substring match: longest first to avoid "congo" matching inside "dr congo"
    candidates = sorted(canonical_teams.keys(), key=len, reverse=True)
    for canonical in candidates:
        # Match only if canonical appears as a whole word (not substring)
        if re.search(rf"\b{re.escape(canonical)}\b", title_lower):
            return canonical_teams[canonical]

    return None


def classify_market(title: str, event_ticker: str) -> str:
    """Classify market by event ticker and title."""
    title_lower = title.lower()
    ticker_lower = event_ticker.lower()

    # Direct ticker-based classification (most reliable)
    if "quar" in ticker_lower:
        return "REACH_QF"
    if "ro16" in ticker_lower or "r16" in ticker_lower or re.search(r"round.?16", ticker_lower):
        return "REACH_R16"
    if "semi" in ticker_lower:
        return "REACH_SEMI"
    if "final" in ticker_lower and "group" not in ticker_lower:
        return "REACH_FINAL"
    if "groupwinner" in ticker_lower or re.search(r"group.?winner", ticker_lower):
        return "GROUP_WINNER"
    if "worldcup" in ticker_lower:
        return "CHAMPION"

    # Fallback to title-based classification
    if re.search(r"champion|winner of|to win the tournament|to win the world cup|world cup.*win", title_lower):
        return "CHAMPION"
    elif re.search(r"group.*winner|to win group", title_lower):
        return "GROUP_WINNER"
    elif re.search(r"quarterfinal|quarter final|round of 8", title_lower):
        return "REACH_QF"
    elif re.search(r"qualify|advance|progress", title_lower):
        return "STAGE_OF_ELIMINATION"
    elif re.search(r"advance from group|qualify from group", title_lower):
        return "ADVANCE_FROM_GROUP"
    elif re.search(r"match winner|to win", title_lower):
        return "MATCH_WINNER"
    return "OTHER"


def fetch_url(url: str, params: Dict = None, timeout: int = 15) -> Optional[Dict]:
    """Fetch with exponential backoff on 429."""
    backoff = 0.5
    max_backoff = 30
    while backoff <= max_backoff:
        try:
            with httpx.Client(timeout=timeout, http2=False) as c:
                r = c.get(url, params=params)
                if r.status_code == 200:
                    return r.json()
                elif r.status_code == 429:
                    print(f"Rate limited, backing off {backoff}s...", file=sys.stderr, flush=True)
                    time.sleep(backoff)
                    backoff *= 2
                    continue
                else:
                    return None
        except Exception as e:
            print(f"Request error: {e}", file=sys.stderr, flush=True)
            return None
    return None


def fetch_markets(event_ticker: str) -> list[Dict[str, Any]]:
    """Paginate /markets?event_ticker={ticker} (no page cap)."""
    markets = []
    cursor = None
    url = f"{KALSHI_API}/markets"
    page = 0

    while True:
        page += 1
        params = {"event_ticker": event_ticker, "limit": 200}
        if cursor:
            params["cursor"] = cursor
        result = fetch_url(url, params)
        if not result:
            break

        markets.extend(result.get("markets", []))
        cursor = result.get("cursor")
        if not cursor:
            break

    if markets:
        print(f"  {event_ticker}: {len(markets)} markets", file=sys.stderr, flush=True)
    return markets


def fetch_markets_by_known_tickers() -> Dict[str, list[Dict[str, Any]]]:
    """Belt-and-suspenders: fetch markets by known event tickers."""
    markets_by_ticker = {}
    for ticker in KNOWN_WC_TICKERS:
        markets = fetch_markets(ticker)
        if markets:
            markets_by_ticker[ticker] = markets
    return markets_by_ticker


def extract_probability(market: Dict[str, Any]) -> tuple[Optional[float], str]:
    """Extract implied prob from bid/ask or last_price.

    For mutually-exclusive markets (CHAMPION, GROUP_WINNER), use bid/ask midpoint.
    For independent per-team markets (REACH_*, ADVANCE), use bid/ask midpoint or last_price.

    API returns prices as strings in dollars (0.0-1.0 range).
    Handles '0' and '0.0' as legitimate prices (falsy strings but valid floats).
    """
    yes_bid_str = market.get("yes_bid_dollars")
    yes_ask_str = market.get("yes_ask_dollars")
    last_price_str = market.get("last_price_dollars")

    try:
        # Handle '0' and '0.0' strings explicitly (they are falsy but valid)
        yes_bid = float(yes_bid_str) if yes_bid_str not in (None, "") else None
        yes_ask = float(yes_ask_str) if yes_ask_str not in (None, "") else None
        last_price = float(last_price_str) if last_price_str not in (None, "") else None

        if yes_bid is not None and yes_ask is not None and yes_bid > 0 and yes_ask > 0:
            # Use bid-ask midpoint
            return (yes_bid + yes_ask) / 2, "bid_ask"
        elif last_price is not None and last_price > 0:
            # Use last_price directly
            return last_price, "last_price"
    except (ValueError, TypeError):
        pass

    return None, "none"


def normalize_probabilities(probs: Dict[str, float]) -> Dict[str, float]:
    """Normalize by sum to strip overround (for mutually-exclusive sets only)."""
    total = sum(probs.values())
    return {team: p / total for team, p in probs.items()} if total > 0 else probs


def pull_markets():
    """Main pull logic: belt-and-suspenders + normalization + CSV output."""
    KALSHI_DIR.mkdir(parents=True, exist_ok=True)
    canonical_teams = load_canonical_teams()
    alias_map = build_alias_map()

    if len(canonical_teams) == 0:
        print("ERROR: No canonical teams loaded from groups.json", file=sys.stderr, flush=True)
        write_empty_csv()
        return

    # Fetch by known tickers (belt-and-suspenders - the primary approach)
    print("Fetching known WC tickers...", file=sys.stderr, flush=True)
    known_markets = fetch_markets_by_known_tickers()

    if len(known_markets) == 0:
        print("No markets found for known WC tickers", file=sys.stderr, flush=True)
        write_empty_csv()
        return

    timestamp = datetime.now(timezone.utc).isoformat()
    catalog = {"timestamp": timestamp, "events": [], "total_events": 0, "total_markets": 0}
    unmapped_titles = set()
    champion_probs = {}
    group_winner_probs = {}
    reach_qf_probs = {}
    reach_r16_probs = {}
    reach_semi_probs = {}
    reach_final_probs = {}
    advance_probs = {}
    liquidity_flags = {}

    # Process known-ticker markets
    for event_ticker, markets in known_markets.items():
        catalog["events"].append({
            "ticker": event_ticker,
            "title": f"Kalshi {event_ticker}",
            "market_count": len(markets),
            "markets": []
        })

        process_markets(markets, event_ticker, canonical_teams, alias_map,
                       champion_probs, group_winner_probs, reach_qf_probs,
                       reach_r16_probs, reach_semi_probs, reach_final_probs,
                       advance_probs, liquidity_flags, unmapped_titles,
                       catalog["events"][-1])
        catalog["total_markets"] += len(markets)

    catalog["total_events"] = len(catalog["events"])

    with open(KALSHI_DIR / "catalog.json", "w") as f:
        json.dump(catalog, f, indent=2)

    if len(unmapped_titles) > 0:
        with open(KALSHI_DIR / "unmapped.txt", "w") as f:
            for title in sorted(unmapped_titles):
                f.write(title + "\n")

    # === NORMALIZATION ===
    # MUTUALLY-EXCLUSIVE: normalize by set sum
    if len(champion_probs) > 0:
        champion_probs = normalize_probabilities(champion_probs)
    if "GROUP" in group_winner_probs and len(group_winner_probs["GROUP"]) > 0:
        group_winner_probs["GROUP"] = normalize_probabilities(group_winner_probs["GROUP"])

    # INDEPENDENT per-team markets: DO NOT normalize
    # reach_qf_probs, reach_r16_probs, reach_semi_probs, reach_final_probs, advance_probs
    # stay as extracted (raw implied probabilities)

    # Build CSV rows
    rows = []
    for team in sorted(set(canonical_teams.values())):
        rows.append({
            "team": team,
            "p_champion": champion_probs.get(team, ""),
            "p_reach_qf": reach_qf_probs.get(team, ""),
            "p_win_group": group_winner_probs.get("GROUP", {}).get(team, ""),
            "p_advance": advance_probs.get(team, ""),
            "timestamp": timestamp,
            "liquidity_flag": liquidity_flags.get(team, "")
        })

    csv_path = KALSHI_DIR / "team_probs.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "team", "p_champion", "p_reach_qf", "p_win_group", "p_advance", "timestamp", "liquidity_flag"
        ])
        writer.writeheader()
        writer.writerows(rows)

    # === VALIDATION & REPORTING ===

    # Compute column sums for sanity checks
    champion_sum = sum([float(r["p_champion"]) for r in rows if r["p_champion"]])
    qf_sum = sum([float(r["p_reach_qf"]) for r in rows if r["p_reach_qf"]])
    group_sum = sum([float(r["p_win_group"]) for r in rows if r["p_win_group"]])
    advance_sum = sum([float(r["p_advance"]) for r in rows if r["p_advance"]])

    # Top 8 by reach-QF (sanity check)
    qf_teams = [(r["team"], float(r["p_reach_qf"])) for r in rows if r["p_reach_qf"]]
    qf_teams.sort(key=lambda x: x[1], reverse=True)
    top8 = qf_teams[:8]

    print(f"\nWC events matched: {catalog['total_events']}", file=sys.stderr, flush=True)
    print(f"Markets fetched: {catalog['total_markets']}", file=sys.stderr, flush=True)
    print(f"CSV rows: {len(rows)}", file=sys.stderr, flush=True)
    print(f"Unmapped titles: {len(unmapped_titles)}", file=sys.stderr, flush=True)
    print("\nColumn sums (sanity check):", file=sys.stderr, flush=True)
    print(f"  p_champion sum: {champion_sum:.4f} (expected ≈1.0)", file=sys.stderr, flush=True)
    print(f"  p_reach_qf sum: {qf_sum:.4f} (expected ≈8)", file=sys.stderr, flush=True)
    print(f"  p_win_group sum: {group_sum:.4f} (expected ≈12)", file=sys.stderr, flush=True)
    print(f"  p_advance sum: {advance_sum:.4f}", file=sys.stderr, flush=True)
    print("\nTop 8 by reach-QF probability:", file=sys.stderr, flush=True)
    for team, prob in top8:
        print(f"  {team}: {prob:.4f}", file=sys.stderr, flush=True)
    print("\nFiles:", file=sys.stderr, flush=True)
    print(f"  Catalog: {KALSHI_DIR / 'catalog.json'}", file=sys.stderr, flush=True)
    print(f"  Probs: {csv_path}", file=sys.stderr, flush=True)
    print(f"  Unmapped: {KALSHI_DIR / 'unmapped.txt'}", file=sys.stderr, flush=True)
    print("CLI: python -m src.kalshi pull", file=sys.stderr, flush=True)


def process_markets(markets: list, event_ticker: str, canonical_teams: Dict[str, str],
                   alias_map: Dict[str, str], champion_probs: Dict, group_winner_probs: Dict,
                   reach_qf_probs: Dict, reach_r16_probs: Dict, reach_semi_probs: Dict,
                   reach_final_probs: Dict, advance_probs: Dict, liquidity_flags: Dict,
                   unmapped_titles: set, catalog_event: Dict) -> None:
    """Process a list of markets, extracting team names and probabilities."""
    for market in markets:
        market_title = market.get("title", "")
        market_type = classify_market(market_title, event_ticker)

        # Try to match team from yes_sub_title first (most reliable for these markets)
        team_candidate = market.get("yes_sub_title")
        if not team_candidate:
            team_candidate = market_title

        team = match_team_name(team_candidate, canonical_teams, alias_map)

        if not team:
            unmapped_titles.add(f"{market_title} | subtitle: {market.get('yes_sub_title', 'N/A')}")
            continue

        prob, liquidity = extract_probability(market)
        if prob is None:
            continue

        catalog_event["markets"].append({
            "title": market_title,
            "type": market_type,
            "team": team,
            "probability": prob,
            "liquidity_flag": liquidity,
        })

        if market_type == "CHAMPION":
            champion_probs[team] = prob
            liquidity_flags[team] = liquidity
        elif market_type == "GROUP_WINNER":
            if "GROUP" not in group_winner_probs:
                group_winner_probs["GROUP"] = {}
            group_winner_probs["GROUP"][team] = prob
        elif market_type == "REACH_QF":
            reach_qf_probs[team] = prob
        elif market_type == "REACH_R16":
            reach_r16_probs[team] = prob
        elif market_type == "REACH_SEMI":
            reach_semi_probs[team] = prob
        elif market_type == "REACH_FINAL":
            reach_final_probs[team] = prob
        elif market_type == "ADVANCE_FROM_GROUP":
            advance_probs[team] = prob


def write_empty_csv():
    """Write header-only CSV when no markets available."""
    KALSHI_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = KALSHI_DIR / "team_probs.csv"
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[
            "team", "p_champion", "p_reach_qf", "p_win_group", "p_advance", "timestamp", "liquidity_flag"
        ])
        writer.writeheader()


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "pull":
        pull_markets()
    else:
        print("Usage: python -m src.kalshi pull", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
