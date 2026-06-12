"""Fetch live/historical match results from Wikipedia for the 2026 World Cup."""

from __future__ import annotations

import json
import re
import urllib.request

from _constants import FIFA_CODE_TO_CANONICAL


def fetch_played_results() -> list[dict]:
    """Fetch actual results for matches played so far in the 2026 World Cup.

    Scrapes Wikipedia group pages for scores. Returns a list of match dicts with:
        group, home, away, home_goals, away_goals, match_num

    Only includes matches with confirmed scores; unplayed matches are omitted.
    """
    played: list[dict] = []

    for grp in "ABCDEFGHIJKL":
        url = (
            "https://en.wikipedia.org/w/api.php"
            f"?action=query&titles=2026_FIFA_World_Cup_Group_{grp}"
            "&prop=revisions&rvprop=content&format=json&rvslots=main"
        )
        try:
            with urllib.request.urlopen(url, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except Exception:
            continue

        pages = data.get("query", {}).get("pages", {})
        pid = list(pages.keys())[0]
        if "missing" in pages[pid]:
            continue

        content = pages[pid]["revisions"][0]["slots"]["main"]["*"]
        parts = re.split(r"<section begin=[A-L]\d+", content)

        for part in parts[1:]:
            score_m = re.search(r"Match (\d+)", part)
            if not score_m:
                continue
            match_num = int(score_m.group(1))

            score_val = re.search(r"\|score=([^\n|]+)", part)
            if not score_val:
                continue
            sv = score_val.group(1).strip()

            # Skip if this is a score link template (match not yet played)
            if "score link" in sv or "score_link" in sv:
                continue

            nums = re.findall(r"\b(\d+)\b", sv)
            if len(nums) < 2:
                continue

            try:
                hg, ag = int(nums[0]), int(nums[1])
            except (IndexError, ValueError):
                continue
            if hg > 20 or ag > 20:
                continue

            t1_m = re.search(r"\|team1=\{\{#invoke:flag\|fb(?:-rt)?\|([A-Z]+)\}\}", part)
            t2_m = re.search(r"\|team2=\{\{#invoke:flag\|fb(?:-rt)?\|([A-Z]+)\}\}", part)
            if not (t1_m and t2_m):
                continue
            home = FIFA_CODE_TO_CANONICAL.get(t1_m.group(1), t1_m.group(1))
            away = FIFA_CODE_TO_CANONICAL.get(t2_m.group(1), t2_m.group(1))

            played.append({
                "group": grp,
                "round": "group",
                "match_num": match_num,
                "home": home,
                "away": away,
                "home_goals": hg,
                "away_goals": ag,
            })

    return played
