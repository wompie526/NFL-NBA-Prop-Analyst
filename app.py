"""NFL & NBA Player Prop Analyst — Version 2.0

A plain-English research app for checking NFL and NBA player props on Kalshi,
PrizePicks, and Underdog Fantasy using sharp market odds, role checks,
game environment filters, bell-curve and right-skewed math, bankroll sizing,
alternate-line ladders, same-game parlay checks, and closing-line tracking.

To run on Streamlit Community Cloud:
1. Upload this file as `app.py` and `requirements.txt` to your GitHub repo.
2. Add optional backup keys in Streamlit Secrets:
   - ODDS_API_KEY_1, ODDS_API_KEY_2, ODDS_API_KEY_3
   - SPORTSGAMEODDS_KEY_1, SPORTSGAMEODDS_KEY_2
3. All other live feeds (Kalshi, Open-Meteo, ESPN, Sleeper, nflreadpy, nba_api)
   work with zero keys needed.
"""

from __future__ import annotations

import datetime as dt
import io
import math
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests
import streamlit as st

# Optional free player-stat packages (app stays running even if one is unavailable)
try:
    import nflreadpy as nfl_reader
except Exception:
    nfl_reader = None

try:
    from nba_api.stats.endpoints import playergamelog as nba_gamelog
    from nba_api.stats.static import players as nba_players_static
except Exception:
    nba_gamelog = None
    nba_players_static = None


# ---------------------------------------------------------------------------
# App Setup & Plain-English Styling
# ---------------------------------------------------------------------------
APP_VERSION = "Version 2.0"

st.set_page_config(
    page_title=f"NFL & NBA Player Prop Analyst — {APP_VERSION}",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .block-container { padding-top: 1.4rem; padding-bottom: 2.5rem; }
    .status-grid { display: flex; flex-wrap: wrap; gap: 0.55rem; margin: 0.4rem 0 1rem 0; }
    .status-card {
        background: rgba(128, 128, 128, 0.08);
        border: 1px solid rgba(128, 128, 128, 0.22);
        border-radius: 10px;
        padding: 0.55rem 0.85rem;
        min-width: 170px;
        flex: 1 1 170px;
    }
    .status-title { font-size: 0.80rem; font-weight: 600; opacity: 0.85; margin-bottom: 0.25rem; }
    .badge {
        display: inline-block;
        padding: 0.14rem 0.52rem;
        border-radius: 999px;
        font-size: 0.72rem;
        font-weight: 700;
        letter-spacing: 0.02em;
    }
    .badge-loaded { background: #14532d; color: #dcfce7; }
    .badge-ready { background: #1e3a8a; color: #dbeafe; }
    .badge-missing { background: #4b5563; color: #f3f4f6; }
    .badge-limit { background: #7f1d1d; color: #fee2e2; }
    .badge-warn { background: #78350f; color: #fef3c7; }
    .step-box {
        border: 1px solid rgba(128, 128, 128, 0.25);
        border-radius: 12px;
        padding: 0.9rem 1.05rem;
        margin-bottom: 0.9rem;
        background: rgba(128, 128, 128, 0.04);
    }
    .small-note { font-size: 0.82rem; opacity: 0.82; }
    .verdict-play { color: #16a34a; font-weight: 700; }
    .verdict-pass { color: #dc2626; font-weight: 700; }
    .verdict-flip { color: #d97706; font-weight: 700; }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Reference Constants (Stadiums, Volatility Multipliers, Market Labels)
# ---------------------------------------------------------------------------
ODDS_SOURCES = [
    "The Odds API (Live Auto-Pull)",
    "SportsGameOdds (Live DFS Auto-Pull)",
    "Betwatch.io (Manual Spot-Check)",
    "WagerWise (Manual Spot-Check)",
    "PropCruncher (Manual Spot-Check)",
    "OddsPortal (Manual Spot-Check)",
    "Sportsbook Screen (Manual Entry)",
]

# NFL Stadium Lookup: Home team name / nickname / abbrev -> (Stadium, lat, lon, is_dome)
NFL_STADIUMS: Dict[str, Tuple[str, float, float, bool]] = {
    "arizona cardinals": ("State Farm Stadium", 33.5276, -112.2626, True),
    "atlanta falcons": ("Mercedes-Benz Stadium", 33.7554, -84.4010, True),
    "baltimore ravens": ("M&T Bank Stadium", 39.2780, -76.6227, False),
    "buffalo bills": ("Highmark Stadium", 42.7738, -78.7870, False),
    "carolina panthers": ("Bank of America Stadium", 35.2258, -80.8528, False),
    "chicago bears": ("Soldier Field", 41.8623, -87.6167, False),
    "cincinnati bengals": ("Paycor Stadium", 39.0954, -84.5161, False),
    "cleveland browns": ("Huntington Bank Field", 41.5061, -81.6995, False),
    "dallas cowboys": ("AT&T Stadium", 32.7473, -97.0945, True),
    "denver broncos": ("Empower Field at Mile High", 39.7439, -105.0201, False),
    "detroit lions": ("Ford Field", 42.3400, -83.0456, True),
    "green bay packers": ("Lambeau Field", 44.5013, -88.0622, False),
    "houston texans": ("NRG Stadium", 29.6847, -95.4107, True),
    "indianapolis colts": ("Lucas Oil Stadium", 39.7601, -86.1639, True),
    "jacksonville jaguars": ("EverBank Stadium", 30.3240, -81.6373, False),
    "kansas city chiefs": ("Arrowhead Stadium", 39.0489, -94.4839, False),
    "las vegas raiders": ("Allegiant Stadium", 36.0909, -115.1833, True),
    "los angeles chargers": ("SoFi Stadium", 33.9535, -118.3390, True),
    "los angeles rams": ("SoFi Stadium", 33.9535, -118.3390, True),
    "miami dolphins": ("Hard Rock Stadium", 25.9580, -80.2389, False),
    "minnesota vikings": ("U.S. Bank Stadium", 44.9736, -93.2575, True),
    "new england patriots": ("Gillette Stadium", 42.0909, -71.2643, False),
    "new orleans saints": ("Caesars Superdome", 29.9511, -90.0812, True),
    "new york giants": ("MetLife Stadium", 40.8135, -74.0745, False),
    "new york jets": ("MetLife Stadium", 40.8135, -74.0745, False),
    "philadelphia eagles": ("Lincoln Financial Field", 39.9008, -75.1675, False),
    "pittsburgh steelers": ("Acrisure Stadium", 40.4468, -80.0158, False),
    "san francisco 49ers": ("Levi's Stadium", 37.4030, -121.9700, False),
    "seattle seahawks": ("Lumen Field", 47.5952, -122.3316, False),
    "tampa bay buccaneers": ("Raymond James Stadium", 27.9759, -82.5033, False),
    "tennessee titans": ("Nissan Stadium", 36.1665, -86.7713, False),
    "washington commanders": ("Northwest Stadium", 38.9076, -76.8645, False),
}

NFL_MARKETS = {
    "Pass Attempts": "player_pass_attempts",
    "Passing Yards": "player_pass_yds",
    "Pass TDs": "player_pass_tds",
    "Completions": "player_pass_completions",
    "Carries (Rush Attempts)": "player_rush_attempts",
    "Rushing Yards": "player_rush_yds",
    "Receptions": "player_receptions",
    "Receiving Yards": "player_reception_yds",
    "Anytime TD": "player_anytime_td",
}

NBA_MARKETS = {
    "Points": "player_points",
    "Rebounds": "player_rebounds",
    "Assists": "player_assists",
    "Points + Rebounds + Assists": "player_points_rebounds_assists",
    "3-Pointers Made": "player_threes",
    "Steals": "player_steals",
    "Blocks": "player_blocks",
}

# v2.0 Volatility Multipliers (typical spread / average) and curve shape
VOLATILITY_PRESETS: Dict[str, Dict[str, Any]] = {
    "NFL Pass Attempts (0.25×, Symmetric)": {"mult": 0.25, "skew": "Symmetric (Bell Curve)", "note": "High-volume, steady bell curve."},
    "NFL Passing Yards (0.30×, Symmetric)": {"mult": 0.30, "skew": "Symmetric (Bell Curve)", "note": "Smooth bell curve for starting QBs."},
    "NFL Carries (0.39×, Symmetric)": {"mult": 0.39, "skew": "Symmetric (Bell Curve)", "note": "Moderate game-script swing."},
    "NFL Rushing Yards — Standard (0.56×, Right-Skewed)": {"mult": 0.56, "skew": "Right-Skewed Curve", "note": "Big breakaway runs pull average above typical game."},
    "NFL Rushing Yards — Workhorse 80+ ypg (0.42×, Right-Skewed)": {"mult": 0.42, "skew": "Right-Skewed Curve", "note": "Steady volume lowers wild swings, still slightly skewed."},
    "NFL Rushing Yards — Committee <60 ypg (0.63×, Right-Skewed)": {"mult": 0.63, "skew": "Right-Skewed Curve", "note": "Wide boom-or-bust spread; typical game sits well below average."},
    "NFL Receiving Yards (0.64×, Right-Skewed)": {"mult": 0.64, "skew": "Right-Skewed Curve", "note": "Deep shots pull average above the typical game."},
    "NBA Points (0.32×, Symmetric)": {"mult": 0.32, "skew": "Symmetric (Bell Curve)", "note": "Around 20 pts, only ~half land within ±5 pts and ~1 in 6 miss by 10+."},
    "NBA Rebounds (0.38×, Symmetric)": {"mult": 0.38, "skew": "Symmetric (Bell Curve)", "note": "Tracks minutes and shot volume closely."},
    "NBA Assists (0.42×, Symmetric)": {"mult": 0.42, "skew": "Symmetric (Bell Curve)", "note": "Depends on teammates converting passes."},
    "Custom Spread (Enter Manually)": {"mult": 0.35, "skew": "Symmetric (Bell Curve)", "note": "Set your own typical swing below."},
}

SGP_TEMPLATES = {
    "Custom (Write Your Own Script)": {
        "script": "",
        "hint": "State one clear sentence describing how the game plays out.",
    },
    "NFL: Leading RB + Trailing QB/WR1": {
        "script": "If Team A builds an early lead, Team A's lead RB gets extra carries while Team B's QB and WR1 throw more to catch up.",
        "hint": "Leading RB rush volume + opposing QB/WR1 passing volume tend to help each other in the same game script.",
    },
    "NBA: PG Assists + Roll-Man Points/Rebounds": {
        "script": "High pick-and-roll volume lets the point guard rack up assists directly on the big man's rim finishes while rebounds stay steady.",
        "hint": "Check whether the big man is primarily a finisher (Adds) or a shot-creator competing for touches (Neutral/Hurts).",
    },
}

DEFAULT_LOG_COLUMNS = [
    "Date",
    "Sport",
    "Player",
    "Prop",
    "Platform",
    "Side",
    "Line",
    "Taken Odds / Price",
    "Taken Implied %",
    "Pinnacle Close Odds",
    "CLV %",
    "Confidence",
    "Stake ($)",
    "Outcome",
    "Profit/Loss ($)",
    "Notes",
]


# ---------------------------------------------------------------------------
# Pure-Math Helpers (No Heavy Packages Required)
# ---------------------------------------------------------------------------
def american_to_implied(odds: Optional[float]) -> Optional[float]:
    if odds is None or odds == 0:
        return None
    if -100 < odds < 100:
        return None
    if odds < 0:
        return abs(odds) / (abs(odds) + 100.0)
    return 100.0 / (odds + 100.0)


def american_to_decimal(odds: Optional[float]) -> Optional[float]:
    if odds is None or odds == 0 or (-100 < odds < 100):
        return None
    if odds < 0:
        return 1.0 + (100.0 / abs(odds))
    return 1.0 + (odds / 100.0)


def prob_to_american(prob: float) -> str:
    p = min(max(prob, 0.005), 0.995)
    if p >= 0.5:
        odds = -round((p / (1.0 - p)) * 100.0)
        return f"{int(odds)}"
    odds = round(((1.0 - p) / p) * 100.0)
    return f"+{int(odds)}"


def power_devig(odds_over: Optional[float], odds_under: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    """Removes sportsbook margin using the Power method (accurate for skewed lines)."""
    p1 = american_to_implied(odds_over)
    p2 = american_to_implied(odds_under)
    if p1 is None or p2 is None or p1 <= 0 or p2 <= 0:
        return None, None
    total = p1 + p2
    if total <= 1.0:
        return p1 / total, p2 / total

    lo, hi = 0.05, 10.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        val = (p1 ** mid) + (p2 ** mid)
        if val > 1.0:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    return p1 ** k, p2 ** k


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def distribution_probs(mean_val: float, sd_val: float, line: float, skew_type: str) -> Tuple[float, float, float]:
    """Returns (over_prob, under_prob, typical_median) for symmetric or right-skewed curves."""
    if mean_val <= 0 or sd_val <= 0:
        return 0.5, 0.5, max(mean_val, 0.0)

    if "Right-Skewed" in skew_type:
        variance_ratio = (sd_val / mean_val) ** 2
        sigma_ln = math.sqrt(math.log(1.0 + variance_ratio))
        mu_ln = math.log(mean_val) - 0.5 * (sigma_ln ** 2)
        median_val = math.exp(mu_ln)
        if line <= 0:
            return 0.995, 0.005, median_val
        z = (math.log(line) - mu_ln) / sigma_ln
        under_p = normal_cdf(z)
        over_p = 1.0 - under_p
        return min(max(over_p, 0.005), 0.995), min(max(under_p, 0.005), 0.995), median_val
    else:
        z = (line - mean_val) / sd_val
        under_p = normal_cdf(z)
        over_p = 1.0 - under_p
        return min(max(over_p, 0.005), 0.995), min(max(under_p, 0.005), 0.995), mean_val


def kalshi_taker_fee(price_prob: float) -> float:
    p = min(max(price_prob, 0.01), 0.99)
    return 0.07 * p * (1.0 - p)


def compute_dollar_ev(stake: float, win_prob: float, implied_hurdle: float) -> float:
    """Dollar expected value from staking `stake` at break-even probability `implied_hurdle`."""
    if stake <= 0 or implied_hurdle <= 0 or implied_hurdle >= 1.0:
        return 0.0
    decimal_payout = 1.0 / implied_hurdle
    profit_if_win = stake * (decimal_payout - 1.0)
    return (win_prob * profit_if_win) - ((1.0 - win_prob) * stake)


def is_whole_number_line(line: float) -> bool:
    return abs(line - round(line)) < 1e-6


def lookup_nfl_stadium(team_name: str) -> Tuple[str, Optional[float], Optional[float], bool]:
    if not team_name:
        return ("Unknown Stadium", None, None, False)
    key = team_name.strip().lower()
    if key in NFL_STADIUMS:
        return NFL_STADIUMS[key]
    for full_name, info in NFL_STADIUMS.items():
        if key in full_name or full_name.split()[-1] in key:
            return info
    return ("Unknown Stadium", None, None, False)


# ---------------------------------------------------------------------------
# Key Rotation Helpers (Streamlit Secrets)
# ---------------------------------------------------------------------------
def get_secret_keys(names: List[str]) -> List[str]:
    keys: List[str] = []
    for name in names:
        try:
            val = st.secrets.get(name, "")
            if isinstance(val, str) and val.strip():
                keys.append(val.strip())
        except Exception:
            pass
    return keys


def request_with_key_rotation(
    url: str,
    params_base: Dict[str, Any],
    keys: List[str],
    key_param_name: str,
    timeout: int = 12,
    extra_headers: Optional[Dict[str, str]] = None,
    key_in_header: Optional[str] = None,
) -> Tuple[Optional[Any], str]:
    """Tries backup keys in order on 401/429 limits. Returns (json_data, status_label)."""
    if not keys:
        return None, "Missing"
    saw_limit = False
    for k in keys:
        params = dict(params_base)
        headers = dict(extra_headers or {})
        if key_in_header:
            headers[key_in_header] = k
        else:
            params[key_param_name] = k
        try:
            resp = requests.get(url, params=params, headers=headers, timeout=timeout)
            if resp.status_code == 200:
                return resp.json(), "Loaded"
            if resp.status_code in (401, 429):
                saw_limit = True
                continue
        except Exception:
            continue
    return None, ("Key Limit Reached" if saw_limit else "Missing")


# ---------------------------------------------------------------------------
# Live Data Pullers (Cached & Graceful Fallback)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=300, show_spinner=False)
def fetch_odds_games(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    keys = get_secret_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
    if not keys:
        return [], "Missing"
    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
    params = {
        "regions": "us",
        "markets": "spreads,totals",
        "oddsFormat": "american",
        "bookmakers": "pinnacle,draftkings,fanduel",
    }
    data, status = request_with_key_rotation(url, params, keys, "apiKey")
    if not isinstance(data, list):
        return [], status

    games: List[Dict[str, Any]] = []
    for g in data:
        home = g.get("home_team", "")
        away = g.get("away_team", "")
        commence = g.get("commence_time", "")
        event_id = g.get("id", "")
        spread_val = None
        total_val = None
        book_order = {"pinnacle": 0, "draftkings": 1, "fanduel": 2}
        bms = sorted(g.get("bookmakers", []), key=lambda b: book_order.get(b.get("key", ""), 9))
        for bm in bms:
            for mk in bm.get("markets", []):
                if mk.get("key") == "spreads" and spread_val is None:
                    for out in mk.get("outcomes", []):
                        if out.get("name") == home and out.get("point") is not None:
                            spread_val = float(out["point"])
                elif mk.get("key") == "totals" and total_val is None:
                    for out in mk.get("outcomes", []):
                        if out.get("point") is not None:
                            total_val = float(out["point"])
                            break
        pretty_time = ""
        if commence:
            try:
                t = dt.datetime.fromisoformat(commence.replace("Z", "+00:00"))
                pretty_time = t.strftime("%b %d, %I:%M %p UTC")
            except Exception:
                pretty_time = commence[:10]
        label = f"{away} @ {home}" + (f" ({pretty_time})" if pretty_time else "")
        games.append({
            "label": label,
            "event_id": event_id,
            "home_team": home,
            "away_team": away,
            "home_spread": spread_val,
            "total": total_val,
            "commence": commence,
        })
    return games, "Loaded"


@st.cache_data(ttl=240, show_spinner=False)
def fetch_odds_event_props(sport: str, event_id: str, market_key: str) -> Tuple[List[Dict[str, Any]], str]:
    keys = get_secret_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
    if not keys:
        return [], "Missing"
    if not event_id or not market_key:
        return [], "Ready"
    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
    params = {
        "regions": "us,eu",
        "markets": market_key,
        "oddsFormat": "american",
        "bookmakers": "pinnacle,draftkings,fanduel",
    }
    data, status = request_with_key_rotation(url, params, keys, "apiKey")
    if not isinstance(data, dict):
        return [], status

    by_player_book: Dict[Tuple[str, str, float], Dict[str, Any]] = {}
    for bm in data.get("bookmakers", []):
        bk_title = bm.get("title", bm.get("key", ""))
        for mk in bm.get("markets", []):
            if mk.get("key") != market_key:
                continue
            for out in mk.get("outcomes", []):
                player = out.get("description") or out.get("name") or ""
                side = out.get("name", "")
                point = out.get("point")
                price = out.get("price")
                if not player or point is None or price is None:
                    continue
                row_key = (player, bk_title, float(point))
                entry = by_player_book.setdefault(
                    row_key,
                    {"player": player, "book": bk_title, "line": float(point), "over": None, "under": None},
                )
                if side.lower() == "over":
                    entry["over"] = float(price)
                elif side.lower() == "under":
                    entry["under"] = float(price)

    rows = sorted(by_player_book.values(), key=lambda r: (r["player"], r["book"], r["line"]))
    return rows, "Loaded"


@st.cache_data(ttl=300, show_spinner=False)
def fetch_sportsgameodds_props(sport: str, player_query: str = "") -> Tuple[List[Dict[str, Any]], str]:
    keys = get_secret_keys(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2"])
    if not keys:
        return [], "Missing"
    league_id = "NFL" if sport == "NFL" else "NBA"
    url = "https://api.sportsgameodds.com/v2/events"
    params = {
        "leagueID": league_id,
        "oddsAvailable": "true",
        "includeOpposingOddIDs": "true",
        "limit": 10,
    }
    data, status = request_with_key_rotation(
        url,
        params,
        keys,
        key_param_name="apiKey",
        key_in_header="X-Api-Key",
        timeout=14,
    )
    if not isinstance(data, dict):
        return [], status

    events = data.get("data", []) if isinstance(data.get("data"), list) else []
    q = player_query.strip().lower()
    results: List[Dict[str, Any]] = []
    for ev in events:
        odds_map = ev.get("odds", {})
        if not isinstance(odds_map, dict):
            continue
        for _, odd in odds_map.items():
            by_book = odd.get("byBookmaker", {})
            if not isinstance(by_book, dict):
                continue
            pp = by_book.get("prizepicks")
            ud = by_book.get("underdog")
            if not pp and not ud:
                continue
            market_name = str(odd.get("marketName", "")).strip()
            if q and q not in market_name.lower():
                continue
            results.append({
                "Market": market_name,
                "PrizePicks Line": pp.get("overUnder") if isinstance(pp, dict) else "—",
                "Underdog Line": ud.get("overUnder") if isinstance(ud, dict) else "—",
            })
            if len(results) >= 40:
                break
        if len(results) >= 40:
            break
    return results, "Loaded"


@st.cache_data(ttl=180, show_spinner=False)
def fetch_kalshi_markets(search_text: str = "", limit: int = 30) -> Tuple[List[Dict[str, Any]], str]:
    url = "https://api.elections.kalshi.com/trade-api/v2/markets"
    params = {"status": "open", "limit": 200}
    try:
        resp = requests.get(url, params=params, timeout=12)
        if resp.status_code != 200:
            return [], "Missing"
        raw = resp.json()
        markets = raw.get("markets", []) if isinstance(raw, dict) else []
        q = search_text.strip().lower()
        out: List[Dict[str, Any]] = []
        for m in markets:
            title = str(m.get("title", ""))
            subtitle = str(m.get("subtitle", ""))
            ticker = str(m.get("ticker", ""))
            blob = f"{title} {subtitle} {ticker}".lower()
            if q:
                if q not in blob:
                    continue
            else:
                if not any(k in blob for k in ("nfl", "nba", "yards", "points", "touchdown", "rebound", "assist")):
                    continue
            yes_ask = m.get("yes_ask")
            no_ask = m.get("no_ask")
            if yes_ask is not None and yes_ask > 1:
                yes_ask = yes_ask / 100.0
            if no_ask is not None and no_ask > 1:
                no_ask = no_ask / 100.0
            out.append({
                "Ticker": ticker,
                "Market": title,
                "Yes Ask": round(yes_ask, 2) if isinstance(yes_ask, (int, float)) else None,
                "No Ask": round(no_ask, 2) if isinstance(no_ask, (int, float)) else None,
                "Volume": m.get("volume", 0),
            })
            if len(out) >= limit:
                break
        return out, "Loaded"
    except Exception:
        return [], "Missing"


@st.cache_data(ttl=900, show_spinner=False)
def fetch_open_meteo_wind(home_team: str) -> Tuple[Dict[str, Any], str]:
    stadium, lat, lon, is_dome = lookup_nfl_stadium(home_team)
    if is_dome:
        return {
            "stadium": stadium,
            "is_dome": True,
            "wind_mph": 0.0,
            "gust_mph": 0.0,
            "temp_f": 70.0,
            "note": "Indoor / Dome — wind does not affect play.",
        }, "Loaded"
    if lat is None or lon is None:
        return {"stadium": stadium, "is_dome": False, "wind_mph": None, "gust_mph": None, "temp_f": None, "note": "Stadium not found."}, "Missing"
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,wind_speed_10m,wind_gusts_10m",
        "wind_speed_unit": "mph",
        "temperature_unit": "fahrenheit",
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code != 200:
            return {"stadium": stadium, "is_dome": False, "wind_mph": None}, "Missing"
        cur = resp.json().get("current", {})
        wind = float(cur.get("wind_speed_10m", 0.0))
        gust = float(cur.get("wind_gusts_10m", 0.0))
        temp = float(cur.get("temperature_2m", 0.0))
        note = "High wind alert (15+ mph) — check passing/kicking props." if wind >= 15 else "Calm/manageable wind (<15 mph)."
        return {
            "stadium": stadium,
            "is_dome": False,
            "wind_mph": wind,
            "gust_mph": gust,
            "temp_f": temp,
            "note": note,
        }, "Loaded"
    except Exception:
        return {"stadium": stadium, "is_dome": False, "wind_mph": None}, "Missing"


@st.cache_data(ttl=300, show_spinner=False)
def fetch_espn_scoreboard(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard"
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200:
            return [], "Missing"
        events = resp.json().get("events", [])
        rows: List[Dict[str, Any]] = []
        for ev in events:
            comp = (ev.get("competitions") or [{}])[0]
            competitors = comp.get("competitors", [])
            away_t = next((c for c in competitors if c.get("homeAway") == "away"), {})
            home_t = next((c for c in competitors if c.get("homeAway") == "home"), {})
            status_txt = ev.get("status", {}).get("type", {}).get("shortDetail", "Scheduled")
            rows.append({
                "Matchup": ev.get("shortName", ev.get("name", "")),
                "Away Score": away_t.get("score", "—"),
                "Home Score": home_t.get("score", "—"),
                "Status": status_txt,
            })
        return rows, "Loaded"
    except Exception:
        return [], "Missing"


@st.cache_data(ttl=600, show_spinner=False)
def fetch_espn_injuries(sport: str, team_filter: str = "") -> Tuple[List[Dict[str, Any]], str]:
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/injuries"
    try:
        resp = requests.get(url, timeout=12)
        if resp.status_code != 200:
            return [], "Missing"
        blocks = resp.json().get("injuries", [])
        q = team_filter.strip().lower()
        rows: List[Dict[str, Any]] = []
        for team_block in blocks:
            team_name = team_block.get("displayName", "")
            if q and q not in team_name.lower():
                continue
            for inj in team_block.get("injuries", []):
                athlete = inj.get("athlete", {})
                status = inj.get("status", "")
                detail = inj.get("shortComment") or inj.get("longComment") or ""
                rows.append({
                    "Team": team_name,
                    "Player": athlete.get("displayName", ""),
                    "Position": athlete.get("position", {}).get("abbreviation", ""),
                    "Status": status,
                    "Update": detail[:120],
                })
        return rows, "Loaded"
    except Exception:
        return [], "Missing"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_sleeper_nfl_players() -> Tuple[List[Dict[str, Any]], str]:
    url = "https://api.sleeper.app/v1/players/nfl"
    try:
        resp = requests.get(url, timeout=20)
        if resp.status_code != 200:
            return [], "Missing"
        raw = resp.json()
        if not isinstance(raw, dict):
            return [], "Missing"
        players: List[Dict[str, Any]] = []
        for pid, info in raw.items():
            if not isinstance(info, dict):
                continue
            if not info.get("active"):
                continue
            pos = info.get("position", "")
            if pos not in ("QB", "RB", "WR", "TE"):
                continue
            full_name = info.get("full_name") or f"{info.get('first_name', '')} {info.get('last_name', '')}".strip()
            if not full_name:
                continue
            players.append({
                "Player": full_name,
                "Team": info.get("team") or "FA",
                "Position": pos,
                "Status": info.get("injury_status") or info.get("status") or "Active",
                "Depth": info.get("depth_chart_order") or "—",
            })
        players.sort(key=lambda r: (r["Team"], r["Position"], r["Player"]))
        return players, "Loaded"
    except Exception:
        return [], "Missing"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nba_last_10(player_name: str) -> Tuple[Optional[pd.DataFrame], str]:
    if nba_players_static is None or nba_gamelog is None:
        return None, "Missing"
    try:
        matches = nba_players_static.find_players_by_full_name(player_name.strip())
        if not matches:
            return None, "Ready"
        active = [m for m in matches if m.get("is_active")]
        chosen = active[0] if active else matches[0]
        gl = nba_gamelog.PlayerGameLog(player_id=chosen["id"], season="2025-26")
        df = gl.get_data_frames()[0]
        if df.empty:
            gl = nba_gamelog.PlayerGameLog(player_id=chosen["id"])
            df = gl.get_data_frames()[0]
        if df.empty:
            return None, "Missing"

        # Exclude injury-shortened exits (<8 minutes)
        def _parse_min(val: Any) -> float:
            try:
                s = str(val)
                if ":" in s:
                    mm, ss = s.split(":")
                    return float(mm) + float(ss) / 60.0
                return float(s)
            except Exception:
                return 0.0

        df["MIN_NUM"] = df["MIN"].apply(_parse_min)
        df_clean = df[df["MIN_NUM"] >= 8.0].head(10).copy()
        if df_clean.empty:
            return None, "Missing"
        keep_cols = [c for c in ["GAME_DATE", "MATCHUP", "MIN_NUM", "PTS", "REB", "AST", "FG3M", "FGA", "FG3A", "FTA"] if c in df_clean.columns]
        out = df_clean[keep_cols].rename(columns={"MIN_NUM": "MIN"})
        out["MIN"] = out["MIN"].round(1)
        return out.reset_index(drop=True), "Loaded"
    except Exception:
        return None, "Missing"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nfl_last_10(player_name: str) -> Tuple[Optional[pd.DataFrame], str]:
    if nfl_reader is None:
        return None, "Missing"
    try:
        season = dt.datetime.now().year
        try:
            df = nfl_reader.load_player_stats([season])
        except Exception:
            df = nfl_reader.load_player_stats([season - 1])
        if hasattr(df, "to_pandas"):
            df = df.to_pandas()
        if df is None or df.empty:
            return None, "Missing"
        name_col = "player_display_name" if "player_display_name" in df.columns else "player_name"
        if name_col not in df.columns:
            return None, "Missing"
        mask = df[name_col].astype(str).str.lower().str.contains(player_name.strip().lower(), na=False)
        sub = df[mask].copy()
        if sub.empty:
            return None, "Ready"
        if "week" in sub.columns:
            sub = sub.sort_values("week", ascending=False)
        cols = [
            c for c in [
                "week", "opponent_team", "attempts", "passing_yards", "passing_tds",
                "carries", "rushing_yards", "targets", "receptions", "receiving_yards",
            ]
            if c in sub.columns
        ]
        return sub[cols].head(10).reset_index(drop=True), "Loaded"
    except Exception:
        return None, "Missing"


# ---------------------------------------------------------------------------
# Session State Defaults
# ---------------------------------------------------------------------------
if "picks" not in st.session_state:
    st.session_state.picks = []
if "bet_log" not in st.session_state:
    st.session_state.bet_log = pd.DataFrame(columns=DEFAULT_LOG_COLUMNS)
if "co_proj_pts" not in st.session_state:
    st.session_state.co_proj_pts = None


# ---------------------------------------------------------------------------
# Badge Rendering Helper
# ---------------------------------------------------------------------------
def badge_html(status: str) -> str:
    s = status.lower()
    if "loaded" in s:
        cls = "badge-loaded"
    elif "ready" in s:
        cls = "badge-ready"
    elif "limit" in s:
        cls = "badge-limit"
    else:
        cls = "badge-missing"
    return f'<span class="badge {cls}">{status}</span>'


def check_key_group_status(key_names: List[str]) -> str:
    keys = get_secret_keys(key_names)
    if not keys:
        return "Missing"
    return f"Ready ({len(keys)}/{len(key_names)} keys)"


# ---------------------------------------------------------------------------
# Sidebar: Bankroll Settings (Tailored Defaults)
# ---------------------------------------------------------------------------
with st.sidebar:
    st.markdown(f"### 💰 Bankroll Settings")
    st.caption(f"NFL & NBA Prop Analyst · **{APP_VERSION}**")

    total_bankroll = st.number_input(
        "Total Bankroll ($)",
        min_value=1.0,
        max_value=100000.0,
        value=20.00,
        step=5.00,
        format="%.2f",
    )
    sizing_mode = st.radio(
        "Bet Sizing Mode",
        options=[
            "Tiered Dollar Sizing ($0.50 / $1.00)",
            "Percentage / Conservative Kelly",
        ],
        index=0,
    )
    if sizing_mode.startswith("Tiered"):
        std_play_amt = st.number_input("Standard Play ($)", min_value=0.10, max_value=1000.0, value=0.50, step=0.25, format="%.2f")
        strong_play_amt = st.number_input("Strong / High-Confidence Play ($)", min_value=0.10, max_value=2000.0, value=1.00, step=0.25, format="%.2f")
        st.caption(f"Equal to {(std_play_amt / total_bankroll) * 100:.1f}% standard / {(strong_play_amt / total_bankroll) * 100:.1f}% strong.")
        kelly_fraction = 0.25
    else:
        std_play_amt = round(total_bankroll * 0.025, 2)
        strong_play_amt = round(total_bankroll * 0.05, 2)
        kelly_fraction = st.slider("Kelly Safety Fraction", min_value=0.10, max_value=0.50, value=0.25, step=0.05)
        st.caption(f"Capped at 5% max (${strong_play_amt:.2f}) for discipline.")

    daily_cap = st.slider(
        "Daily Cap ($)",
        min_value=2.00,
        max_value=max(3.00, float(round(total_bankroll * 0.25, 2))),
        value=2.50,
        step=0.25,
        format="$%.2f",
    )

    today_str = dt.date.today().isoformat()
    today_staked = 0.0
    if not st.session_state.bet_log.empty and "Date" in st.session_state.bet_log.columns:
        today_rows = st.session_state.bet_log[st.session_state.bet_log["Date"] == today_str]
        today_staked = float(pd.to_numeric(today_rows["Stake ($)"], errors="coerce").fillna(0.0).sum())
    st.metric("Staked Today vs. Daily Cap", f"${today_staked:.2f} / ${daily_cap:.2f}")
    if today_staked >= daily_cap:
        st.warning("Daily cap reached — hold off until the next slate.")

    st.divider()
    st.markdown("**Quick Odds Check Sites**")
    st.caption("Betwatch.io · WagerWise · PropCruncher · OddsPortal · SportsGameOdds · The Odds API")


# ---------------------------------------------------------------------------
# Header & Top Live Data Connection Status Panel (All 6 Feeds)
# ---------------------------------------------------------------------------
st.markdown(f"# NFL & NBA Player Prop Analyst — {APP_VERSION}")
st.caption(
    "Plain-English prop checker built for **Kalshi**, **PrizePicks**, and **Underdog Fantasy**. "
    "Missing live data is always marked **Missing** — never guessed."
)

# Check light live feeds for status bar (cached)
odds_games_nfl_preview, odds_status = fetch_odds_games("NFL")
if odds_status == "Missing" and get_secret_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"]):
    odds_status = check_key_group_status(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])

sgo_status = check_key_group_status(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2"])
kalshi_preview, kalshi_status = fetch_kalshi_markets("", limit=5)
_, weather_status = fetch_open_meteo_wind("Buffalo Bills")
espn_preview, espn_status = fetch_espn_scoreboard("NFL")
sleeper_players, sleeper_status = fetch_sleeper_nfl_players()
logs_status = "Ready" if (nfl_reader is not None or nba_gamelog is not None) else "Missing"

with st.expander("📡 Live Data Connection Status (6 Live Feeds + Game Logs)", expanded=True):
    st.markdown(
        f"""
        <div class="status-grid">
            <div class="status-card">
                <div class="status-title">1. The Odds API (Sharp Lines)</div>
                {badge_html(odds_status)}
            </div>
            <div class="status-card">
                <div class="status-title">2. SportsGameOdds (DFS Lines)</div>
                {badge_html(sgo_status)}
            </div>
            <div class="status-card">
                <div class="status-title">3. Kalshi Markets (No Key)</div>
                {badge_html(kalshi_status)}
            </div>
            <div class="status-card">
                <div class="status-title">4. Open-Meteo Wind (No Key)</div>
                {badge_html(weather_status)}
            </div>
            <div class="status-card">
                <div class="status-title">5. ESPN Live Scores & Injuries</div>
                {badge_html(espn_status)}
            </div>
            <div class="status-card">
                <div class="status-title">6. Sleeper NFL Roster List</div>
                {badge_html(sleeper_status)}
            </div>
        </div>
        <div class="small-note">Free Player Game Logs (last 10 games, excluding NBA exits under 8 min): {badge_html(logs_status)}</div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Stake Sizing Helper
# ---------------------------------------------------------------------------
def suggest_stake(
    verdict: str,
    confidence: str,
    low_prob: float,
    implied_hurdle: float,
    efficiency_driven: bool,
) -> float:
    if verdict != "Play":
        return 0.0
    if sizing_mode.startswith("Tiered"):
        base = strong_play_amt if confidence == "High" else std_play_amt
        if confidence == "Low":
            base = min(base, round(std_play_amt * 0.5, 2))
        if efficiency_driven:
            base = round(base * 0.5, 2)
        return max(round(base, 2), 0.25) if base > 0 else 0.0
    else:
        b = (1.0 / implied_hurdle) - 1.0 if implied_hurdle > 0 else 0.0
        q = 1.0 - low_prob
        raw_k = ((b * low_prob) - q) / b if b > 0 else 0.0
        if raw_k <= 0:
            return 0.0
        stake = total_bankroll * raw_k * kelly_fraction
        if confidence == "Medium":
            stake *= 0.75
        elif confidence == "Low":
            stake *= 0.40
        if efficiency_driven:
            stake *= 0.50
        return round(min(stake, strong_play_amt), 2)


# ---------------------------------------------------------------------------
# Alternate-Line Ladder Builder
# ---------------------------------------------------------------------------
def build_alt_line_ladder(main_line: float, mean_val: float, sd_val: float, skew_type: str, sport: str, prop_name: str) -> pd.DataFrame:
    if main_line <= 0:
        return pd.DataFrame()
    if any(k in prop_name.lower() for k in ("yard", "pts", "point", "passing", "rushing", "receiving")):
        step = 10.0 if ("yard" in prop_name.lower() and sport == "NFL") else (5.0 if "yard" in prop_name.lower() else 2.5)
    elif any(k in prop_name.lower() for k in ("attempt", "carries")):
        step = 2.5
    else:
        step = 1.0

    offsets = [-3, -2, -1, 0, 1, 2, 3]
    rows = []
    for off in offsets:
        alt_line = round(main_line + (off * step), 1)
        if alt_line <= 0:
            continue
        ov_p, un_p, _ = distribution_probs(mean_val, sd_val, alt_line, skew_type)
        marker = "★ Main" if off == 0 else ""
        rows.append({
            "Line": f"{alt_line:g} {marker}".strip(),
            "True Over %": f"{ov_p * 100:.1f}%",
            "Fair Over Odds": prob_to_american(ov_p),
            "True Under %": f"{un_p * 100:.1f}%",
            "Fair Under Odds": prob_to_american(un_p),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Main App Tabs
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs([
    "1. Add & Check Pick",
    "2. Live Slates & Injuries",
    "3. Results & SGP Check",
    "4. Post-Bet CLV Log",
])


# ===========================================================================
# TAB 1: 1. Add & Check Pick
# ===========================================================================
with tab1:
    st.markdown("### Pick Setup & Live Game Matchup")
    c_top1, c_top2, c_top3 = st.columns([1, 1.4, 1.2])
    with c_top1:
        sport = st.selectbox("Sport", ["NFL", "NBA"], key="pick_sport")
    with c_top2:
        live_games, games_status = fetch_odds_games(sport)
        game_options = [g["label"] for g in live_games] + ["Enter matchup manually"]
        selected_game_label = st.selectbox(
            f"Live Game Matchup ({sport})",
            options=game_options,
            help="Auto-fills Spread, Total, Home Team (for NFL wind), and connects Step 1 live odds.",
        )
    with c_top3:
        market_dict = NFL_MARKETS if sport == "NFL" else NBA_MARKETS
        prop_name = st.selectbox("Stat / Prop Type", list(market_dict.keys()), key="pick_prop")

    selected_game = next((g for g in live_games if g["label"] == selected_game_label), None)
    selected_event_id = selected_game["event_id"] if selected_game else ""
    auto_home = selected_game["home_team"] if selected_game else ""
    auto_spread = selected_game["home_spread"] if (selected_game and selected_game["home_spread"] is not None) else 0.0
    auto_total = selected_game["total"] if (selected_game and selected_game["total"] is not None) else (44.5 if sport == "NFL" else 226.5)

    pcol1, pcol2, pcol3, pcol4 = st.columns([1.6, 0.9, 0.9, 1.2])
    with pcol1:
        player_name = st.text_input("Player Name", placeholder="e.g., Josh Allen or Jayson Tatum")
    with pcol2:
        side = st.selectbox("Pick Side", ["Over", "Under"])
    with pcol3:
        platform_line = st.number_input("Platform Line", min_value=0.0, value=25.5, step=0.5, format="%.1f")
    with pcol4:
        platform = st.selectbox("Platform", ["Kalshi", "PrizePicks", "Underdog Fantasy"])

    if is_whole_number_line(platform_line) and platform_line > 0:
        st.info("⚠️ Whole-number line detected — landing exactly on this number is a **push/tie** (refund or downgraded leg).")

    # --- Optional Quick Live Odds Pullers ---
    with st.expander("🔎 Pull Live Odds for This Game / Player (The Odds API, SportsGameOdds, Kalshi)", expanded=False):
        b1, b2, b3 = st.columns(3)
        pull_odds_btn = b1.button("Pull Sharp Odds (Pinnacle/DK/FD)", use_container_width=True)
        pull_dfs_btn = b2.button("Check PrizePicks / Underdog Lines", use_container_width=True)
        pull_kalshi_btn = b3.button("Check Kalshi Open Markets", use_container_width=True)

        if pull_odds_btn:
            if not selected_event_id:
                st.warning("Pick a live matchup from the dropdown above first (not manual entry).")
            else:
                props_rows, pr_status = fetch_odds_event_props(sport, selected_event_id, market_dict[prop_name])
                if props_rows:
                    df_p = pd.DataFrame(props_rows)
                    if player_name.strip():
                        filtered = df_p[df_p["player"].str.lower().str.contains(player_name.strip().lower(), na=False)]
                        if not filtered.empty:
                            df_p = filtered
                    st.dataframe(df_p, use_container_width=True, hide_index=True)
                else:
                    st.warning(f"No live prop lines returned ({pr_status}). Check manual odds sites below.")

        if pull_dfs_btn:
            dfs_rows, dfs_st = fetch_sportsgameodds_props(sport, player_name)
            if dfs_rows:
                st.dataframe(pd.DataFrame(dfs_rows), use_container_width=True, hide_index=True)
            else:
                st.warning(f"SportsGameOdds status: **{dfs_st}** — no matching DFS lines found right now.")

        if pull_kalshi_btn:
            k_rows, k_st = fetch_kalshi_markets(player_name, limit=15)
            if k_rows:
                st.dataframe(pd.DataFrame(k_rows), use_container_width=True, hide_index=True)
            else:
                st.warning(f"Kalshi status: **{k_st}** — no matching open contracts right now.")

    # -----------------------------------------------------------------------
    # STEP 1 — Sharp Market Anchor (60% weight, Tiered Fallback)
    # -----------------------------------------------------------------------
    st.markdown("---")
    st.markdown("### Step 1 — Sharp Market Anchor (60% Weight · Tiered Fallback)")
    s1a, s1b, s1c = st.columns([1.4, 1.3, 1.0])
    with s1a:
        anchor_tier = st.selectbox(
            "Sharp Odds Tier Available",
            [
                "Tier 1: Pinnacle Exact Line (Max High Confidence)",
                "Tier 2: Backup Avg DK + FD / 2+ Major Books (Cap Med)",
                "Tier 3: Missing / Unavailable (Cap Low Confidence)",
            ],
        )
    with s1b:
        odds_source = st.selectbox("Odds Source", ODDS_SOURCES)
    with s1c:
        sharp_line = st.number_input("Sharp Reference Line", min_value=0.0, value=float(platform_line), step=0.5, format="%.1f")

    if abs(sharp_line - platform_line) > 0.01 and not anchor_tier.startswith("Tier 3"):
        st.warning(
            f"⚠️ **Line Mismatch Flag:** Platform line is **{platform_line:g}** vs. sharp reference line **{sharp_line:g}** "
            f"(difference: **{abs(platform_line - sharp_line):g}**). Always compare exact same lines before trusting a price."
        )

    anchor_over_prob: Optional[float] = None
    anchor_under_prob: Optional[float] = None
    if anchor_tier.startswith("Tier 1"):
        c1, c2 = st.columns(2)
        pin_over = c1.number_input("Pinnacle Over Odds (American)", value=-110, step=5, key="pin_ov")
        pin_under = c2.number_input("Pinnacle Under Odds (American)", value=-110, step=5, key="pin_un")
        anchor_over_prob, anchor_under_prob = power_devig(pin_over, pin_under)
        if anchor_over_prob is not None:
            st.success(f"Fair Sharp Odds (house margin stripped): **Over {anchor_over_prob*100:.1f}%** / **Under {anchor_under_prob*100:.1f}%**")
    elif anchor_tier.startswith("Tier 2"):
        c1, c2, c3, c4 = st.columns(4)
        dk_ov = c1.number_input("DraftKings Over Odds", value=-115, step=5)
        dk_un = c2.number_input("DraftKings Under Odds", value=-105, step=5)
        fd_ov = c3.number_input("FanDuel Over Odds", value=-112, step=5)
        fd_un = c4.number_input("FanDuel Under Odds", value=-108, step=5)
        p_dk_ov, p_dk_un = power_devig(dk_ov, dk_un)
        p_fd_ov, p_fd_un = power_devig(fd_ov, fd_un)
        if p_dk_ov is not None and p_fd_ov is not None:
            anchor_over_prob = 0.5 * (p_dk_ov + p_fd_ov)
            anchor_under_prob = 0.5 * (p_dk_un + p_fd_un)
            st.info(f"Tier 2 Backup Avg (DK + FD, capped at Medium): **Over {anchor_over_prob*100:.1f}%** / **Under {anchor_under_prob*100:.1f}%**")
    else:
        st.warning("Tier 3 — Sharp anchor marked **Missing**. Confidence is capped at **Low** until you check Betwatch.io, WagerWise, PropCruncher, OddsPortal, SportsGameOdds, or The Odds API.")

    # NEW v2.0 Opening Line / Opening Odds (Line Movement)
    with st.expander("📈 Optional: Opening Line & Line Movement Tracker (v2.0)", expanded=False):
        lm1, lm2, lm3 = st.columns(3)
        track_opening = lm1.checkbox("Track Opening Line", value=False)
        open_line = lm2.number_input("Opening Line", min_value=0.0, value=float(platform_line), step=0.5, format="%.1f", disabled=not track_opening)
        open_odds = lm3.number_input("Opening Side Odds (American)", value=-110, step=5, disabled=not track_opening)
        if track_opening:
            line_shift = platform_line - open_line
            open_imp = american_to_implied(open_odds)
            cur_ref_prob = (anchor_over_prob if side == "Over" else anchor_under_prob)
            direction = "up" if line_shift > 0 else ("down" if line_shift < 0 else "unchanged")
            msg = f"Line Movement: **{open_line:g} → {platform_line:g}** ({line_shift:+.1f}, moved {direction})"
            if open_imp is not None and cur_ref_prob is not None:
                prob_shift = (cur_ref_prob - open_imp) * 100.0
                msg += f" · Market side % shift: **{prob_shift:+.1f}%**"
            st.info(msg)

    # -----------------------------------------------------------------------
    # STEP 2 — Role & Opportunity Floor (25% weight)
    # -----------------------------------------------------------------------
    st.markdown("---")
    st.markdown("### Step 2 — Role & Opportunity Floor (25% Weight)")
    role_col1, role_col2 = st.columns([1.2, 1.3])
    with role_col1:
        if sport == "NFL":
            st.caption("NFL Floor Targets: **QB ≥25 pass attempts · RB ≥10 carries · WR/TE ≥4 targets**")
            role_status = st.selectbox(
                "Role Floor Check",
                ["Strong / Clear Starter (Meets Floor)", "Neutral / Solid Role", "Thin / Committee / Risky (< Floor)", "Missing Role Data"],
            )
            role_notes = st.text_input("Usage Notes (snap%, rush%, route%, target%, TPRR, red-zone)")
        else:
            st.caption("NBA Floor Target: **≥24 MPG projected** (always exclude injury exits under 8 minutes).")
            role_status = st.selectbox(
                "Role Floor Check",
                ["Strong / ≥28 MPG Clear Role", "Neutral / 24–27 MPG", "Thin / Minutes Risk (<24 MPG)", "Missing Role Data"],
            )
            role_notes = st.text_input("Usage Notes (USG%, potential assists/rebounds, On/Off injury vacuum)")

    with role_col2:
        if st.button("Pull Free Last-10 Game Log", use_container_width=True):
            if not player_name.strip():
                st.warning("Enter a player name first.")
            elif sport == "NBA":
                df_gl, gl_st = fetch_nba_last_10(player_name)
                if df_gl is not None:
                    st.success(f"Loaded last {len(df_gl)} full NBA games (exits <8 min excluded).")
                    st.dataframe(df_gl, use_container_width=True, hide_index=True)
                else:
                    st.warning(f"NBA game log status: **{gl_st}** — marked Missing.")
            else:
                df_gl, gl_st = fetch_nfl_last_10(player_name)
                if df_gl is not None:
                    st.success(f"Loaded last {len(df_gl)} NFL games.")
                    st.dataframe(df_gl, use_container_width=True, hide_index=True)
                else:
                    st.warning(f"NFL game log status: **{gl_st}** — marked Missing.")

    # NEW v2.0 Circles Off NBA Points Projection Helper
    if sport == "NBA":
        with st.expander("🏀 v2.0 Circles Off NBA Points Projection Helper (Volume vs. Shooting Luck)", expanded=(prop_name == "Points")):
            st.caption(
                "Reminder: Avoid relying on **Last 5 games alone** and avoid extreme raw hit rates "
                "(**18/20 ≈ 86%** next game, **20/20 ≈ 92%** next game). Blend repeatable volume and pull hot shooting back to earth."
            )
            co1, co2, co3 = st.columns(3)
            with co1:
                st.markdown("**1. 75/25 Minutes Blend**")
                min_l10 = st.number_input("Last 10 MPG (no <8 min exits)", min_value=0.0, value=32.0, step=0.5)
                min_ssn = st.number_input("Season Avg MPG", min_value=0.0, value=31.0, step=0.5)
                game_script_min = st.selectbox(
                    "Game-Script Minutes Adj",
                    ["Normal (0 min)", "Blowout Risk 20+ pt (−3 min)", "Tight Game ≤5 Spread (+2 min)"],
                )
                scorer_out = st.checkbox("Leading scorer out? (+1.7 min, +11% shots/min, +2.3 pts hint)")
                adj_min = (0.75 * min_l10) + (0.25 * min_ssn)
                if "−3 min" in game_script_min:
                    adj_min -= 3.0
                elif "+2 min" in game_script_min:
                    adj_min += 2.0
                if scorer_out:
                    adj_min += 1.7
                st.metric("Blended Projected MPG", f"{max(adj_min, 0.0):.1f}")

            with co2:
                st.markdown("**2. 50/50 Shot Volume Blend**")
                two_pa_l10 = st.number_input("2PA/min (Last 10)", min_value=0.0, value=0.32, step=0.01, format="%.2f")
                two_pa_ssn = st.number_input("2PA/min (Season)", min_value=0.0, value=0.30, step=0.01, format="%.2f")
                three_pa_l10 = st.number_input("3PA/min (Last 10)", min_value=0.0, value=0.18, step=0.01, format="%.2f")
                three_pa_ssn = st.number_input("3PA/min (Season)", min_value=0.0, value=0.17, step=0.01, format="%.2f")
                fta_ssn = st.number_input("FTA/min (Season-heavy)", min_value=0.0, value=0.14, step=0.01, format="%.2f")
                two_pa_pm = 0.5 * two_pa_l10 + 0.5 * two_pa_ssn
                three_pa_pm = 0.5 * three_pa_l10 + 0.5 * three_pa_ssn
                if scorer_out:
                    two_pa_pm *= 1.11
                    three_pa_pm *= 1.11

            with co3:
                st.markdown("**3. Shooting Luck Regression**")
                st.caption("Zero weight on hot last-10 streaks (3P% carries over only ~10%). Cushions: 100 2s, 200 3s, 25 FTs.")
                fg2_cur = st.number_input("Current Season 2P%", min_value=0.0, max_value=1.0, value=0.53, step=0.01, format="%.2f")
                fg2_cur_att = st.number_input("Current 2PA count", min_value=0, value=300, step=20)
                fg2_last = st.number_input("Last Season 2P%", min_value=0.0, max_value=1.0, value=0.52, step=0.01, format="%.2f")
                fg2_last_att = st.number_input("Last Season 2PA count", min_value=0, value=500, step=25)

                fg3_cur = st.number_input("Current Season 3P%", min_value=0.0, max_value=1.0, value=0.37, step=0.01, format="%.2f")
                fg3_cur_att = st.number_input("Current 3PA count", min_value=0, value=180, step=20)
                fg3_last = st.number_input("Last Season 3P%", min_value=0.0, max_value=1.0, value=0.36, step=0.01, format="%.2f")
                fg3_last_att = st.number_input("Last Season 3PA count", min_value=0, value=320, step=25)

                ft_cur = st.number_input("Current Season FT%", min_value=0.0, max_value=1.0, value=0.82, step=0.01, format="%.2f")
                ft_cur_att = st.number_input("Current FTA count", min_value=0, value=120, step=15)

                reg_2p = (fg2_cur * fg2_cur_att + 0.5 * fg2_last * fg2_last_att + 0.53 * 100) / (fg2_cur_att + 0.5 * fg2_last_att + 100)
                reg_3p = (fg3_cur * fg3_cur_att + 0.5 * fg3_last * fg3_last_att + 0.36 * 200) / (fg3_cur_att + 0.5 * fg3_last_att + 200)
                reg_ft = (ft_cur * ft_cur_att + 0.78 * 25) / (ft_cur_att + 25)

                proj_pts_co = max(adj_min, 0.0) * ((two_pa_pm * 2.0 * reg_2p) + (three_pa_pm * 3.0 * reg_3p) + (fta_ssn * reg_ft))
                st.metric("Circles Off Projected Points", f"{proj_pts_co:.1f} pts")
                if st.button("Use This Projection in Step 4", key="use_co_pts"):
                    st.session_state.co_proj_pts = round(proj_pts_co, 1)
                    st.success(f"Applied {proj_pts_co:.1f} pts to Step 4 below.")

    # -----------------------------------------------------------------------
    # STEP 3 — Game Environment & Script Filters (15% weight)
    # -----------------------------------------------------------------------
    st.markdown("---")
    st.markdown("### Step 3 — Game Environment & Script Filters (15% Weight)")
    st.caption("Keep environment nudges modest (**±1% to ±5%**) and never double-count factors already priced into Pinnacle.")

    e1, e2, e3, e4 = st.columns(4)
    team_spread = e1.number_input("Home/Team Spread", value=float(auto_spread), step=0.5, format="%.1f")
    game_total = e2.number_input("Game Total (O/U)", value=float(auto_total), step=0.5, format="%.1f")
    implied_team_total = (game_total / 2.0) - (team_spread / 2.0)
    e3.metric("Implied Team Total", f"{implied_team_total:.1f}", help="NFL league avg ~22.5 pts.")
    home_team = e4.text_input("Home Team (for NFL Wind)", value=auto_home)

    wind_adj_note = "No wind penalty."
    if sport == "NFL":
        if home_team.strip():
            w_info, w_st = fetch_open_meteo_wind(home_team)
            if w_st == "Loaded":
                if w_info["is_dome"]:
                    st.info(f"🏟️ **{w_info['stadium']}** — Indoor / Dome (no wind risk).")
                else:
                    wind_val = w_info.get("wind_mph", 0.0)
                    msg = f"🌬️ **{w_info['stadium']}** — Wind: **{wind_val:.1f} mph** · Gusts: **{w_info.get('gust_mph', 0):.1f} mph** · Temp: **{w_info.get('temp_f', 0):.0f}°F**"
                    if wind_val >= 15:
                        st.warning(msg + " — **15+ mph wind alert!**")
                        wind_adj_note = f"High wind ({wind_val:.1f} mph)"
                    else:
                        st.success(msg)
        env_c1, env_c2 = st.columns(2)
        def_matchup = env_c1.selectbox("Defense vs. Position", ["Neutral", "Friendly / Funnel (+2%)", "Tough Matchup (−2%)"])
        trench_injury = env_c2.text_input("O-Line / Trench Injuries Note", placeholder="e.g., LT questionable")
    else:
        env_c1, env_c2, env_c3 = st.columns(3)
        def_matchup = env_c1.selectbox("Pace / Defensive Scheme", ["Neutral", "Fast Pace / Soft Defense (+2%)", "Slow Pace / Tough Defense (−2%)"])
        b2b_flag = env_c2.checkbox("Back-to-Back Fatigue (0 days rest)")
        blowout_flag = abs(team_spread) >= 11.5
        env_c3.metric("Blowout Risk (11.5+ spread)", "Yes — Alert" if blowout_flag else "Low")
        if b2b_flag:
            st.warning("Back-to-back game (0 days rest) — watch shooting legs and late-game minutes.")

    # Modest env nudge (-5% to +5%)
    env_nudge_pct = st.slider(
        "Total Environment Nudge on True % (Cap ±5%)",
        min_value=-5.0,
        max_value=5.0,
        value=0.0,
        step=0.5,
        format="%+.1f%%",
    )

    # -----------------------------------------------------------------------
    # STEP 4 — Distribution Sanity Check & Mean-vs-Median
    # -----------------------------------------------------------------------
    st.markdown("---")
    st.markdown("### Step 4 — Distribution Sanity Check & Mean vs. Median (v2.0)")

    default_preset = "NBA Points (0.32×, Symmetric)" if sport == "NBA" else "NFL Passing Yards (0.30×, Symmetric)"
    if sport == "NFL":
        if "rush" in prop_name.lower() and "yard" in prop_name.lower():
            default_preset = "NFL Rushing Yards — Standard (0.56×, Right-Skewed)"
        elif "receiv" in prop_name.lower() and "yard" in prop_name.lower():
            default_preset = "NFL Receiving Yards (0.64×, Right-Skewed)"
        elif "pass attempt" in prop_name.lower():
            default_preset = "NFL Pass Attempts (0.25×, Symmetric)"
        elif "carr" in prop_name.lower():
            default_preset = "NFL Carries (0.39×, Symmetric)"
    elif sport == "NBA":
        if "rebound" in prop_name.lower():
            default_preset = "NBA Rebounds (0.38×, Symmetric)"
        elif "assist" in prop_name.lower():
            default_preset = "NBA Assists (0.42×, Symmetric)"

    preset_keys = list(VOLATILITY_PRESETS.keys())
    preset_choice = st.selectbox(
        "Stat Shape & Typical Swing Preset",
        preset_keys,
        index=preset_keys.index(default_preset),
    )
    preset = VOLATILITY_PRESETS[preset_choice]

    default_proj = float(st.session_state.co_proj_pts) if (sport == "NBA" and prop_name == "Points" and st.session_state.co_proj_pts is not None) else float(platform_line)
    d1, d2, d3 = st.columns([1.1, 1.1, 1.2])
    proj_mean = d1.number_input("Projected Average (Mean)", min_value=0.1, value=max(default_proj, 0.5), step=0.5, format="%.1f")
    if "Custom" in preset_choice:
        mult_used = d2.number_input("Spread Multiplier (SD / Average)", min_value=0.10, max_value=1.20, value=0.35, step=0.02, format="%.2f")
        skew_type = d3.radio("Curve Shape", ["Symmetric (Bell Curve)", "Right-Skewed Curve"], horizontal=True)
    else:
        mult_used = preset["mult"]
        skew_type = preset["skew"]
        d2.metric("Volatility Multiplier", f"{mult_used:.2f}×")
        d3.metric("Curve Shape", "Right-Skewed" if "Right" in skew_type else "Symmetric")

    sd_val = proj_mean * mult_used
    curve_over_p, curve_under_p, typical_median = distribution_probs(proj_mean, sd_val, platform_line, skew_type)

    dm1, dm2, dm3, dm4 = st.columns(4)
    dm1.metric("Projected Average (Mean)", f"{proj_mean:.1f}")
    dm2.metric("Typical Game (Median)", f"{typical_median:.1f}")
    dm3.metric("Typical Swing (±1 SD)", f"±{sd_val:.1f}")
    dm4.metric(f"Curve {side} %", f"{(curve_over_p if side == 'Over' else curve_under_p)*100:.1f}%")

    if "Right-Skewed" in skew_type:
        st.info(
            f"📌 **Why Mean ≠ Median:** Because big outlier games pull the average up, this player's **projected average ({proj_mean:.1f})** "
            f"sits above their **typical game ({typical_median:.1f})**. That is why the curve gives a more honest Over/Under % than comparing mean to line."
        )
    else:
        st.caption(preset["note"])

    uncertainty_driver = st.selectbox(
        "What Drives Any Edge Here? (Volume vs. Efficiency)",
        [
            "Volume / Role Driven (More Reliable)",
            "Mixed Volume & Efficiency",
            "Efficiency / Hot-Shooting Driven (Recommend Sizing Down)",
        ],
    )
    efficiency_driven = uncertainty_driver.startswith("Efficiency")
    if efficiency_driven:
        st.warning("Efficiency-driven edges swing more wildly week to week — stake size will automatically be cut in half.")

    # Alternate-Line Ladder Pricer (NEW v2.0)
    with st.expander("🪜 v2.0 Alternate-Line Ladder Pricer", expanded=True):
        st.caption("Uses your projected average, typical swing (SD), and curve shape to price nearby alternate lines.")
        ladder_df = build_alt_line_ladder(platform_line, proj_mean, sd_val, skew_type, sport, prop_name)
        if not ladder_df.empty:
            st.dataframe(ladder_df, use_container_width=True, hide_index=True)

    # -----------------------------------------------------------------------
    # Combine Model Estimate & Market Sanity Check (v2.0)
    # -----------------------------------------------------------------------
    curve_side_p = curve_over_p if side == "Over" else curve_under_p
    anchor_side_p = (anchor_over_prob if side == "Over" else anchor_under_prob) if anchor_over_prob is not None else None

    role_nudge = 0.0
    if "Strong" in role_status:
        role_nudge = 0.015
    elif "Thin" in role_status:
        role_nudge = -0.025

    env_nudge = env_nudge_pct / 100.0

    # Weighted blend: 60% sharp anchor (when present), 25% role/curve, 15% environment
    if anchor_side_p is not None:
        est_mid = (0.60 * anchor_side_p) + (0.25 * (curve_side_p + role_nudge)) + (0.15 * (curve_side_p + env_nudge))
        half_width = 0.020 if anchor_tier.startswith("Tier 1") else 0.032
    else:
        est_mid = curve_side_p + role_nudge + env_nudge
        half_width = 0.045

    if efficiency_driven:
        half_width += 0.012
    est_mid = min(max(est_mid, 0.02), 0.98)
    est_low = max(est_mid - half_width, 0.01)
    est_high = min(est_mid + half_width, 0.99)

    # NEW v2.0 Market Sanity Check (>8% disagreement)
    if anchor_side_p is not None:
        disagreement_pct = abs(curve_side_p - anchor_side_p) * 100.0
        if disagreement_pct > 8.0:
            st.error(
                f"🚨 **Market Sanity Check ({disagreement_pct:.1f}% gap):** Your curve estimate (**{curve_side_p*100:.1f}%**) disagrees sharply "
                f"with stripped Pinnacle/market odds (**{anchor_side_p*100:.1f}%**). **Ask yourself: what does the market know that I don't?**"
            )

    # -----------------------------------------------------------------------
    # STEP 5 — Platform Break-Even Gate (Single-Leg First)
    # -----------------------------------------------------------------------
    st.markdown("---")
    st.markdown("### Step 5 — Platform Break-Even Gate (Single-Leg First)")
    g1, g2 = st.columns([1.2, 1.4])
    with g1:
        if platform == "Kalshi":
            kalshi_ask = st.number_input("Kalshi Ask Price ($0.01 – $0.99)", min_value=0.01, max_value=0.99, value=0.50, step=0.01, format="%.2f")
            fee = kalshi_taker_fee(kalshi_ask)
            platform_hurdle = min(kalshi_ask + fee, 0.995)
            taken_price_label = f"${kalshi_ask:.2f} (+${fee:.3f} fee)"
            st.caption(f"Taker fee: **${fee:.3f}** (`0.07 × p × (1−p)`). Total break-even hurdle: **{platform_hurdle*100:.2f}%**.")
        elif platform == "PrizePicks":
            pp_format = st.selectbox("PrizePicks Format", ["5-Pick Flex (~54.34%)", "6-Pick Flex (~54.21%)", "Custom / Power Implied %"])
            if "5-Pick" in pp_format:
                platform_hurdle = 0.5434
                taken_price_label = "5-Pick Flex (54.34%)"
            elif "6-Pick" in pp_format:
                platform_hurdle = 0.5421
                taken_price_label = "6-Pick Flex (54.21%)"
            else:
                cust_pp = st.number_input("Custom Implied % per Leg", min_value=45.0, max_value=70.0, value=57.74, step=0.1)
                platform_hurdle = cust_pp / 100.0
                taken_price_label = f"Custom ({cust_pp:.2f}%)"
        else:
            ud_format = st.selectbox("Underdog Format", ["Standard (~54.95%)", "Custom / Discounted Multiplier %"])
            if "Standard" in ud_format:
                platform_hurdle = 0.5495
                taken_price_label = "Standard (54.95%)"
            else:
                cust_ud = st.number_input("Custom Implied % per Leg", min_value=45.0, max_value=70.0, value=53.50, step=0.1)
                platform_hurdle = cust_ud / 100.0
                taken_price_label = f"Custom ({cust_ud:.2f}%)"

    # Confidence Rules (strict caps from Tier 1 / Tier 2 / Tier 3)
    if anchor_tier.startswith("Tier 3"):
        confidence = "Low"
    elif anchor_tier.startswith("Tier 2"):
        confidence = "Medium" if "Missing" not in role_status else "Low"
    else:
        if "Strong" in role_status and not efficiency_driven and abs(sharp_line - platform_line) < 0.01:
            confidence = "High"
        elif "Missing" in role_status:
            confidence = "Medium"
        else:
            confidence = "Medium"

    edge_low = (est_low - platform_hurdle) * 100.0
    opp_low = (1.0 - est_high)
    if est_low > platform_hurdle:
        verdict = "Play"
    elif opp_low > platform_hurdle:
        verdict = "Flip-to-Under Check" if side == "Over" else "Flip-to-Over Check"
    else:
        verdict = "Pass"

    stake_dollars = suggest_stake(verdict, confidence, est_low, platform_hurdle, efficiency_driven)
    ev_dollars = compute_dollar_ev(stake_dollars if stake_dollars > 0 else std_play_amt, est_low, platform_hurdle)

    with g2:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Platform Hurdle", f"{platform_hurdle*100:.2f}%")
        m2.metric("Est. True % Range", f"{est_low*100:.1f}%–{est_high*100:.1f}%")
        m3.metric("Edge (Low End)", f"{edge_low:+.1f}%")
        m4.metric("Confidence", confidence)

        vm1, vm2, vm3 = st.columns(3)
        vm1.metric("Verdict", verdict)
        vm2.metric("Suggested Stake", f"${stake_dollars:.2f}" if stake_dollars > 0 else "$0.00")
        vm3.metric("$ EV (at Low End)", f"${ev_dollars:+.2f}")

    st.caption("Single-leg first rule: never let a parlay or flex entry rescue a losing single pick.")

    biggest_risk_input = st.text_input(
        "Biggest Risk (1 short sentence for output)",
        value=(
            "Efficiency/shooting variance could swing below the typical game."
            if efficiency_driven
            else ("Line mismatch or missing sharp anchor limits reliability." if anchor_tier.startswith("Tier 3") else "Game-script shift or early injury exit could cut volume.")
        ),
    )

    if st.button("➕ Add Pick to Analysis Slate", type="primary", use_container_width=True):
        if not player_name.strip():
            st.error("Please enter a Player Name before adding the pick.")
        else:
            missing_items = []
            if anchor_tier.startswith("Tier 3"):
                missing_items.append("Sharp market anchor (check Pinnacle via Betwatch.io / WagerWise / OddsPortal / The Odds API)")
            if "Missing" in role_status:
                missing_items.append("Role / opportunity floor confirmation")
            if not selected_game and "Enter matchup manually" in selected_game_label:
                missing_items.append("Live game matchup spread/total check")
            if not track_opening:
                missing_items.append("Opening line comparison (optional)")

            st.session_state.picks.append({
                "Date": dt.date.today().isoformat(),
                "Sport": sport,
                "Matchup": selected_game_label if selected_game else "Manual Matchup",
                "Player": player_name.strip(),
                "Prop": f"{side} {platform_line:g} {prop_name}",
                "Side": side,
                "Line": platform_line,
                "Prop Name": prop_name,
                "Platform": platform,
                "Taken Price": taken_price_label,
                "Platform Implied %": platform_hurdle * 100.0,
                "Est Low %": est_low * 100.0,
                "Est High %": est_high * 100.0,
                "Edge %": edge_low,
                "Confidence": confidence,
                "Verdict": verdict,
                "Suggested Stake": stake_dollars,
                "$ EV": ev_dollars,
                "Biggest Risk": biggest_risk_input.strip(),
                "Missing Items": missing_items,
                "Odds Source": odds_source,
                "Mean": proj_mean,
                "SD": sd_val,
                "Skew": skew_type,
            })
            st.success(f"Added **{player_name.strip()} — {side} {platform_line:g} {prop_name}** ({verdict}) to Tab 3!")


# ===========================================================================
# TAB 2: Live Slates & Injuries (ESPN + Sleeper + Open-Meteo + Kalshi)
# ===========================================================================
with tab2:
    st.markdown("### Live Slates, Injuries & Active Rosters")
    slate_sport = st.radio("Choose Sport Feed", ["NFL", "NBA"], horizontal=True, key="slate_sport")

    col_sb, col_inj = st.columns([1.0, 1.35])
    with col_sb:
        st.markdown(f"#### ESPN Live {slate_sport} Scoreboard")
        sb_rows, sb_st = fetch_espn_scoreboard(slate_sport)
        if sb_rows:
            st.dataframe(pd.DataFrame(sb_rows), use_container_width=True, hide_index=True)
        else:
            st.warning(f"Scoreboard status: **{sb_st}**")

    with col_inj:
        st.markdown(f"#### ESPN Live {slate_sport} Injury Report")
        inj_filter = st.text_input("Filter Injuries by Team Name", placeholder="e.g., Bills, Lakers", key="inj_filt")
        inj_rows, inj_st = fetch_espn_injuries(slate_sport, inj_filter)
        if inj_rows:
            st.dataframe(pd.DataFrame(inj_rows), use_container_width=True, hide_index=True)
        else:
            st.warning(f"Injury report status: **{inj_st}**")

    if slate_sport == "NFL":
        st.markdown("#### Sleeper Active NFL Skill-Position Roster (Refreshed Once Daily)")
        sl_filter = st.text_input("Search NFL Player or Team", placeholder="e.g., Gibbs, KC, WR", key="sl_filt")
        if sleeper_players:
            df_sl = pd.DataFrame(sleeper_players)
            if sl_filter.strip():
                q = sl_filter.strip().lower()
                df_sl = df_sl[
                    df_sl["Player"].str.lower().str.contains(q, na=False)
                    | df_sl["Team"].str.lower().str.contains(q, na=False)
                    | df_sl["Position"].str.lower().str.contains(q, na=False)
                ]
            st.dataframe(df_sl.head(150), use_container_width=True, hide_index=True)
        else:
            st.warning("Sleeper NFL roster list is currently **Missing**.")

        st.markdown("#### Quick NFL Stadium Wind Check (Open-Meteo)")
        wind_team = st.selectbox("Select Home Team", sorted([k.title() for k in NFL_STADIUMS.keys()]), key="wind_pick")
        wi, ws = fetch_open_meteo_wind(wind_team)
        if ws == "Loaded":
            if wi["is_dome"]:
                st.success(f"🏟️ **{wi['stadium']}** — Indoor / Dome (0 mph wind impact).")
            else:
                st.info(f"🌬️ **{wi['stadium']}** — Wind: **{wi['wind_mph']:.1f} mph** · Gusts: **{wi['gust_mph']:.1f} mph** · Temp: **{wi['temp_f']:.0f}°F** — {wi['note']}")
        else:
            st.warning("Weather check currently **Missing**.")

    st.markdown("#### Kalshi Live Sports Markets Preview")
    k_search = st.text_input("Filter Kalshi Markets", placeholder="e.g., NFL, NBA, yards, points", key="kalshi_tab_search")
    k_list, k_list_st = fetch_kalshi_markets(k_search, limit=25)
    if k_list:
        st.dataframe(pd.DataFrame(k_list), use_container_width=True, hide_index=True)
    else:
        st.warning(f"Kalshi markets status: **{k_list_st}**")


# ===========================================================================
# TAB 3: 3. Results & SGP Check (Exact 4-Part Output Format)
# ===========================================================================
with tab3:
    st.markdown("### Analysis Output (Exact 4-Part Format)")
    picks: List[Dict[str, Any]] = st.session_state.picks

    if not picks:
        st.info("No picks added yet. Go to **1. Add & Check Pick** to analyze a prop and add it to your slate.")
    else:
        # 1) SUMMARY TABLE
        st.markdown("#### 1) Summary Table")
        summary_rows = []
        for idx, p in enumerate(picks):
            summary_rows.append({
                "#": idx + 1,
                "Player/Prop": f"{p['Player']} — {p['Prop']} ({p['Platform']})",
                "Platform Implied %": f"{p['Platform Implied %']:.2f}%",
                "Estimated True % Range": f"{p['Est Low %']:.1f}%–{p['Est High %']:.1f}%",
                "Edge %": f"{p['Edge %']:+.1f}%",
                "Confidence": p["Confidence"],
                "Verdict": p["Verdict"],
                "Suggested Stake": f"${p['Suggested Stake']:.2f}",
                "$ EV": f"${p['$ EV']:+.2f}",
            })
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        btn_c1, btn_c2, btn_c3 = st.columns([1.2, 1.2, 1.0])
        with btn_c1:
            log_idx = st.selectbox(
                "One-Click Log Pick to CLV Tracker",
                options=list(range(len(picks))),
                format_func=lambda i: f"#{i+1}: {picks[i]['Player']} — {picks[i]['Prop']}",
            )
        with btn_c2:
            if st.button("📝 Log Selected Pick to Tab 4", use_container_width=True):
                pk = picks[log_idx]
                new_row = pd.DataFrame([{
                    "Date": pk["Date"],
                    "Sport": pk["Sport"],
                    "Player": pk["Player"],
                    "Prop": pk["Prop"],
                    "Platform": pk["Platform"],
                    "Side": pk["Side"],
                    "Line": pk["Line"],
                    "Taken Odds / Price": pk["Taken Price"],
                    "Taken Implied %": round(pk["Platform Implied %"], 2),
                    "Pinnacle Close Odds": None,
                    "CLV %": None,
                    "Confidence": pk["Confidence"],
                    "Stake ($)": pk["Suggested Stake"],
                    "Outcome": "Pending",
                    "Profit/Loss ($)": 0.0,
                    "Notes": pk["Odds Source"],
                }])
                st.session_state.bet_log = pd.concat([st.session_state.bet_log, new_row], ignore_index=True)
                st.success(f"Logged **{pk['Player']} — {pk['Prop']}** to **4. Post-Bet CLV Log**!")
        with btn_c3:
            if st.button("🗑️ Clear Current Slate", use_container_width=True):
                st.session_state.picks = []
                st.rerun()

        # Quick Alt-Line Ladder for selected pick
        with st.expander("🪜 View Alternate-Line Ladder for Selected Pick", expanded=False):
            pk_sel = picks[log_idx]
            lad = build_alt_line_ladder(pk_sel["Line"], pk_sel["Mean"], pk_sel["SD"], pk_sel["Skew"], pk_sel["Sport"], pk_sel["Prop Name"])
            if not lad.empty:
                st.caption(f"**{pk_sel['Player']} — {pk_sel['Prop']}** · Mean {pk_sel['Mean']:.1f} · SD {pk_sel['SD']:.1f} · {pk_sel['Skew']}")
                st.dataframe(lad, use_container_width=True, hide_index=True)

        # 2) STEP 6: SAME-GAME PARLAY & MULTI-LEG CHECK
        st.markdown("---")
        st.markdown("#### 2) Step 6 — Same-Game Parlay & Multi-Leg Check")
        has_single_only = all(p["Platform"] == "Kalshi" for p in picks) or len(picks) < 2
        if has_single_only:
            st.info("Skipped for single-leg plays (Kalshi / straight single bets). Add 2+ PrizePicks or Underdog legs below to run a correlation check.")
        else:
            st.caption("**No Filler Leans rule:** Never tack on a weak leg just to reach a 3-leg or 5-leg card.")
            tpl_choice = st.selectbox("Correlation Template", list(SGP_TEMPLATES.keys()))
            tpl = SGP_TEMPLATES[tpl_choice]
            if tpl["hint"]:
                st.caption(tpl["hint"])
            game_script = st.text_input("1-Sentence Game Script", value=tpl["script"], placeholder="Describe how this game flows in one sentence...")

            hurts_count = 0
            for i, p in enumerate(picks):
                sc1, sc2, sc3 = st.columns([1.6, 0.9, 2.2])
                sc1.markdown(f"**#{i+1} {p['Player']}** — {p['Prop']}")
                label = sc2.selectbox("Fit", ["Adds", "Neutral", "Hurts"], key=f"sgp_lbl_{i}")
                sc3.text_input("1-Sentence Reason", placeholder="Why does this leg fit or clash with the script?", key=f"sgp_rsn_{i}")
                if label == "Hurts":
                    hurts_count += 1

            if hurts_count >= 2:
                st.error(f"⚠️ **Correlation Warning:** **{hurts_count} legs Hurt** each other in this game script. Break them apart or drop the weakest leg.")

        # Multi-Leg / 5-Leg Combination Calculator
        with st.expander("🧮 Multi-Leg / 5-Leg Combination Calculator", expanded=(len(picks) >= 2)):
            calc_picks = picks[:5]
            indep_hit = 1.0
            for p in calc_picks:
                indep_hit *= (p["Est Low %"] / 100.0)
            plat_break_even_leg = st.number_input("Platform Single-Leg Break-Even %", min_value=45.0, max_value=65.0, value=54.34, step=0.05)
            payout_breakeven = (plat_break_even_leg / 100.0) ** len(calc_picks)
            cm1, cm2, cm3 = st.columns(3)
            cm1.metric("Legs Included", f"{len(calc_picks)} leg(s)")
            cm2.metric("Naive Independent Hit %", f"{indep_hit*100:.2f}%")
            cm3.metric("Payout Break-Even %", f"{payout_breakeven*100:.2f}%")
            st.warning(
                "Note: Multiplying single-leg low-end % treats legs as independent. "
                "On same-game parlays, **DFS apps and sportsbooks trim payouts for correlated legs** — always verify the actual offered payout multiplier before playing."
            )

        # 3) MISSING DATA CHECKLIST + 3 SHORT QUESTIONS
        st.markdown("---")
        st.markdown("#### 3) Missing Data Checklist & 3 Short Questions")
        all_missing: List[str] = []
        for p in picks:
            for m in p.get("Missing Items", []):
                tag = f"{p['Player']}: {m}"
                if tag not in all_missing:
                    all_missing.append(tag)
        if all_missing:
            for item in all_missing:
                st.markdown(f"- [ ] {item}")
        else:
            st.success("All core checklist items are filled in for this slate.")

        st.markdown("**3 Short Questions Before Placing Any Play:**")
        st.markdown(
            "1. Do the exact lines and two-way odds match **Pinnacle** (check **Betwatch.io**, **WagerWise**, **PropCruncher**, **OddsPortal**, **SportsGameOdds**, or **The Odds API**)?\n"
            "2. Is there any late **injury, starter swap, or minutes-limit** news that could break this player's role floor?\n"
            "3. Does your stake fit inside your **Daily Cap** and automatically step down if confidence is Medium/Low or efficiency-driven?"
        )

        # 4) BIGGEST RISK (1 sentence per pick)
        st.markdown("---")
        st.markdown("#### 4) Biggest Risk (1 Sentence per Pick)")
        for p in picks:
            st.markdown(f"- **{p['Player']} ({p['Prop']}):** {p['Biggest Risk']}")


# ===========================================================================
# TAB 4: 4. Post-Bet CLV & Calibration Log
# ===========================================================================
with tab4:
    st.markdown("### Post-Bet Closing Line & Calibration Log")
    st.caption(
        "Zero extra setup: log plays here, fill in Pinnacle closing odds and results, and use "
        "**Download Log (CSV)** / **Upload Saved Log (CSV)** to back up your history anytime."
    )

    up_col, dl_col = st.columns(2)
    with up_col:
        uploaded_csv = st.file_uploader("Upload Saved Log (CSV)", type=["csv"], key="csv_upload")
        if uploaded_csv is not None:
            try:
                loaded_df = pd.read_csv(uploaded_csv)
                for c in DEFAULT_LOG_COLUMNS:
                    if c not in loaded_df.columns:
                        loaded_df[c] = None
                st.session_state.bet_log = loaded_df[DEFAULT_LOG_COLUMNS]
                st.success(f"Loaded {len(loaded_df)} saved bet(s) from CSV.")
            except Exception:
                st.error("Could not read that CSV file. Make sure it was downloaded from this app.")

    # Quick manual add form
    with st.expander("➕ Add a Manual Bet Entry", expanded=False):
        mf1, mf2, mf3, mf4 = st.columns(4)
        m_player = mf1.text_input("Player", key="log_m_player")
        m_prop = mf2.text_input("Prop (e.g., Over 25.5 Points)", key="log_m_prop")
        m_plat = mf3.selectbox("Platform", ["Kalshi", "PrizePicks", "Underdog Fantasy"], key="log_m_plat")
        m_conf = mf4.selectbox("Confidence", ["High", "Medium", "Low"], key="log_m_conf")
        mg1, mg2, mg3, mg4 = st.columns(4)
        m_taken_imp = mg1.number_input("Taken Implied %", min_value=1.0, max_value=99.0, value=54.34, step=0.1, key="log_m_imp")
        m_close_odds = mg2.number_input("Pinnacle Close Odds (optional)", value=-115, step=5, key="log_m_close")
        m_stake = mg3.number_input("Stake ($)", min_value=0.0, value=0.50, step=0.25, format="%.2f", key="log_m_stake")
        m_outcome = mg4.selectbox("Outcome", ["Pending", "Win", "Loss", "Push"], key="log_m_out")
        if st.button("Save Manual Entry to Log"):
            close_imp = american_to_implied(m_close_odds)
            clv_val = round(((close_imp * 100.0) - m_taken_imp), 2) if close_imp is not None else None
            pl_val = 0.0
            if m_outcome == "Win" and m_taken_imp > 0:
                pl_val = round(m_stake * ((100.0 / m_taken_imp) - 1.0), 2)
            elif m_outcome == "Loss":
                pl_val = -round(m_stake, 2)
            row = pd.DataFrame([{
                "Date": dt.date.today().isoformat(),
                "Sport": "NBA",
                "Player": m_player or "Unknown",
                "Prop": m_prop or "—",
                "Platform": m_plat,
                "Side": "Over",
                "Line": 0.0,
                "Taken Odds / Price": f"{m_taken_imp:.2f}%",
                "Taken Implied %": m_taken_imp,
                "Pinnacle Close Odds": m_close_odds,
                "CLV %": clv_val,
                "Confidence": m_conf,
                "Stake ($)": m_stake,
                "Outcome": m_outcome,
                "Profit/Loss ($)": pl_val,
                "Notes": "Manual entry",
            }])
            st.session_state.bet_log = pd.concat([st.session_state.bet_log, row], ignore_index=True)
            st.success("Saved to log!")

    log_df: pd.DataFrame = st.session_state.bet_log
    if not log_df.empty:
        # Editable grid for updating Pinnacle closing odds and outcomes
        edited_df = st.data_editor(
            log_df,
            use_container_width=True,
            num_rows="dynamic",
            column_config={
                "Outcome": st.column_config.SelectboxColumn("Outcome", options=["Pending", "Win", "Loss", "Push"]),
                "Confidence": st.column_config.SelectboxColumn("Confidence", options=["High", "Medium", "Low"]),
            },
            key="log_editor",
        )
        # Recompute CLV % & P/L ($) cleanly from edits
        recalc = edited_df.copy()
        clv_list = []
        pl_list = []
        for _, r in recalc.iterrows():
            taken_p = pd.to_numeric(r.get("Taken Implied %"), errors="coerce")
            close_o = pd.to_numeric(r.get("Pinnacle Close Odds"), errors="coerce")
            stk = pd.to_numeric(r.get("Stake ($)"), errors="coerce")
            stk = 0.0 if pd.isna(stk) else float(stk)
            outc = str(r.get("Outcome", "Pending"))
            close_p = american_to_implied(float(close_o)) if not pd.isna(close_o) and close_o != 0 else None
            if close_p is not None and not pd.isna(taken_p):
                clv_list.append(round((close_p * 100.0) - float(taken_p), 2))
            else:
                clv_list.append(None)

            if outc == "Win" and not pd.isna(taken_p) and float(taken_p) > 0:
                pl_list.append(round(stk * ((100.0 / float(taken_p)) - 1.0), 2))
            elif outc == "Loss":
                pl_list.append(-round(stk, 2))
            else:
                pl_list.append(0.0)
        recalc["CLV %"] = clv_list
        recalc["Profit/Loss ($)"] = pl_list
        st.session_state.bet_log = recalc

        # Summary & Calibration Metrics
        wins = int((recalc["Outcome"] == "Win").sum())
        losses = int((recalc["Outcome"] == "Loss").sum())
        pushes = int((recalc["Outcome"] == "Push").sum())
        total_pl = float(pd.to_numeric(recalc["Profit/Loss ($)"], errors="coerce").fillna(0.0).sum())
        avg_clv = pd.to_numeric(recalc["CLV %"], errors="coerce").dropna()
        avg_clv_str = f"{avg_clv.mean():+.2f}%" if not avg_clv.empty else "—"

        lm1, lm2, lm3, lm4 = st.columns(4)
        lm1.metric("Total Logged Bets", len(recalc))
        lm2.metric("Record (W-L-P)", f"{wins}-{losses}-{pushes}")
        lm3.metric("Total Profit / Loss", f"${total_pl:+.2f}")
        lm4.metric("Average CLV %", avg_clv_str)

        st.markdown("#### Confidence Calibration (Low / Medium / High)")
        cal_rows = []
        for conf in ["High", "Medium", "Low"]:
            sub = recalc[recalc["Confidence"] == conf]
            settled = sub[sub["Outcome"].isin(["Win", "Loss"])]
            win_rate = f"{(settled['Outcome'] == 'Win').mean() * 100:.1f}%" if not settled.empty else "—"
            c_clv = pd.to_numeric(sub["CLV %"], errors="coerce").dropna()
            c_clv_str = f"{c_clv.mean():+.2f}%" if not c_clv.empty else "—"
            cal_rows.append({
                "Confidence": conf,
                "Total Picks": len(sub),
                "Settled (W/L)": len(settled),
                "Actual Win %": win_rate,
                "Avg CLV %": c_clv_str,
            })
        st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True)

        csv_bytes = recalc.to_csv(index=False).encode("utf-8")
        with dl_col:
            st.download_button(
                "⬇️ Download Log (CSV)",
                data=csv_bytes,
                file_name=f"prop_analyst_clv_log_{dt.date.today().isoformat()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    else:
        st.info("No bets logged yet. Log a pick from **3. Results & SGP Check** or upload a saved CSV log above.")