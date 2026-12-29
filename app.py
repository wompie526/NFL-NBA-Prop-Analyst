"""NFL & NBA Player Prop Analyst — Version 2.1

A sleek, mobile-friendly dark sports-betting & DFS research app for checking
NFL and NBA player props on Kalshi, PrizePicks, and Underdog Fantasy.

Version 2.1 keeps 100% of the v2.0 math, 6 live feeds, Circles Off helper,
bankroll rules ($20 bankroll / $0.50 standard / $1.00 strong / $2.50 daily cap),
alternate-line ladder, SGP & 5-leg calculator, and CSV bet log backup — wrapped
in a tight, sportsbook-style Bet Slip flow.
"""

from __future__ import annotations

import datetime as dt
import html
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
# App Setup & Sleek Dark Sportsbook Styling
# ---------------------------------------------------------------------------
APP_VERSION = "Version 2.1"

st.set_page_config(
    page_title=f"Prop Analyst — {APP_VERSION}",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    /* Obsidian dark sportsbook canvas */
    .stApp, [data-testid="stAppViewContainer"] {
        background-color: #0b0f14 !important;
        color: #e5e7eb !important;
    }
    [data-testid="stHeader"] { background: rgba(11, 15, 20, 0.85) !important; }
    .block-container {
        padding-top: 0.75rem !important;
        padding-bottom: 2.2rem !important;
        max-width: 900px !important;
    }

    /* Hide extra visual clutter & tighten vertical rhythm */
    div[data-testid="stVerticalBlock"] { gap: 0.55rem !important; }
    hr { border-color: #242f3d !important; margin: 0.6rem 0 !important; }

    /* Elevated slate cards */
    .sb-card {
        background: #131922;
        border: 1px solid #242f3d;
        border-radius: 14px;
        padding: 0.85rem 0.95rem;
        margin-bottom: 0.5rem;
    }
    .sb-hero {
        background: linear-gradient(180deg, #161f2b 0%, #111822 100%);
        border: 1px solid #2a3749;
        border-radius: 14px;
        padding: 0.9rem 1rem;
        margin: 0.35rem 0 0.55rem 0;
    }
    .sb-topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.6rem;
        padding: 0.35rem 0 0.15rem 0;
    }
    .sb-brand {
        font-size: 1.28rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #f8fafc;
        line-height: 1.1;
    }
    .sb-sub {
        font-size: 0.72rem;
        color: #94a3b8;
        font-weight: 500;
        margin-left: 0.35rem;
    }

    /* Status & verdict pills */
    .pill {
        display: inline-flex;
        align-items: center;
        gap: 0.3rem;
        padding: 0.22rem 0.62rem;
        border-radius: 999px;
        font-size: 0.73rem;
        font-weight: 800;
        letter-spacing: 0.03em;
        text-transform: uppercase;
        white-space: nowrap;
    }
    .pill-live { background: rgba(16, 185, 129, 0.16); color: #34d399; border: 1px solid rgba(16, 185, 129, 0.45); }
    .pill-play { background: #10b981; color: #052e16; border: 1px solid #34d399; }
    .pill-pass { background: rgba(100, 116, 139, 0.22); color: #cbd5e1; border: 1px solid #475569; }
    .pill-flip { background: rgba(245, 158, 11, 0.18); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.55); }
    .pill-blue { background: rgba(59, 130, 246, 0.16); color: #60a5fa; border: 1px solid rgba(59, 130, 246, 0.4); }
    .pill-amber { background: rgba(245, 158, 11, 0.16); color: #fbbf24; border: 1px solid rgba(245, 158, 11, 0.45); }
    .pill-red { background: rgba(239, 68, 68, 0.16); color: #f87171; border: 1px solid rgba(239, 68, 68, 0.45); }

    /* Hero 2x3 compact mini-stat grid (phone-friendly) */
    .sb-hero-head {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.45rem;
        margin-bottom: 0.65rem;
    }
    .sb-hero-title {
        font-size: 0.96rem;
        font-weight: 700;
        color: #f1f5f9;
    }
    .sb-grid-3 {
        display: grid;
        grid-template-columns: repeat(3, minmax(0, 1fr));
        gap: 0.45rem;
    }
    .sb-grid-2 {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.45rem;
    }
    .sb-stat {
        background: #0d131b;
        border: 1px solid #202a36;
        border-radius: 10px;
        padding: 0.48rem 0.6rem;
    }
    .sb-stat-lbl {
        font-size: 0.66rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
        color: #94a3b8;
        margin-bottom: 0.12rem;
    }
    .sb-stat-val {
        font-size: 0.96rem;
        font-weight: 800;
        color: #f8fafc;
        line-height: 1.2;
    }
    .val-green { color: #34d399 !important; }
    .val-amber { color: #fbbf24 !important; }
    .val-slate { color: #cbd5e1 !important; }
    .val-blue { color: #60a5fa !important; }
    .val-red { color: #f87171 !important; }

    .sb-risk-line {
        margin-top: 0.58rem;
        padding-top: 0.48rem;
        border-top: 1px solid #202a36;
        font-size: 0.78rem;
        color: #cbd5e1;
        line-height: 1.35;
    }
    .sb-kalshi-chip {
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.4rem;
        background: #101824;
        border: 1px solid #243244;
        border-radius: 10px;
        padding: 0.45rem 0.7rem;
        font-size: 0.78rem;
        color: #cbd5e1;
    }
    .sb-feed-grid {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 0.4rem;
    }
    .sb-feed-row {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 0.4rem;
        background: #0d131b;
        border: 1px solid #202a36;
        border-radius: 10px;
        padding: 0.42rem 0.62rem;
        font-size: 0.76rem;
        color: #e2e8f0;
    }
    .sb-muted { font-size: 0.76rem; color: #94a3b8; }

    /* Styled Streamlit tabs & expanders */
    .stTabs [data-baseweb="tab-list"] {
        gap: 0.35rem;
        background: #131922;
        padding: 0.3rem;
        border-radius: 12px;
        border: 1px solid #242f3d;
    }
    .stTabs [data-baseweb="tab"] {
        flex: 1 1 0;
        justify-content: center;
        background: transparent;
        color: #94a3b8;
        border-radius: 9px;
        font-weight: 700;
        font-size: 0.84rem;
        padding: 0.42rem 0.4rem;
        border: none;
    }
    .stTabs [aria-selected="true"] {
        background: #1f2a38 !important;
        color: #f8fafc !important;
    }
    .stTabs [data-baseweb="tab-highlight"] { display: none !important; }

    div[data-testid="stExpander"] {
        background: #131922 !important;
        border: 1px solid #242f3d !important;
        border-radius: 12px !important;
        overflow: hidden;
    }
    div[data-testid="stExpander"] summary {
        font-size: 0.86rem !important;
        font-weight: 700 !important;
        color: #e2e8f0 !important;
        padding: 0.52rem 0.8rem !important;
    }

    /* Compact buttons */
    .stButton > button {
        border-radius: 10px !important;
        font-weight: 700 !important;
        border: 1px solid #2a3749 !important;
        padding: 0.45rem 0.8rem !important;
    }
    .stButton > button[kind="primary"] {
        background: #10b981 !important;
        color: #052e16 !important;
        border-color: #34d399 !important;
    }
    .stButton > button[kind="primary"]:hover {
        background: #34d399 !important;
        color: #052e16 !important;
    }

    /* Tight inputs */
    label, .stMarkdown p { font-size: 0.86rem; }
    div[data-baseweb="input"] > div, div[data-baseweb="select"] > div {
        background-color: #0d131b !important;
        border-color: #263241 !important;
        border-radius: 9px !important;
        color: #f8fafc !important;
    }

    @media (max-width: 600px) {
        .sb-grid-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 0.32rem; }
        .sb-stat { padding: 0.42rem 0.45rem; }
        .sb-stat-val { font-size: 0.86rem; }
        .sb-stat-lbl { font-size: 0.60rem; }
        .sb-feed-grid { grid-template-columns: 1fr; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Reference Constants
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

# Full 32-team NFL Stadium Lookup: Home team -> (Stadium, lat, lon, is_dome)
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
    "Carries": "player_rush_attempts",
    "Rushing Yards": "player_rush_yds",
    "Receptions": "player_receptions",
    "Receiving Yards": "player_reception_yds",
    "Anytime TD": "player_anytime_td",
}

NBA_MARKETS = {
    "Points": "player_points",
    "Rebounds": "player_rebounds",
    "Assists": "player_assists",
    "PRA (Pts+Reb+Ast)": "player_points_rebounds_assists",
    "3-Pointers Made": "player_threes",
    "Steals": "player_steals",
    "Blocks": "player_blocks",
}

VOLATILITY_PRESETS: Dict[str, Dict[str, Any]] = {
    "NFL Pass Attempts (0.25×, Symmetric)": {"mult": 0.25, "skew": "Symmetric", "note": "High-volume, steady bell curve."},
    "NFL Passing Yards (0.30×, Symmetric)": {"mult": 0.30, "skew": "Symmetric", "note": "Smooth bell curve for starting QBs."},
    "NFL Carries (0.39×, Symmetric)": {"mult": 0.39, "skew": "Symmetric", "note": "Moderate game-script swing."},
    "NFL Rushing Yards — Standard (0.56×, Right-Skewed)": {"mult": 0.56, "skew": "Right-Skewed", "note": "Big runs pull average above typical game."},
    "NFL Rushing Yards — Workhorse 80+ (0.42×, Right-Skewed)": {"mult": 0.42, "skew": "Right-Skewed", "note": "Steady volume lowers swings, still skewed."},
    "NFL Rushing Yards — Committee <60 (0.63×, Right-Skewed)": {"mult": 0.63, "skew": "Right-Skewed", "note": "Boom-or-bust; typical game sits below average."},
    "NFL Receiving Yards (0.64×, Right-Skewed)": {"mult": 0.64, "skew": "Right-Skewed", "note": "Deep catches pull average above typical game."},
    "NBA Points (0.32×, Symmetric)": {"mult": 0.32, "skew": "Symmetric", "note": "Around 20 pts, only ~half land within ±5 and ~1 in 6 miss by 10+."},
    "NBA Rebounds (0.38×, Symmetric)": {"mult": 0.38, "skew": "Symmetric", "note": "Tracks minutes and shot volume closely."},
    "NBA Assists (0.42×, Symmetric)": {"mult": 0.42, "skew": "Symmetric", "note": "Depends on teammates converting passes."},
    "Custom Spread": {"mult": 0.35, "skew": "Symmetric", "note": "Set your own typical swing."},
}

SGP_TEMPLATES = {
    "Custom (Write Your Own Script)": {"script": "", "hint": "Write one clear sentence describing how the game plays out."},
    "NFL: Leading RB + Trailing QB/WR1": {
        "script": "If Team A builds an early lead, Team A's lead RB gets extra carries while Team B's QB and WR1 throw more to catch up.",
        "hint": "Leading RB rush volume + opposing QB/WR1 passing volume tend to help each other.",
    },
    "NBA: PG Assists + Roll-Man Points/Rebounds": {
        "script": "Heavy pick-and-roll action lets the point guard rack up assists directly on the big man's rim finishes while rebounds stay steady.",
        "hint": "Check if the big man is mainly a finisher (Adds) or a shot-creator competing for touches (Neutral/Hurts).",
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
# Pure-Math Helpers (Zero Extra Dependencies)
# ---------------------------------------------------------------------------
def american_to_implied(odds: Optional[float]) -> Optional[float]:
    if odds is None or odds == 0 or (-100 < odds < 100):
        return None
    if odds < 0:
        return abs(odds) / (abs(odds) + 100.0)
    return 100.0 / (odds + 100.0)


def prob_to_american(prob: float) -> str:
    p = min(max(prob, 0.005), 0.995)
    if p >= 0.5:
        return f"{int(-round((p / (1.0 - p)) * 100.0))}"
    return f"+{int(round(((1.0 - p) / p) * 100.0))}"


def power_devig(odds_over: Optional[float], odds_under: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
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
        if (p1 ** mid) + (p2 ** mid) > 1.0:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    return p1 ** k, p2 ** k


def normal_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def distribution_probs(mean_val: float, sd_val: float, line: float, skew_type: str) -> Tuple[float, float, float]:
    if mean_val <= 0 or sd_val <= 0:
        return 0.5, 0.5, max(mean_val, 0.0)
    if "Right-Skewed" in skew_type:
        sigma_ln = math.sqrt(math.log(1.0 + (sd_val / mean_val) ** 2))
        mu_ln = math.log(mean_val) - 0.5 * (sigma_ln ** 2)
        median_val = math.exp(mu_ln)
        if line <= 0:
            return 0.995, 0.005, median_val
        under_p = normal_cdf((math.log(line) - mu_ln) / sigma_ln)
        over_p = 1.0 - under_p
        return min(max(over_p, 0.005), 0.995), min(max(under_p, 0.005), 0.995), median_val
    under_p = normal_cdf((line - mean_val) / sd_val)
    over_p = 1.0 - under_p
    return min(max(over_p, 0.005), 0.995), min(max(under_p, 0.005), 0.995), mean_val


def kalshi_taker_fee(price_prob: float) -> float:
    p = min(max(price_prob, 0.01), 0.99)
    return 0.07 * p * (1.0 - p)


def compute_dollar_ev(stake: float, win_prob: float, implied_hurdle: float) -> float:
    if stake <= 0 or implied_hurdle <= 0 or implied_hurdle >= 1.0:
        return 0.0
    profit_if_win = stake * ((1.0 / implied_hurdle) - 1.0)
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
# Secret Key Rotation Helpers (Streamlit Secrets)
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
    key_in_header: Optional[str] = None,
) -> Tuple[Optional[Any], str]:
    if not keys:
        return None, "Missing"
    saw_limit = False
    for k in keys:
        params = dict(params_base)
        headers: Dict[str, str] = {}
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
# Live Data Pullers (Cached & Clean Fallbacks)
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
                pretty_time = t.strftime("%b %d · %I:%M%p UTC")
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
                side_name = out.get("name", "")
                point = out.get("point")
                price = out.get("price")
                if not player or point is None or price is None:
                    continue
                rk = (player, bk_title, float(point))
                entry = by_player_book.setdefault(
                    rk,
                    {"player": player, "book": bk_title, "line": float(point), "over": None, "under": None},
                )
                if side_name.lower() == "over":
                    entry["over"] = float(price)
                elif side_name.lower() == "under":
                    entry["under"] = float(price)
    return sorted(by_player_book.values(), key=lambda r: (r["player"], r["book"], r["line"])), "Loaded"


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
    data, status = request_with_key_rotation(url, params, keys, key_param_name="apiKey", key_in_header="X-Api-Key", timeout=14)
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
                "PrizePicks": pp.get("overUnder") if isinstance(pp, dict) else "—",
                "Underdog": ud.get("overUnder") if isinstance(ud, dict) else "—",
            })
            if len(results) >= 30:
                break
        if len(results) >= 30:
            break
    return results, "Loaded"


def _normalize_kalshi_price(raw_val: Any) -> Optional[float]:
    if raw_val is None:
        return None
    try:
        v = float(raw_val)
    except Exception:
        return None
    if v > 1.0:
        v = v / 100.0
    if 0.0 < v < 1.0:
        return round(v, 2)
    return None


@st.cache_data(ttl=180, show_spinner=False)
def fetch_kalshi_markets(
    search_terms: Tuple[str, ...] = (),
    require_match: bool = False,
    limit: int = 20,
) -> Tuple[List[Dict[str, Any]], str]:
    """Pulls clean single-market Kalshi sports contracts — strips noisy KXMVE combo tickers."""
    url = "https://api.elections.kalshi.com/trade-api/v2/markets"
    params = {"status": "open", "limit": 200}
    try:
        resp = requests.get(url, params=params, timeout=12)
        if resp.status_code != 200:
            return [], "Missing"
        raw = resp.json()
        markets = raw.get("markets", []) if isinstance(raw, dict) else []
        terms = [t.strip().lower() for t in search_terms if t and len(t.strip()) >= 3]
        out: List[Dict[str, Any]] = []
        for m in markets:
            ticker = str(m.get("ticker", "")).strip()
            tk_up = ticker.upper()
            # Filter out noisy combo / cross-category tickers
            if tk_up.startswith("KXMVE") or "CROSSCATEGORY" in tk_up or "MULTIGAME" in tk_up:
                continue

            yes_ask = _normalize_kalshi_price(m.get("yes_ask"))
            no_ask = _normalize_kalshi_price(m.get("no_ask"))
            vol = 0
            try:
                vol = int(m.get("volume", 0) or 0)
            except Exception:
                vol = 0

            # Require at least one valid price OR positive volume
            if yes_ask is None and no_ask is None and vol <= 0:
                continue

            title = str(m.get("title", "")).strip()
            subtitle = str(m.get("subtitle", "")).strip()
            blob = f"{title} {subtitle} {ticker}".lower()

            if terms:
                if not any(t in blob for t in terms):
                    continue
            elif require_match:
                continue
            else:
                if not any(k in blob for k in ("nfl", "nba", "yards", "points", "touchdown", "rebound", "assist", "threes")):
                    continue

            out.append({
                "Market": title if title else ticker,
                "Yes Ask": yes_ask,
                "No Ask": no_ask,
                "Volume": vol,
                "Ticker": ticker,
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
            "note": "Indoor / Dome — zero wind impact.",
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
        note = "High wind (15+ mph) — watch passing/kicking props." if wind >= 15 else "Calm/manageable wind (<15 mph)."
        return {"stadium": stadium, "is_dome": False, "wind_mph": wind, "gust_mph": gust, "temp_f": temp, "note": note}, "Loaded"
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
                "Away": away_t.get("score", "—"),
                "Home": home_t.get("score", "—"),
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
                    "Pos": athlete.get("position", {}).get("abbreviation", ""),
                    "Status": status,
                    "Update": detail[:110],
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
        for _, info in raw.items():
            if not isinstance(info, dict) or not info.get("active"):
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
                "Pos": pos,
                "Status": info.get("injury_status") or info.get("status") or "Active",
                "Depth": info.get("depth_chart_order") or "—",
            })
        players.sort(key=lambda r: (r["Team"], r["Pos"], r["Player"]))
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
if "last_pull_props" not in st.session_state:
    st.session_state.last_pull_props = []
if "last_pull_dfs" not in st.session_state:
    st.session_state.last_pull_dfs = []
if "last_pull_kalshi" not in st.session_state:
    st.session_state.last_pull_kalshi = []
if "last_pull_done" not in st.session_state:
    st.session_state.last_pull_done = False

# Bankroll state defaults (tailored: $20 / $0.50 std / $1.00 strong / $2.50 cap)
if "br_total" not in st.session_state:
    st.session_state.br_total = 20.00
if "br_mode" not in st.session_state:
    st.session_state.br_mode = "Tiered Dollar Sizing ($0.50 / $1.00)"
if "br_std" not in st.session_state:
    st.session_state.br_std = 0.50
if "br_strong" not in st.session_state:
    st.session_state.br_strong = 1.00
if "br_cap" not in st.session_state:
    st.session_state.br_cap = 2.50
if "br_kelly" not in st.session_state:
    st.session_state.br_kelly = 0.25


# ---------------------------------------------------------------------------
# UI Helpers
# ---------------------------------------------------------------------------
def status_pill_html(label: str) -> str:
    low = label.lower()
    if "loaded" in low or "ready" in low or "live" in low:
        cls = "pill-live"
    elif "limit" in low:
        cls = "pill-red"
    else:
        cls = "pill-amber"
    return f'<span class="pill {cls}">{html.escape(label)}</span>'


def verdict_pill_html(verdict: str) -> str:
    v = verdict.upper()
    if v == "PLAY":
        return '<span class="pill pill-play">● PLAY</span>'
    if "FLIP" in v:
        return f'<span class="pill pill-flip">⇄ {html.escape(v)}</span>'
    return '<span class="pill pill-pass">PASS</span>'


def check_key_group_status(key_names: List[str]) -> str:
    keys = get_secret_keys(key_names)
    if not keys:
        return "Missing"
    return f"Ready ({len(keys)}/{len(key_names)})"


def build_alt_line_ladder(main_line: float, mean_val: float, sd_val: float, skew_type: str, sport: str, prop_name: str) -> pd.DataFrame:
    if main_line <= 0:
        return pd.DataFrame()
    low_name = prop_name.lower()
    if any(k in low_name for k in ("yard", "pts", "point", "passing", "rushing", "receiving", "pra")):
        step = 10.0 if ("yard" in low_name and sport == "NFL") else (5.0 if "yard" in low_name else 2.5)
    elif any(k in low_name for k in ("attempt", "carr")):
        step = 2.5
    else:
        step = 1.0

    rows = []
    for off in (-3, -2, -1, 0, 1, 2, 3):
        alt_line = round(main_line + (off * step), 1)
        if alt_line <= 0:
            continue
        ov_p, un_p, _ = distribution_probs(mean_val, sd_val, alt_line, skew_type)
        rows.append({
            "Line": f"{alt_line:g}" + (" ★" if off == 0 else ""),
            "Over %": f"{ov_p * 100:.1f}%",
            "Fair Over": prob_to_american(ov_p),
            "Under %": f"{un_p * 100:.1f}%",
            "Fair Under": prob_to_american(un_p),
        })
    return pd.DataFrame(rows)


def suggest_stake(
    verdict: str,
    confidence: str,
    low_prob: float,
    implied_hurdle: float,
    efficiency_driven: bool,
) -> float:
    if verdict != "Play":
        return 0.0
    if st.session_state.br_mode.startswith("Tiered"):
        base = st.session_state.br_strong if confidence == "High" else st.session_state.br_std
        if confidence == "Low":
            base = min(base, round(st.session_state.br_std * 0.5, 2))
        if efficiency_driven:
            base = round(base * 0.5, 2)
        return max(round(base, 2), 0.25) if base > 0 else 0.0
    b = (1.0 / implied_hurdle) - 1.0 if implied_hurdle > 0 else 0.0
    q = 1.0 - low_prob
    raw_k = ((b * low_prob) - q) / b if b > 0 else 0.0
    if raw_k <= 0:
        return 0.0
    stake = st.session_state.br_total * raw_k * st.session_state.br_kelly
    if confidence == "Medium":
        stake *= 0.75
    elif confidence == "Low":
        stake *= 0.40
    if efficiency_driven:
        stake *= 0.50
    return round(min(stake, st.session_state.br_strong), 2)


# ---------------------------------------------------------------------------
# Compact Single-Row Header + Collapsed Feed Pill Drawer
# ---------------------------------------------------------------------------
_, odds_st = fetch_odds_games("NFL")
if odds_st == "Missing" and get_secret_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"]):
    odds_st = check_key_group_status(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
sgo_st = check_key_group_status(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2"])
_, kalshi_st = fetch_kalshi_markets((), require_match=False, limit=3)
_, weather_st = fetch_open_meteo_wind("Buffalo Bills")
_, espn_st = fetch_espn_scoreboard("NFL")
sleeper_players, sleeper_st = fetch_sleeper_nfl_players()
logs_st = "Ready" if (nfl_reader is not None or nba_gamelog is not None) else "Missing"

feed_statuses = [odds_st, sgo_st, kalshi_st, weather_st, espn_st, sleeper_st]
live_count = sum(1 for s in feed_statuses if ("loaded" in s.lower() or "ready" in s.lower()))
header_pill_cls = "pill-live" if live_count == 6 else ("pill-amber" if live_count >= 3 else "pill-red")

st.markdown(
    f"""
    <div class="sb-topbar">
        <div>
            <span class="sb-brand">Prop Analyst</span>
            <span class="sb-sub">{APP_VERSION}</span>
        </div>
        <span class="pill {header_pill_cls}">● {live_count}/6 Feeds Live</span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander(f"Live Data Feeds ({live_count}/6 Live) — tap to view feed details", expanded=False):
    st.markdown(
        f"""
        <div class="sb-feed-grid">
            <div class="sb-feed-row"><span>The Odds API (Sharp Lines)</span>{status_pill_html(odds_st)}</div>
            <div class="sb-feed-row"><span>SportsGameOdds (DFS Lines)</span>{status_pill_html(sgo_st)}</div>
            <div class="sb-feed-row"><span>Kalshi Markets (No Key)</span>{status_pill_html(kalshi_st)}</div>
            <div class="sb-feed-row"><span>Open-Meteo Wind (No Key)</span>{status_pill_html(weather_st)}</div>
            <div class="sb-feed-row"><span>ESPN Scores &amp; Injuries</span>{status_pill_html(espn_st)}</div>
            <div class="sb-feed-row"><span>Sleeper NFL Roster (Daily)</span>{status_pill_html(sleeper_st)}</div>
        </div>
        <div class="sb-muted" style="margin-top:0.45rem;">Free player game logs (last 10 games, exits &lt;8 min excluded): <strong>{html.escape(logs_st)}</strong></div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Clean Phone-Friendly Navigation Tabs
# ---------------------------------------------------------------------------
tab_slip, tab_slate, tab_live, tab_log = st.tabs([
    "Slip",
    "Slate & SGP",
    "Live Feed",
    "Log",
])


# ===========================================================================
# TAB 1: SLIP (Tight Bet Slip Flow + Hero Verdict + Collapsed Drawers)
# ===========================================================================
with tab_slip:
    # --- Compact Input Card ---
    st.markdown('<div class="sb-card">', unsafe_allow_html=True)
    r1a, r1b = st.columns([0.9, 2.1])
    with r1a:
        sport = st.selectbox("Sport", ["NFL", "NBA"], key="slip_sport")
    with r1b:
        live_games, _ = fetch_odds_games(sport)
        game_options = [g["label"] for g in live_games] + ["Enter matchup manually"]
        selected_game_label = st.selectbox(
            "Matchup",
            options=game_options,
            key="slip_game",
            help="Auto-fills spread, total, home team wind, and event ID for sharp odds.",
        )

    selected_game = next((g for g in live_games if g["label"] == selected_game_label), None)
    selected_event_id = selected_game["event_id"] if selected_game else ""
    auto_home = selected_game["home_team"] if selected_game else ""
    auto_away = selected_game["away_team"] if selected_game else ""
    auto_spread = selected_game["home_spread"] if (selected_game and selected_game["home_spread"] is not None) else 0.0
    auto_total = selected_game["total"] if (selected_game and selected_game["total"] is not None) else (44.5 if sport == "NFL" else 226.5)

    market_dict = NFL_MARKETS if sport == "NFL" else NBA_MARKETS
    r2a, r2b = st.columns([1.4, 1.1])
    with r2a:
        player_name = st.text_input("Player", placeholder="e.g., Josh Allen or Jayson Tatum", key="slip_player")
    with r2b:
        prop_name = st.selectbox("Stat", list(market_dict.keys()), key="slip_prop")

    r3a, r3b, r3c = st.columns([0.9, 0.9, 1.2])
    with r3a:
        side = st.selectbox("Side", ["Over", "Under"], key="slip_side")
    with r3b:
        platform_line = st.number_input("Line", min_value=0.0, value=25.5, step=0.5, format="%.1f", key="slip_line")
    with r3c:
        platform = st.selectbox("Platform", ["Kalshi", "PrizePicks", "Underdog"], key="slip_platform")

    # Quick platform price right in slip
    if platform == "Kalshi":
        kp1, kp2 = st.columns([1.1, 1.4])
        kalshi_ask = kp1.number_input("Kalshi Ask ($)", min_value=0.01, max_value=0.99, value=0.50, step=0.01, format="%.2f", key="slip_k_ask")
        k_fee = kalshi_taker_fee(kalshi_ask)
        platform_hurdle = min(kalshi_ask + k_fee, 0.995)
        taken_price_label = f"${kalshi_ask:.2f} (+${k_fee:.3f})"
        kp2.markdown(
            f'<div class="sb-muted" style="padding-top:1.75rem;">Fee: <strong>${k_fee:.3f}</strong> · Hurdle: <strong>{platform_hurdle*100:.2f}%</strong></div>',
            unsafe_allow_html=True,
        )
    elif platform == "PrizePicks":
        pp_format = st.selectbox("PrizePicks Format", ["5-Pick Flex (~54.34%)", "6-Pick Flex (~54.21%)", "Custom / Power %"], key="slip_pp_fmt")
        if "5-Pick" in pp_format:
            platform_hurdle, taken_price_label = 0.5434, "5-Pick Flex (54.34%)"
        elif "6-Pick" in pp_format:
            platform_hurdle, taken_price_label = 0.5421, "6-Pick Flex (54.21%)"
        else:
            cust_pp = st.number_input("Custom Leg Implied %", min_value=45.0, max_value=70.0, value=57.74, step=0.1, key="slip_pp_cust")
            platform_hurdle, taken_price_label = cust_pp / 100.0, f"Custom ({cust_pp:.2f}%)"
    else:
        ud_format = st.selectbox("Underdog Format", ["Standard (~54.95%)", "Custom / Boosted %"], key="slip_ud_fmt")
        if "Standard" in ud_format:
            platform_hurdle, taken_price_label = 0.5495, "Standard (54.95%)"
        else:
            cust_ud = st.number_input("Custom Leg Implied %", min_value=45.0, max_value=70.0, value=53.50, step=0.1, key="slip_ud_cust")
            platform_hurdle, taken_price_label = cust_ud / 100.0, f"Custom ({cust_ud:.2f}%)"

    # Single primary action button
    pull_all_btn = st.button("Pull Live Odds & Refresh", type="primary", use_container_width=True)
    if pull_all_btn:
        # 1) The Odds API props for selected event
        if selected_event_id:
            props_rows, _ = fetch_odds_event_props(sport, selected_event_id, market_dict[prop_name])
            if player_name.strip():
                filt = [r for r in props_rows if player_name.strip().lower() in r["player"].lower()]
                st.session_state.last_pull_props = filt if filt else props_rows[:12]
            else:
                st.session_state.last_pull_props = props_rows[:12]
        else:
            st.session_state.last_pull_props = []

        # 2) SportsGameOdds DFS lines
        dfs_rows, _ = fetch_sportsgameodds_props(sport, player_name)
        st.session_state.last_pull_dfs = dfs_rows[:10]

        # 3) Cleanly filtered Kalshi match ONLY (no KXMVE combo spam!)
        k_terms: List[str] = []
        if player_name.strip():
            parts = player_name.strip().split()
            k_terms.append(player_name.strip())
            if len(parts[-1]) >= 4:
                k_terms.append(parts[-1])
        if auto_home:
            k_terms.append(auto_home.split()[-1])
        if auto_away:
            k_terms.append(auto_away.split()[-1])
        if k_terms:
            k_rows, _ = fetch_kalshi_markets(tuple(k_terms), require_match=True, limit=5)
        else:
            k_rows = []
        st.session_state.last_pull_kalshi = k_rows
        st.session_state.last_pull_done = True

    st.markdown("</div>", unsafe_allow_html=True)

    # Compact 1-line Kalshi status (never dumps noisy tables!)
    if st.session_state.last_pull_done:
        km = st.session_state.last_pull_kalshi
        if km:
            top_k = km[0]
            ya = f"${top_k['Yes Ask']:.2f}" if top_k.get("Yes Ask") is not None else "—"
            na = f"${top_k['No Ask']:.2f}" if top_k.get("No Ask") is not None else "—"
            st.markdown(
                f'<div class="sb-kalshi-chip"><span><strong>Kalshi Match:</strong> {html.escape(top_k["Market"][:62])}</span>'
                f'<span class="pill pill-blue">Yes {ya} · No {na}</span></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="sb-kalshi-chip"><span>No matching open Kalshi prop found — enter ask price manually.</span>'
                '<span class="pill pill-pass">Manual Price</span></div>',
                unsafe_allow_html=True,
            )

    if is_whole_number_line(platform_line) and platform_line > 0:
        st.markdown('<div class="sb-muted">⚠️ Whole-number line: exact hit is a <strong>push/tie</strong>.</div>', unsafe_allow_html=True)

    # Placeholder for the Hero Verdict Card — rendered right under the input card after drawers compute!
    hero_slot = st.container()

    # -----------------------------------------------------------------------
    # Collapsed Tap-to-Open Drawers (All math still runs automatically!)
    # -----------------------------------------------------------------------
    with st.expander("▸ Step 1: Sharp Odds & Line Movement", expanded=False):
        if st.session_state.last_pull_props:
            st.caption("Live odds from last refresh:")
            st.dataframe(pd.DataFrame(st.session_state.last_pull_props), use_container_width=True, hide_index=True)
        if st.session_state.last_pull_dfs:
            st.caption("Live DFS lines (PrizePicks / Underdog):")
            st.dataframe(pd.DataFrame(st.session_state.last_pull_dfs), use_container_width=True, hide_index=True)

        s1a, s1b, s1c = st.columns([1.3, 1.2, 0.9])
        anchor_tier = s1a.selectbox(
            "Sharp Anchor Tier",
            [
                "Tier 1: Pinnacle Exact Line (Max High)",
                "Tier 2: Avg DK + FD (Cap Med)",
                "Tier 3: Missing (Cap Low)",
            ],
            index=0,
            key="s1_tier",
        )
        odds_source = s1b.selectbox("Odds Source", ODDS_SOURCES, key="s1_src")
        sharp_line = s1c.number_input("Sharp Line", min_value=0.0, value=float(platform_line), step=0.5, format="%.1f", key="s1_line")

        if abs(sharp_line - platform_line) > 0.01 and not anchor_tier.startswith("Tier 3"):
            st.warning(f"Line mismatch: Platform **{platform_line:g}** vs. Sharp **{sharp_line:g}**.")

        anchor_over_prob: Optional[float] = None
        anchor_under_prob: Optional[float] = None
        if anchor_tier.startswith("Tier 1"):
            oc1, oc2 = st.columns(2)
            pin_over = oc1.number_input("Pinnacle Over Odds", value=-110, step=5, key="s1_pin_ov")
            pin_under = oc2.number_input("Pinnacle Under Odds", value=-110, step=5, key="s1_pin_un")
            anchor_over_prob, anchor_under_prob = power_devig(pin_over, pin_under)
            if anchor_over_prob is not None:
                st.caption(f"Margin-free sharp price: **Over {anchor_over_prob*100:.1f}%** · **Under {anchor_under_prob*100:.1f}%**")
        elif anchor_tier.startswith("Tier 2"):
            dc1, dc2, dc3, dc4 = st.columns(4)
            dk_ov = dc1.number_input("DK Over", value=-115, step=5, key="s1_dk_ov")
            dk_un = dc2.number_input("DK Under", value=-105, step=5, key="s1_dk_un")
            fd_ov = dc3.number_input("FD Over", value=-112, step=5, key="s1_fd_ov")
            fd_un = dc4.number_input("FD Under", value=-108, step=5, key="s1_fd_un")
            p_dk_ov, p_dk_un = power_devig(dk_ov, dk_un)
            p_fd_ov, p_fd_un = power_devig(fd_ov, fd_un)
            if p_dk_ov is not None and p_fd_ov is not None:
                anchor_over_prob = 0.5 * (p_dk_ov + p_fd_ov)
                anchor_under_prob = 0.5 * (p_dk_un + p_fd_un)
                st.caption(f"Backup Avg (DK+FD, cap Med): **Over {anchor_over_prob*100:.1f}%** · **Under {anchor_under_prob*100:.1f}%**")
        else:
            st.caption("Tier 3 — Marked **Missing** (confidence capped at Low). Spot-check Betwatch.io, WagerWise, PropCruncher, OddsPortal, SportsGameOdds, or The Odds API.")

        lm1, lm2, lm3 = st.columns([1.0, 1.0, 1.0])
        track_opening = lm1.checkbox("Track Opening Line", value=False, key="s1_track_open")
        open_line = lm2.number_input("Opening Line", min_value=0.0, value=float(platform_line), step=0.5, format="%.1f", disabled=not track_opening, key="s1_open_ln")
        open_odds = lm3.number_input("Opening Odds", value=-110, step=5, disabled=not track_opening, key="s1_open_od")
        if track_opening:
            line_shift = platform_line - open_line
            open_imp = american_to_implied(open_odds)
            cur_ref_p = anchor_over_prob if side == "Over" else anchor_under_prob
            shift_txt = f"Line Movement: **{open_line:g} → {platform_line:g}** ({line_shift:+.1f})"
            if open_imp is not None and cur_ref_p is not None:
                shift_txt += f" · Market % shift: **{(cur_ref_p - open_imp)*100:+.1f}%**"
            st.info(shift_txt)

    with st.expander("▸ Step 2: Role & Circles Off Helper", expanded=False):
        if sport == "NFL":
            st.caption("Floors: **QB ≥25 att · RB ≥10 car · WR/TE ≥4 tgt**")
            role_status = st.selectbox(
                "Role Floor Status",
                ["Strong / Clear Starter (Meets Floor)", "Neutral / Solid Role", "Thin / Committee (< Floor)", "Missing Role Data"],
                key="s2_role_nfl",
            )
            role_notes = st.text_input("Usage Notes (snap%, rush%, route%, target%, TPRR, red-zone)", key="s2_notes_nfl")
        else:
            st.caption("Floor: **≥24 MPG projected** (excludes injury exits under 8 minutes).")
            role_status = st.selectbox(
                "Role Floor Status",
                ["Strong / ≥28 MPG Clear Role", "Neutral / 24–27 MPG", "Thin / Minutes Risk (<24 MPG)", "Missing Role Data"],
                key="s2_role_nba",
            )
            role_notes = st.text_input("Usage Notes (USG%, potential assists/rebounds, On/Off injury vacuum)", key="s2_notes_nba")

        if st.button("Pull Free Last-10 Game Log", key="s2_pull_log"):
            if not player_name.strip():
                st.warning("Enter a player name above first.")
            elif sport == "NBA":
                df_gl, gl_st = fetch_nba_last_10(player_name)
                if df_gl is not None:
                    st.dataframe(df_gl, use_container_width=True, hide_index=True)
                else:
                    st.warning(f"NBA log status: **{gl_st}**")
            else:
                df_gl, gl_st = fetch_nfl_last_10(player_name)
                if df_gl is not None:
                    st.dataframe(df_gl, use_container_width=True, hide_index=True)
                else:
                    st.warning(f"NFL log status: **{gl_st}**")

        if sport == "NBA":
            st.markdown("**Circles Off NBA Points Projection Helper**")
            st.caption("Skip Last 5 alone & extreme hit rates (**18/20 ≈ 86%** next game, **20/20 ≈ 92%** next game). Blend repeatable volume and pull hot shooting back.")
            co1, co2, co3 = st.columns(3)
            with co1:
                min_l10 = st.number_input("Last 10 MPG", min_value=0.0, value=32.0, step=0.5, key="co_m10")
                min_ssn = st.number_input("Season MPG", min_value=0.0, value=31.0, step=0.5, key="co_ms")
                gs_min = st.selectbox("Script Adj", ["Normal (0)", "Blowout 20+ (−3)", "Tight ≤5 (+2)"], key="co_gs")
                scorer_out = st.checkbox("Leading scorer out (+1.7m, +11% shots, +2.3 pts hint)", key="co_out")
                adj_min = (0.75 * min_l10) + (0.25 * min_ssn) + (-3.0 if "−3" in gs_min else (2.0 if "+2" in gs_min else 0.0)) + (1.7 if scorer_out else 0.0)
                st.caption(f"Blended MPG: **{max(adj_min, 0.0):.1f}**")
            with co2:
                two_l10 = st.number_input("2PA/min (L10)", min_value=0.0, value=0.32, step=0.01, format="%.2f", key="co_2l")
                two_ssn = st.number_input("2PA/min (Ssn)", min_value=0.0, value=0.30, step=0.01, format="%.2f", key="co_2s")
                thr_l10 = st.number_input("3PA/min (L10)", min_value=0.0, value=0.18, step=0.01, format="%.2f", key="co_3l")
                thr_ssn = st.number_input("3PA/min (Ssn)", min_value=0.0, value=0.17, step=0.01, format="%.2f", key="co_3s")
                fta_ssn = st.number_input("FTA/min (Ssn-heavy)", min_value=0.0, value=0.14, step=0.01, format="%.2f", key="co_fs")
                two_pm = (0.5 * two_l10 + 0.5 * two_ssn) * (1.11 if scorer_out else 1.0)
                thr_pm = (0.5 * thr_l10 + 0.5 * thr_ssn) * (1.11 if scorer_out else 1.0)
            with co3:
                fg2_c = st.number_input("Cur 2P%", 0.0, 1.0, 0.53, 0.01, format="%.2f", key="co_2pc")
                fg2_ca = st.number_input("Cur 2PA", 0, 2000, 300, 20, key="co_2pa")
                fg2_l = st.number_input("Last 2P%", 0.0, 1.0, 0.52, 0.01, format="%.2f", key="co_2pl")
                fg2_la = st.number_input("Last 2PA", 0, 2000, 500, 25, key="co_2pla")
                fg3_c = st.number_input("Cur 3P%", 0.0, 1.0, 0.37, 0.01, format="%.2f", key="co_3pc")
                fg3_ca = st.number_input("Cur 3PA", 0, 2000, 180, 20, key="co_3pa")
                fg3_l = st.number_input("Last 3P%", 0.0, 1.0, 0.36, 0.01, format="%.2f", key="co_3pl")
                fg3_la = st.number_input("Last 3PA", 0, 2000, 320, 25, key="co_3pla")
                ft_c = st.number_input("Cur FT%", 0.0, 1.0, 0.82, 0.01, format="%.2f", key="co_ftc")
                ft_ca = st.number_input("Cur FTA", 0, 1500, 120, 15, key="co_fta")

                reg_2p = (fg2_c * fg2_ca + 0.5 * fg2_l * fg2_la + 0.53 * 100) / (fg2_ca + 0.5 * fg2_la + 100)
                reg_3p = (fg3_c * fg3_ca + 0.5 * fg3_l * fg3_la + 0.36 * 200) / (fg3_ca + 0.5 * fg3_la + 200)
                reg_ft = (ft_c * ft_ca + 0.78 * 25) / (ft_ca + 25)
                proj_pts_co = max(adj_min, 0.0) * ((two_pm * 2.0 * reg_2p) + (thr_pm * 3.0 * reg_3p) + (fta_ssn * reg_ft))
                st.caption(f"Zero weight on L10 shooting streaks (3P% ~10% carryover). **Projected: {proj_pts_co:.1f} pts**")
                if st.button("Apply Projected Pts to Step 4", key="co_apply"):
                    st.session_state.co_proj_pts = round(proj_pts_co, 1)
                    st.success(f"Applied {proj_pts_co:.1f} pts.")

    with st.expander("▸ Step 3: Game Script & Stadium Wind", expanded=False):
        e1, e2, e3 = st.columns(3)
        team_spread = e1.number_input("Team Spread", value=float(auto_spread), step=0.5, format="%.1f", key="s3_spr")
        game_total = e2.number_input("Game Total", value=float(auto_total), step=0.5, format="%.1f", key="s3_tot")
        home_team = e3.text_input("Home Team (NFL Wind)", value=auto_home, key="s3_home")
        implied_tt = (game_total / 2.0) - (team_spread / 2.0)
        st.caption(f"Implied Team Total: **{implied_tt:.1f}** (NFL avg ~22.5). Cap environment nudges at **±1% to ±5%**, no double-counting Pinnacle.")

        if sport == "NFL" and home_team.strip():
            wi, ws = fetch_open_meteo_wind(home_team)
            if ws == "Loaded":
                if wi["is_dome"]:
                    st.caption(f"🏟️ **{wi['stadium']}** — Indoor / Dome.")
                else:
                    w_mph = wi.get("wind_mph", 0.0)
                    badge = "⚠️ 15+ mph alert" if w_mph >= 15 else "Manageable"
                    st.caption(f"🌬️ **{wi['stadium']}** — {w_mph:.1f} mph wind ({badge}) · {wi.get('temp_f', 0):.0f}°F")
        elif sport == "NBA":
            b2b_flag = st.checkbox("Back-to-Back (0 days rest)", key="s3_b2b")
            if abs(team_spread) >= 11.5:
                st.warning("Blowout risk alert (11.5+ spread).")
            if b2b_flag:
                st.caption("B2B fatigue flagged — watch minutes and late shots.")

        env_nudge_pct = st.slider("Environment Nudge on True %", -5.0, 5.0, 0.0, 0.5, format="%+.1f%%", key="s3_nudge")

    with st.expander("▸ Step 4: Distribution & Alternate-Line Ladder", expanded=False):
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
        preset_choice = st.selectbox("Volatility Curve Preset", preset_keys, index=preset_keys.index(default_preset), key="s4_preset")
        preset = VOLATILITY_PRESETS[preset_choice]

        default_proj = float(st.session_state.co_proj_pts) if (sport == "NBA" and prop_name == "Points" and st.session_state.co_proj_pts is not None) else float(platform_line)
        d1, d2 = st.columns(2)
        proj_mean = d1.number_input("Projected Average (Mean)", min_value=0.1, value=max(default_proj, 0.5), step=0.5, format="%.1f", key="s4_mean")
        if preset_choice == "Custom Spread":
            mult_used = d2.number_input("Multiplier (SD / Mean)", 0.10, 1.20, 0.35, 0.02, format="%.2f", key="s4_mult")
            skew_type = st.radio("Curve Shape", ["Symmetric", "Right-Skewed"], horizontal=True, key="s4_skew")
        else:
            mult_used = preset["mult"]
            skew_type = preset["skew"]
            d2.caption(f"**{mult_used:.2f}×** · **{skew_type}** — {preset['note']}")

        sd_val = proj_mean * mult_used
        curve_over_p, curve_under_p, typical_median = distribution_probs(proj_mean, sd_val, platform_line, skew_type)

        st.markdown(
            f"""
            <div class="sb-grid-3" style="margin:0.35rem 0;">
                <div class="sb-stat"><div class="sb-stat-lbl">Mean (Avg)</div><div class="sb-stat-val">{proj_mean:.1f}</div></div>
                <div class="sb-stat"><div class="sb-stat-lbl">Median (Typical)</div><div class="sb-stat-val val-blue">{typical_median:.1f}</div></div>
                <div class="sb-stat"><div class="sb-stat-lbl">Typical Swing</div><div class="sb-stat-val">±{sd_val:.1f}</div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if "Right-Skewed" in skew_type:
            st.caption("Monster games pull the **Average** above the **Typical Game (Median)** — the curve gives a more honest Over/Under %.")

        uncertainty_driver = st.selectbox(
            "Edge Driver (Volume vs. Efficiency)",
            [
                "Volume / Role Driven (More Reliable)",
                "Mixed Volume & Efficiency",
                "Efficiency / Hot-Shooting Driven (Size Down)",
            ],
            key="s4_driver",
        )
        efficiency_driven = uncertainty_driver.startswith("Efficiency")

        ladder_df = build_alt_line_ladder(platform_line, proj_mean, sd_val, skew_type, sport, prop_name)
        if not ladder_df.empty:
            st.markdown("**Alternate-Line Ladder**")
            st.dataframe(ladder_df, use_container_width=True, hide_index=True)

    with st.expander("▸ Bankroll Rules ($20 / $0.50–$1.00)", expanded=False):
        b1, b2 = st.columns(2)
        st.session_state.br_total = b1.number_input("Total Bankroll ($)", 1.0, 100000.0, float(st.session_state.br_total), 5.0, format="%.2f", key="br_tot_in")
        st.session_state.br_mode = b2.selectbox(
            "Sizing Mode",
            ["Tiered Dollar Sizing ($0.50 / $1.00)", "Percentage / Conservative Kelly"],
            index=0 if st.session_state.br_mode.startswith("Tiered") else 1,
            key="br_mode_in",
        )
        if st.session_state.br_mode.startswith("Tiered"):
            bc1, bc2 = st.columns(2)
            st.session_state.br_std = bc1.number_input("Standard Play ($)", 0.10, 1000.0, float(st.session_state.br_std), 0.25, format="%.2f", key="br_std_in")
            st.session_state.br_strong = bc2.number_input("Strong / High-Conf ($)", 0.10, 2000.0, float(st.session_state.br_strong), 0.25, format="%.2f", key="br_str_in")
        else:
            st.session_state.br_std = round(st.session_state.br_total * 0.025, 2)
            st.session_state.br_strong = round(st.session_state.br_total * 0.05, 2)
            st.session_state.br_kelly = st.slider("Kelly Fraction", 0.10, 0.50, float(st.session_state.br_kelly), 0.05, key="br_kel_in")

        st.session_state.br_cap = st.slider("Daily Cap ($)", 2.00, max(3.00, float(round(st.session_state.br_total * 0.25, 2))), float(st.session_state.br_cap), 0.25, format="$%.2f", key="br_cap_in")
        today_str = dt.date.today().isoformat()
        today_staked = 0.0
        if not st.session_state.bet_log.empty and "Date" in st.session_state.bet_log.columns:
            t_rows = st.session_state.bet_log[st.session_state.bet_log["Date"] == today_str]
            today_staked = float(pd.to_numeric(t_rows["Stake ($)"], errors="coerce").fillna(0.0).sum())
        st.caption(f"Staked Today: **${today_staked:.2f} / ${st.session_state.br_cap:.2f}** daily cap.")

    # -----------------------------------------------------------------------
    # Compute Final Verdict (Runs Always, Feeds Hero Verdict Card Above!)
    # -----------------------------------------------------------------------
    curve_side_p = curve_over_p if side == "Over" else curve_under_p
    anchor_side_p = (anchor_over_prob if side == "Over" else anchor_under_prob) if anchor_over_prob is not None else None
    role_nudge = 0.015 if "Strong" in role_status else (-0.025 if "Thin" in role_status else 0.0)
    env_nudge = env_nudge_pct / 100.0

    if anchor_side_p is not None:
        est_mid = (0.60 * anchor_side_p) + (0.25 * (curve_side_p + role_nudge)) + (0.15 * (curve_side_p + env_nudge))
        half_w = 0.020 if anchor_tier.startswith("Tier 1") else 0.032
        sharp_anchor_txt = f"{anchor_side_p*100:.1f}% ({'T1' if anchor_tier.startswith('Tier 1') else 'T2'})"
    else:
        est_mid = curve_side_p + role_nudge + env_nudge
        half_w = 0.045
        sharp_anchor_txt = "Missing (T3)"

    if efficiency_driven:
        half_w += 0.012
    est_mid = min(max(est_mid, 0.02), 0.98)
    est_low = max(est_mid - half_w, 0.01)
    est_high = min(est_mid + half_w, 0.99)

    if anchor_tier.startswith("Tier 3"):
        confidence = "Low"
    elif anchor_tier.startswith("Tier 2"):
        confidence = "Medium" if "Missing" not in role_status else "Low"
    else:
        if "Strong" in role_status and not efficiency_driven and abs(sharp_line - platform_line) < 0.01:
            confidence = "High"
        else:
            confidence = "Medium"

    edge_low = (est_low - platform_hurdle) * 100.0
    opp_low = 1.0 - est_high
    if est_low > platform_hurdle:
        verdict = "Play"
    elif opp_low > platform_hurdle:
        verdict = "Flip to Under" if side == "Over" else "Flip to Over"
    else:
        verdict = "Pass"

    stake_dollars = suggest_stake(verdict, confidence, est_low, platform_hurdle, efficiency_driven)
    ev_dollars = compute_dollar_ev(stake_dollars if stake_dollars > 0 else st.session_state.br_std, est_low, platform_hurdle)

    sanity_alert = ""
    if anchor_side_p is not None and abs(curve_side_p - anchor_side_p) * 100.0 > 8.0:
        sanity_alert = f"Market gap {abs(curve_side_p - anchor_side_p)*100:.1f}% — ask yourself: what does the market know that I don't?"

    biggest_risk = (
        "Efficiency/shooting swing could fall short of the typical game."
        if efficiency_driven
        else ("Missing sharp odds or line mismatch limits reliability." if anchor_tier.startswith("Tier 3") else "Game-script shift or early injury exit could cut volume.")
    )

    edge_cls = "val-green" if edge_low > 0 else ("val-amber" if "Flip" in verdict else "val-slate")
    ev_cls = "val-green" if ev_dollars > 0 else "val-slate"
    conf_cls = "pill-live" if confidence == "High" else ("pill-blue" if confidence == "Medium" else "pill-amber")
    display_player = player_name.strip() or "Enter Player Name"

    with hero_slot:
        st.markdown(
            f"""
            <div class="sb-hero">
                <div class="sb-hero-head">
                    <div>
                        <div class="sb-hero-title">{html.escape(display_player)} · {html.escape(side)} {platform_line:g} {html.escape(prop_name)}</div>
                        <span class="pill pill-blue" style="margin-top:0.25rem;">{html.escape(platform)} · {html.escape(taken_price_label)}</span>
                        <span class="pill {conf_cls}" style="margin-top:0.25rem;">{html.escape(confidence)} Conf</span>
                    </div>
                    <div>{verdict_pill_html(verdict)}</div>
                </div>
                <div class="sb-grid-3">
                    <div class="sb-stat"><div class="sb-stat-lbl">Platform Hurdle</div><div class="sb-stat-val">{platform_hurdle*100:.2f}%</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">True % Range</div><div class="sb-stat-val">{est_low*100:.1f}–{est_high*100:.1f}%</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">Edge %</div><div class="sb-stat-val {edge_cls}">{edge_low:+.1f}%</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">Suggested Stake</div><div class="sb-stat-val">${stake_dollars:.2f}</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">$ EV (Low End)</div><div class="sb-stat-val {ev_cls}">${ev_dollars:+.2f}</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">Sharp Anchor</div><div class="sb-stat-val val-blue">{html.escape(sharp_anchor_txt)}</div></div>
                </div>
                <div class="sb-risk-line"><strong>Biggest Risk:</strong> {html.escape(biggest_risk)}</div>
                {f'<div class="sb-risk-line val-amber"><strong>Sanity Check:</strong> {html.escape(sanity_alert)}</div>' if sanity_alert else ''}
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("+ Add to Slate", use_container_width=True, key="add_slate_btn"):
            if not player_name.strip():
                st.warning("Type a player name in the card above first.")
            else:
                missing_items = []
                if anchor_tier.startswith("Tier 3"):
                    missing_items.append("Sharp anchor (Betwatch.io / WagerWise / OddsPortal / The Odds API)")
                if "Missing" in role_status:
                    missing_items.append("Role floor confirmation")
                if not selected_game and "manual" in selected_game_label.lower():
                    missing_items.append("Live game matchup spread/total")
                if not track_opening:
                    missing_items.append("Opening line check (optional)")

                st.session_state.picks.append({
                    "Date": dt.date.today().isoformat(),
                    "Sport": sport,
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
                    "Biggest Risk": biggest_risk,
                    "Missing Items": missing_items,
                    "Odds Source": odds_source,
                    "Mean": proj_mean,
                    "SD": sd_val,
                    "Skew": skew_type,
                })
                st.success(f"Added **{player_name.strip()}** to **Slate & SGP**.")


# ===========================================================================
# TAB 2: SLATE & SGP (Exact 4-Part Output Format)
# ===========================================================================
with tab_slate:
    picks: List[Dict[str, Any]] = st.session_state.picks
    if not picks:
        st.markdown(
            '<div class="sb-card"><div class="sb-hero-title">No picks on your slate yet</div>'
            '<div class="sb-muted" style="margin-top:0.2rem;">Open the <strong>Slip</strong> tab and tap <strong>+ Add to Slate</strong>.</div></div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown("#### 1) Summary Table")
        summary_rows = [{
            "Player/Prop": f"{p['Player']} · {p['Prop']} ({p['Platform']})",
            "Implied %": f"{p['Platform Implied %']:.2f}%",
            "True % Range": f"{p['Est Low %']:.1f}–{p['Est High %']:.1f}%",
            "Edge %": f"{p['Edge %']:+.1f}%",
            "Conf": p["Confidence"],
            "Verdict": p["Verdict"],
            "Stake": f"${p['Suggested Stake']:.2f}",
            "$ EV": f"${p['$ EV']:+.2f}",
        } for p in picks]
        st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)

        ac1, ac2, ac3 = st.columns([1.4, 1.0, 0.8])
        log_idx = ac1.selectbox(
            "Select Pick",
            options=list(range(len(picks))),
            format_func=lambda i: f"#{i+1} {picks[i]['Player']} · {picks[i]['Prop']}",
            key="slate_sel_pick",
        )
        if ac2.button("Log Pick to CLV", type="primary", use_container_width=True):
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
            st.success(f"Logged **{pk['Player']}** to **Log**.")
        if ac3.button("Clear Slate", use_container_width=True):
            st.session_state.picks = []
            st.rerun()

        # 2) Step 6 SGP & Multi-Leg Calculator
        st.markdown("#### 2) Step 6 — SGP & Multi-Leg Check")
        single_only = all(p["Platform"] == "Kalshi" for p in picks) or len(picks) < 2
        if single_only:
            st.markdown('<div class="sb-card sb-muted">Skipped for single-leg plays (Kalshi / straight bets). Add 2+ DFS legs for a correlation check.</div>', unsafe_allow_html=True)
        else:
            st.caption("**No Filler Leans:** never add a weak leg just to reach a 3-leg or 5-leg card.")
            tpl_choice = st.selectbox("Correlation Template", list(SGP_TEMPLATES.keys()), key="sgp_tpl")
            tpl = SGP_TEMPLATES[tpl_choice]
            game_script = st.text_input("1-Sentence Game Script", value=tpl["script"], placeholder="Describe how this game flows...", key="sgp_script")
            hurts = 0
            for i, p in enumerate(picks):
                sc1, sc2, sc3 = st.columns([1.4, 0.8, 1.8])
                sc1.markdown(f"**#{i+1} {p['Player']}**")
                lbl = sc2.selectbox("Fit", ["Adds", "Neutral", "Hurts"], key=f"sgp_l_{i}", label_visibility="collapsed")
                sc3.text_input("Reason", placeholder="1-sentence reason...", key=f"sgp_r_{i}", label_visibility="collapsed")
                if lbl == "Hurts":
                    hurts += 1
            if hurts >= 2:
                st.error(f"**Correlation Warning:** {hurts} legs Hurt each other — split or drop the weakest leg.")

        with st.expander("▸ 5-Leg / Multi-Leg Combination Calculator", expanded=(len(picks) >= 2)):
            calc_p = picks[:5]
            indep = 1.0
            for p in calc_p:
                indep *= p["Est Low %"] / 100.0
            leg_be = st.number_input("Single-Leg Platform Break-Even %", 45.0, 65.0, 54.34, 0.05, key="ml_be")
            payout_be = (leg_be / 100.0) ** len(calc_p)
            st.markdown(
                f"""
                <div class="sb-grid-3">
                    <div class="sb-stat"><div class="sb-stat-lbl">Legs</div><div class="sb-stat-val">{len(calc_p)}</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">Naive Hit %</div><div class="sb-stat-val">{indep*100:.2f}%</div></div>
                    <div class="sb-stat"><div class="sb-stat-lbl">Payout Break-Even</div><div class="sb-stat-val val-amber">{payout_be*100:.2f}%</div></div>
                </div>
                <div class="sb-muted" style="margin-top:0.4rem;">DFS apps and sportsbooks trim payouts on correlated legs — always check the actual offered multiplier.</div>
                """,
                unsafe_allow_html=True,
            )

        # 3) Missing Data Checklist + 3 Short Questions
        st.markdown("#### 3) Missing Data & 3 Short Questions")
        missing_all: List[str] = []
        for p in picks:
            for item in p.get("Missing Items", []):
                tag = f"{p['Player']}: {item}"
                if tag not in missing_all:
                    missing_all.append(tag)
        if missing_all:
            for item in missing_all:
                st.markdown(f"- [ ] {item}")
        else:
            st.caption("All core checklist items are complete.")
        st.markdown(
            "1. Do exact lines & two-way odds match **Pinnacle** (check **Betwatch.io**, **WagerWise**, **PropCruncher**, **OddsPortal**, **SportsGameOdds**, or **The Odds API**)?\n"
            "2. Is there any late **injury, starter swap, or minutes-limit** news that breaks the role floor?\n"
            "3. Does your stake fit inside your **Daily Cap** and step down on Medium/Low confidence?"
        )

        # 4) Biggest Risk
        st.markdown("#### 4) Biggest Risk")
        for p in picks:
            st.markdown(f"- **{p['Player']} ({p['Prop']}):** {p['Biggest Risk']}")


# ===========================================================================
# TAB 3: LIVE FEED (ESPN + Sleeper + Wind + Clean Kalshi)
# ===========================================================================
with tab_live:
    lf_sport = st.radio("Sport", ["NFL", "NBA"], horizontal=True, key="lf_sport")
    c_sb, c_inj = st.columns([1.0, 1.35])
    with c_sb:
        st.markdown(f"**ESPN {lf_sport} Scoreboard**")
        sb_rows, sb_st = fetch_espn_scoreboard(lf_sport)
        if sb_rows:
            st.dataframe(pd.DataFrame(sb_rows), use_container_width=True, hide_index=True)
        else:
            st.caption(f"Scoreboard: **{sb_st}**")
    with c_inj:
        st.markdown(f"**ESPN {lf_sport} Injuries**")
        inj_q = st.text_input("Filter team", placeholder="e.g., Bills, Lakers", key="lf_inj_q", label_visibility="collapsed")
        inj_rows, inj_st = fetch_espn_injuries(lf_sport, inj_q)
        if inj_rows:
            st.dataframe(pd.DataFrame(inj_rows), use_container_width=True, hide_index=True)
        else:
            st.caption(f"Injuries: **{inj_st}**")

    if lf_sport == "NFL":
        with st.expander("▸ Sleeper NFL Roster List (Daily)", expanded=False):
            sl_q = st.text_input("Search player/team", placeholder="e.g., Gibbs, KC, WR", key="lf_sl_q", label_visibility="collapsed")
            if sleeper_players:
                df_sl = pd.DataFrame(sleeper_players)
                if sl_q.strip():
                    q = sl_q.strip().lower()
                    df_sl = df_sl[
                        df_sl["Player"].str.lower().str.contains(q, na=False)
                        | df_sl["Team"].str.lower().str.contains(q, na=False)
                        | df_sl["Pos"].str.lower().str.contains(q, na=False)
                    ]
                st.dataframe(df_sl.head(120), use_container_width=True, hide_index=True)
            else:
                st.caption("Sleeper roster currently **Missing**.")

        with st.expander("▸ NFL Stadium Wind Check (Open-Meteo)", expanded=False):
            w_team = st.selectbox("Home Team", sorted([k.title() for k in NFL_STADIUMS.keys()]), key="lf_w_team")
            wi, ws = fetch_open_meteo_wind(w_team)
            if ws == "Loaded":
                if wi["is_dome"]:
                    st.caption(f"🏟️ **{wi['stadium']}** — Indoor / Dome.")
                else:
                    st.caption(f"🌬️ **{wi['stadium']}** — {wi['wind_mph']:.1f} mph · Gusts {wi['gust_mph']:.1f} mph · {wi['temp_f']:.0f}°F — {wi['note']}")
            else:
                st.caption("Weather check currently **Missing**.")

    with st.expander("▸ Kalshi Single Sports Markets (Filtered — No Combos)", expanded=False):
        k_q = st.text_input("Search team or player", placeholder="e.g., Bills, Tatum, yards", key="lf_k_q", label_visibility="collapsed")
        terms = (k_q.strip(),) if k_q.strip() else ()
        k_rows, k_st = fetch_kalshi_markets(terms, require_match=False, limit=15)
        if k_rows:
            st.dataframe(pd.DataFrame(k_rows), use_container_width=True, hide_index=True)
        else:
            st.caption(f"No clean single sports contracts matched right now ({k_st}).")


# ===========================================================================
# TAB 4: LOG (Post-Bet CLV & Calibration + CSV Backup)
# ===========================================================================
with tab_log:
    log_df: pd.DataFrame = st.session_state.bet_log

    # Compact summary stats card
    wins = int((log_df["Outcome"] == "Win").sum()) if not log_df.empty else 0
    losses = int((log_df["Outcome"] == "Loss").sum()) if not log_df.empty else 0
    pushes = int((log_df["Outcome"] == "Push").sum()) if not log_df.empty else 0
    total_pl = float(pd.to_numeric(log_df["Profit/Loss ($)"], errors="coerce").fillna(0.0).sum()) if not log_df.empty else 0.0
    clv_s = pd.to_numeric(log_df["CLV %"], errors="coerce").dropna() if not log_df.empty else pd.Series(dtype=float)
    avg_clv_txt = f"{clv_s.mean():+.2f}%" if not clv_s.empty else "—"
    pl_cls = "val-green" if total_pl > 0 else ("val-red" if total_pl < 0 else "val-slate")

    st.markdown(
        f"""
        <div class="sb-grid-3" style="margin-bottom:0.55rem;">
            <div class="sb-stat"><div class="sb-stat-lbl">Record</div><div class="sb-stat-val">{wins}-{losses}-{pushes}</div></div>
            <div class="sb-stat"><div class="sb-stat-lbl">Profit / Loss</div><div class="sb-stat-val {pl_cls}">${total_pl:+.2f}</div></div>
            <div class="sb-stat"><div class="sb-stat-lbl">Avg CLV %</div><div class="sb-stat-val val-blue">{avg_clv_txt}</div></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    u_col, d_col = st.columns(2)
    with u_col:
        uploaded = st.file_uploader("Upload Saved Log (CSV)", type=["csv"], key="log_csv_up", label_visibility="collapsed")
        if uploaded is not None:
            try:
                loaded = pd.read_csv(uploaded)
                for col in DEFAULT_LOG_COLUMNS:
                    if col not in loaded.columns:
                        loaded[col] = None
                st.session_state.bet_log = loaded[DEFAULT_LOG_COLUMNS]
                st.success(f"Loaded {len(loaded)} saved bet(s).")
            except Exception:
                st.error("Could not read that CSV file.")

    with d_col:
        st.download_button(
            "Download Log (CSV)",
            data=st.session_state.bet_log.to_csv(index=False).encode("utf-8"),
            file_name=f"prop_analyst_clv_log_{dt.date.today().isoformat()}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    if not st.session_state.bet_log.empty:
        edited = st.data_editor(
            st.session_state.bet_log,
            use_container_width=True,
            num_rows="dynamic",
            column_config={
                "Outcome": st.column_config.SelectboxColumn("Outcome", options=["Pending", "Win", "Loss", "Push"]),
                "Confidence": st.column_config.SelectboxColumn("Confidence", options=["High", "Medium", "Low"]),
            },
            key="log_tbl_editor",
        )
        recalc = edited.copy()
        clvs, pls = [], []
        for _, r in recalc.iterrows():
            tp = pd.to_numeric(r.get("Taken Implied %"), errors="coerce")
            co = pd.to_numeric(r.get("Pinnacle Close Odds"), errors="coerce")
            stk = pd.to_numeric(r.get("Stake ($)"), errors="coerce")
            stk = 0.0 if pd.isna(stk) else float(stk)
            oc = str(r.get("Outcome", "Pending"))
            cp = american_to_implied(float(co)) if (not pd.isna(co) and co != 0) else None
            clvs.append(round((cp * 100.0) - float(tp), 2) if (cp is not None and not pd.isna(tp)) else None)
            if oc == "Win" and not pd.isna(tp) and float(tp) > 0:
                pls.append(round(stk * ((100.0 / float(tp)) - 1.0), 2))
            elif oc == "Loss":
                pls.append(-round(stk, 2))
            else:
                pls.append(0.0)
        recalc["CLV %"] = clvs
        recalc["Profit/Loss ($)"] = pls
        st.session_state.bet_log = recalc

        with st.expander("▸ Confidence Calibration (Low / Med / High)", expanded=False):
            cal_rows = []
            for conf in ("High", "Medium", "Low"):
                sub = recalc[recalc["Confidence"] == conf]
                settled = sub[sub["Outcome"].isin(["Win", "Loss"])]
                wr = f"{(settled['Outcome'] == 'Win').mean()*100:.1f}%" if not settled.empty else "—"
                cc = pd.to_numeric(sub["CLV %"], errors="coerce").dropna()
                cal_rows.append({
                    "Confidence": conf,
                    "Picks": len(sub),
                    "Settled": len(settled),
                    "Win %": wr,
                    "Avg CLV %": f"{cc.mean():+.2f}%" if not cc.empty else "—",
                })
            st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True)
    else:
        st.markdown('<div class="sb-card sb-muted">No bets logged yet — log a pick from <strong>Slate &amp; SGP</strong> or upload a saved CSV above.</div>', unsafe_allow_html=True)