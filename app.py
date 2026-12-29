
"""NFL & NBA Player Prop Analyst — Version 2.2
Plain-English, mobile-first sportsbook bet slip app for Streamlit.
New in v2.2:
- Live Player dropdown on the Slip tab, auto-populated and filtered strictly
  to the two teams playing in the selected matchup:
    * NFL: Sleeper public API (daily cache), filtered to QB/RB/WR/TE, with
      graceful fallback to ESPN's public NFL team roster endpoint.
    * NBA: ESPN's public NBA team roster endpoint via cached team mapping.
- Automatic stripping of the (TEAM · POS) display label before passing player
  names to The Odds API, SportsGameOdds, Kalshi, game logs, verdict, or log.
- Includes "Type player name manually" fallback (also used when entering a
  matchup manually or if rosters fail to load — never invents fake players).
"""

from __future__ import annotations

import datetime as dt
import io
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import requests
import streamlit as st

# Optional free game-log libraries (fail gracefully if not installed)
try:
    import nflreadpy  # type: ignore
    HAS_NFLREADPY = True
except Exception:
    nflreadpy = None
    HAS_NFLREADPY = False

try:
    from nba_api.stats.endpoints import playergamelog  # type: ignore
    from nba_api.stats.static import players as nba_static_players  # type: ignore
    HAS_NBA_API = True
except Exception:
    playergamelog = None
    nba_static_players = None
    HAS_NBA_API = False


# =============================================================================
# PAGE SETUP & DARK SPORTSBOOK THEME
# =============================================================================

st.set_page_config(
    page_title="NFL & NBA Prop Analyst v2.2",
    page_icon="🎯",
    layout="centered",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
  :root {
    --bg: #0b0f14;
    --card: #131922;
    --card-2: #18202c;
    --border: #242f3d;
    --text: #f1f5f9;
    --muted: #94a3b8;
    --emerald: #10b981;
    --emerald-bg: rgba(16, 185, 129, 0.14);
    --slate: #64748b;
    --slate-bg: rgba(100, 116, 139, 0.18);
    --amber: #f59e0b;
    --amber-bg: rgba(245, 158, 11, 0.14);
    --red: #ef4444;
  }

  .stApp {
    background-color: var(--bg);
    color: var(--text);
  }

  header[data-testid="stHeader"] {
    background: transparent;
  }

  .block-container {
    padding-top: 0.75rem !important;
    padding-bottom: 3.5rem !important;
    padding-left: 0.85rem !important;
    padding-right: 0.85rem !important;
    max-width: 680px !important;
  }

  /* Compact single-row top header */
  .top-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
    margin-bottom: 0.35rem;
  }
  .top-title-wrap {
    display: flex;
    align-items: baseline;
    gap: 0.45rem;
    min-width: 0;
  }
  .top-title {
    font-size: 1.18rem;
    font-weight: 800;
    color: var(--text);
    letter-spacing: -0.02em;
    white-space: nowrap;
  }
  .ver-badge {
    font-size: 0.68rem;
    font-weight: 700;
    color: #93c5fd;
    background: rgba(59, 130, 246, 0.15);
    border: 1px solid rgba(59, 130, 246, 0.35);
    border-radius: 999px;
    padding: 0.1rem 0.45rem;
  }
  .feed-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.35rem;
    padding: 0.22rem 0.62rem;
    border-radius: 999px;
    font-size: 0.74rem;
    font-weight: 700;
    border: 1px solid var(--border);
    background: var(--card);
    white-space: nowrap;
  }
  .feed-pill-ok {
    color: var(--emerald);
    border-color: rgba(16, 185, 129, 0.4);
    background: var(--emerald-bg);
  }
  .feed-pill-warn {
    color: var(--amber);
    border-color: rgba(245, 158, 11, 0.4);
    background: var(--amber-bg);
  }
  .feed-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    display: inline-block;
    background: currentColor;
  }

  /* Slate cards */
  .sb-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 0.9rem 0.95rem;
    margin-bottom: 0.7rem;
  }
  .sb-card-tight {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 14px;
    padding: 0.7rem 0.85rem;
    margin-bottom: 0.6rem;
  }
  .sb-label {
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--muted);
    margin-bottom: 0.25rem;
  }
  .sb-muted {
    color: var(--muted);
    font-size: 0.82rem;
    line-height: 1.4;
  }

  /* Hero Verdict Card */
  .verdict-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 0.95rem 1rem 0.85rem 1rem;
    margin-top: 0.55rem;
    margin-bottom: 0.7rem;
  }
  .verdict-play {
    border-color: rgba(16, 185, 129, 0.55);
    box-shadow: 0 0 0 1px rgba(16, 185, 129, 0.14);
  }
  .verdict-pass {
    border-color: rgba(100, 116, 139, 0.55);
  }
  .verdict-amber {
    border-color: rgba(245, 158, 11, 0.55);
  }
  .verdict-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.4rem;
  }
  .v-badge {
    display: inline-block;
    padding: 0.22rem 0.7rem;
    border-radius: 999px;
    font-size: 0.82rem;
    font-weight: 800;
    letter-spacing: 0.02em;
  }
  .v-badge-play {
    background: var(--emerald-bg);
    color: var(--emerald);
    border: 1px solid rgba(16, 185, 129, 0.45);
  }
  .v-badge-pass {
    background: var(--slate-bg);
    color: #cbd5e1;
    border: 1px solid rgba(100, 116, 139, 0.45);
  }
  .v-badge-amber {
    background: var(--amber-bg);
    color: var(--amber);
    border: 1px solid rgba(245, 158, 11, 0.45);
  }
  .conf-pill {
    font-size: 0.72rem;
    font-weight: 700;
    color: #cbd5e1;
    background: var(--card-2);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 0.18rem 0.55rem;
  }
  .verdict-player {
    font-size: 1.05rem;
    font-weight: 800;
    color: var(--text);
    line-height: 1.25;
  }
  .verdict-sub {
    font-size: 0.82rem;
    color: var(--muted);
    margin-top: 0.12rem;
    margin-bottom: 0.72rem;
  }

  /* 2x3 mini-grid */
  .mini-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 0.45rem;
    margin-bottom: 0.65rem;
  }
  .mini-cell {
    background: var(--bg);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 0.48rem 0.52rem;
  }
  .mini-k {
    font-size: 0.68rem;
    font-weight: 600;
    color: var(--muted);
    margin-bottom: 0.14rem;
  }
  .mini-v {
    font-size: 0.9rem;
    font-weight: 800;
    color: var(--text);
    line-height: 1.15;
  }
  .mini-v-green { color: var(--emerald); }
  .mini-v-amber { color: var(--amber); }
  .mini-v-slate { color: #cbd5e1; }

  .risk-strip {
    background: var(--card-2);
    border-left: 3px solid var(--amber);
    border-radius: 8px;
    padding: 0.48rem 0.65rem;
    font-size: 0.8rem;
    color: #e2e8f0;
    line-height: 1.38;
  }

  .sgp-tag-adds {
    color: var(--emerald);
    font-weight: 700;
  }
  .sgp-tag-neutral {
    color: #cbd5e1;
    font-weight: 700;
  }
  .sgp-tag-hurts {
    color: var(--amber);
    font-weight: 700;
  }

  /* Streamlit widgets polish */
  div[data-testid="stTabs"] button[role="tab"] {
    font-size: 0.84rem !important;
    font-weight: 700 !important;
    padding: 0.42rem 0.62rem !important;
    color: var(--muted) !important;
  }
  div[data-testid="stTabs"] button[role="tab"][aria-selected="true"] {
    color: var(--text) !important;
    border-bottom-color: var(--emerald) !important;
  }
  div[data-testid="stExpander"] {
    background: var(--card) !important;
    border: 1px solid var(--border) !important;
    border-radius: 12px !important;
    margin-bottom: 0.48rem !important;
  }
  div[data-testid="stExpander"] details summary {
    font-weight: 700 !important;
    font-size: 0.88rem !important;
    color: var(--text) !important;
  }
  div[data-baseweb="select"] > div,
  div[data-baseweb="input"] > div,
  div[data-baseweb="base-input"] {
    background-color: var(--card) !important;
    border-color: var(--border) !important;
    color: var(--text) !important;
    border-radius: 10px !important;
  }
  .stButton > button {
    border-radius: 10px !important;
    font-weight: 700 !important;
    border: 1px solid var(--border) !important;
  }
  .stButton > button[kind="primary"] {
    background: var(--emerald) !important;
    color: #06281c !important;
    border-color: var(--emerald) !important;
  }
  div[data-testid="stMetric"] {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 0.5rem 0.65rem;
  }
  .feed-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 0.34rem 0;
    border-bottom: 1px solid var(--border);
    font-size: 0.82rem;
  }
  .feed-row:last-child { border-bottom: none; }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# =============================================================================
# CONSTANTS & REFERENCE TABLES
# =============================================================================

MANUAL_MATCHUP_OPTION = "Enter matchup manually"
MANUAL_PLAYER_OPTION = "Type player name manually"

NFL_SKILL_POSITIONS = ["QB", "RB", "WR", "TE"]
NFL_POS_ORDER = {"QB": 0, "RB": 1, "WR": 2, "TE": 3}
NBA_POS_ORDER = {"PG": 0, "SG": 1, "G": 2, "SF": 3, "PF": 4, "F": 5, "C": 6}

# Team full name -> standard abbreviation mapping (NFL)
NFL_TEAM_MAP: Dict[str, str] = {
    "Arizona Cardinals": "ARI",
    "Atlanta Falcons": "ATL",
    "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF",
    "Carolina Panthers": "CAR",
    "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN",
    "Cleveland Browns": "CLE",
    "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN",
    "Detroit Lions": "DET",
    "Green Bay Packers": "GB",
    "Houston Texans": "HOU",
    "Indianapolis Colts": "IND",
    "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC",
    "Las Vegas Raiders": "LV",
    "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LAR",
    "Miami Dolphins": "MIA",
    "Minnesota Vikings": "MIN",
    "New England Patriots": "NE",
    "New Orleans Saints": "NO",
    "New York Giants": "NYG",
    "New York Jets": "NYJ",
    "Philadelphia Eagles": "PHI",
    "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF",
    "Seattle Seahawks": "SEA",
    "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN",
    "Washington Commanders": "WAS",
}

NFL_ABBR_ALIASES: Dict[str, str] = {
    "LA": "LAR",
    "LAR": "LAR",
    "JAC": "JAX",
    "JAX": "JAX",
    "WSH": "WAS",
    "WAS": "WAS",
    "LV": "LV",
    "OAK": "LV",
    "SD": "LAC",
    "STL": "LAR",
    "GNB": "GB",
    "KAN": "KC",
    "NOR": "NO",
    "NWE": "NE",
    "SFO": "SF",
    "TAM": "TB",
}

# NFL Stadium coordinates & dome status for Open-Meteo wind checks
NFL_STADIUMS: Dict[str, Tuple[float, float, bool]] = {
    "ARI": (33.5276, -112.2626, True),
    "ATL": (33.7554, -84.4010, True),
    "BAL": (39.2780, -76.6227, False),
    "BUF": (42.7738, -78.7870, False),
    "CAR": (35.2258, -80.8528, False),
    "CHI": (41.8623, -87.6167, False),
    "CIN": (39.0955, -84.5161, False),
    "CLE": (41.5061, -81.6995, False),
    "DAL": (32.7473, -97.0945, True),
    "DEN": (39.7439, -105.0201, False),
    "DET": (42.3400, -83.0456, True),
    "GB": (44.5013, -88.0622, False),
    "HOU": (29.6847, -95.4107, True),
    "IND": (39.7601, -86.1639, True),
    "JAX": (30.3240, -81.6373, False),
    "KC": (39.0489, -94.4839, False),
    "LV": (36.0909, -115.1833, True),
    "LAC": (33.9535, -118.3390, True),
    "LAR": (33.9535, -118.3390, True),
    "MIA": (25.9580, -80.2389, False),
    "MIN": (44.9736, -93.2575, True),
    "NE": (42.0909, -71.2643, False),
    "NO": (29.9511, -90.0812, True),
    "NYG": (40.8135, -74.0745, False),
    "NYJ": (40.8135, -74.0745, False),
    "PHI": (39.9008, -75.1675, False),
    "PIT": (40.4468, -80.0158, False),
    "SF": (37.4033, -121.9694, False),
    "SEA": (47.5952, -122.3316, False),
    "TB": (27.9759, -82.5033, False),
    "TEN": (36.1665, -86.7713, False),
    "WAS": (38.9076, -76.8645, False),
}

NBA_TEAM_MAP: Dict[str, str] = {
    "Atlanta Hawks": "ATL",
    "Boston Celtics": "BOS",
    "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA",
    "Chicago Bulls": "CHI",
    "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL",
    "Denver Nuggets": "DEN",
    "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW",
    "Houston Rockets": "HOU",
    "Indiana Pacers": "IND",
    "LA Clippers": "LAC",
    "Los Angeles Clippers": "LAC",
    "LA Lakers": "LAL",
    "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM",
    "Miami Heat": "MIA",
    "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN",
    "New Orleans Pelicans": "NOP",
    "New York Knicks": "NYK",
    "Oklahoma City Thunder": "OKC",
    "Orlando Magic": "ORL",
    "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX",
    "Portland Trail Blazers": "POR",
    "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS",
    "Toronto Raptors": "TOR",
    "Utah Jazz": "UTA",
    "Washington Wizards": "WAS",
}

NBA_ABBR_ALIASES: Dict[str, str] = {
    "GS": "GSW",
    "NY": "NYK",
    "NO": "NOP",
    "SA": "SAS",
    "UTAH": "UTA",
    "WSH": "WAS",
    "BRK": "BKN",
    "PHO": "PHX",
    "CHO": "CHA",
}

NFL_STATS = [
    ("Pass Attempts", "player_pass_attempts", 25.5),
    ("Pass Yards", "player_pass_yds", 225.5),
    ("Pass TDs", "player_pass_tds", 1.5),
    ("Carries (Rush Att)", "player_rush_attempts", 14.5),
    ("Rush Yards", "player_rush_yds", 58.5),
    ("Receptions", "player_receptions", 4.5),
    ("Receiving Yards", "player_reception_yds", 52.5),
]

NBA_STATS = [
    ("Points", "player_points", 20.5),
    ("Rebounds", "player_rebounds", 6.5),
    ("Assists", "player_assists", 5.5),
    ("3-Pointers Made", "player_threes", 2.5),
    ("Pts + Reb + Ast", "player_points_rebounds_assists", 32.5),
    ("Steals", "player_steals", 1.5),
    ("Blocks", "player_blocks", 1.5),
]

SPORT_KEY_MAP = {
    "NFL": "americanfootball_nfl",
    "NBA": "basketball_nba",
}

ESPN_PATH_MAP = {
    "NFL": "football/nfl",
    "NBA": "basketball/nba",
}

NFL_CV_MAP = {
    "Pass Attempts": (0.25, False, "bell"),
    "Carries (Rush Att)": (0.39, False, "bell"),
    "Pass Yards": (0.30, False, "bell"),
    "Rush Yards": (0.56, True, "skew"),  # Workhorse 0.42x / Committee 0.63x override
    "Receiving Yards": (0.64, True, "skew"),
    "Receptions": (0.48, True, "skew"),
    "Pass TDs": (0.68, True, "skew"),
}

NBA_CV_MAP = {
    "Points": (0.36, False, "bell"),
    "Rebounds": (0.40, False, "bell"),
    "Assists": (0.44, False, "bell"),
    "3-Pointers Made": (0.62, True, "skew"),
    "Pts + Reb + Ast": (0.29, False, "bell"),
    "Steals": (0.78, True, "skew"),
    "Blocks": (0.82, True, "skew"),
}

SGP_TEMPLATES = {
    "NFL · QB Pass Yds + WR1 Rec Yds": (
        "Team throws heavily to stay in front or catch up, lifting both passer and top receiver.",
        [
            ("QB Pass Yards Over", "Adds", "Passing volume lifts both the QB and top target together."),
            ("WR1 Receiving Yards Over", "Adds", "Top target captures a steady share of those passing yards."),
        ],
    ),
    "NFL · Two Teammate Rushers": (
        "Run-heavy script still shares a finite pool of team handoffs between two backs.",
        [
            ("RB1 Rush Yards Over", "Hurts", "More work for RB1 directly eats carries from RB2."),
            ("RB2 Rush Yards Over", "Hurts", "Two backs competing for the same handoffs pull against each other."),
        ],
    ),
    "NFL · Favorite RB + Underdog QB": (
        "A comfortable favorite lead forces the underdog to drop back and throw late.",
        [
            ("Favorite RB Rush Yards Over", "Adds", "Second-half clock-killing script feeds extra carries."),
            ("Underdog QB Pass Attempts Over", "Adds", "Trailing script forces higher pass volume."),
        ],
    ),
    "NBA · Star Out Usage Vacuum": (
        "Leading scorer sitting out redistributes shots and ball-handling to healthy teammates.",
        [
            ("Primary Teammate Points Over", "Adds", "More minutes and roughly 11% extra shots per minute when a star sits."),
            ("Secondary Playmaker Assists Over", "Neutral", "Extra touches help, though teammate shooting luck still swings assists."),
        ],
    ),
}

LOG_COLUMNS = [
    "Date",
    "Sport",
    "Matchup",
    "Player",
    "Stat",
    "Side",
    "Line",
    "Platform",
    "Hurdle %",
    "True % Low",
    "True % High",
    "Edge %",
    "Confidence",
    "Verdict",
    "Stake ($)",
    "EV ($)",
    "Closing Pin Fair %",
    "CLV %",
    "Result",
    "Profit ($)",
    "Notes",
]


# =============================================================================
# HELPER FUNCTIONS (PURE ENGLISH, NAME CLEANING, MATH)
# =============================================================================

_PLAYER_SUFFIX_RE = re.compile(r"\s*\([A-Za-z]{2,4}\s*·\s*[A-Za-z0-9/+\- ]+\)\s*$")


def clean_player_name(raw_name: str) -> str:
    """Strip '(TEAM · POS)' display suffix so APIs, logs, and cards get the clean name."""
    if not raw_name:
        return ""
    if raw_name == MANUAL_PLAYER_OPTION:
        return ""
    return _PLAYER_SUFFIX_RE.sub("", raw_name).strip()


def normalize_team_abbr(name_or_abbr: str, sport: str) -> str:
    """Map full team names or alternate abbreviations to a consistent code."""
    s = (name_or_abbr or "").strip()
    if not s:
        return ""
    if sport == "NFL":
        if s in NFL_TEAM_MAP:
            return NFL_TEAM_MAP[s]
        up = s.upper()
        if up in NFL_ABBR_ALIASES:
            return NFL_ABBR_ALIASES[up]
        if up in NFL_STADIUMS:
            return up
        # Fuzzy contains check
        for full, abbr in NFL_TEAM_MAP.items():
            if full.lower() in s.lower() or s.lower() in full.lower():
                return abbr
        return up[:3]
    else:
        if s in NBA_TEAM_MAP:
            return NBA_TEAM_MAP[s]
        up = s.upper()
        if up in NBA_ABBR_ALIASES:
            return NBA_ABBR_ALIASES[up]
        if up in NBA_TEAM_MAP.values():
            return up
        for full, abbr in NBA_TEAM_MAP.items():
            if full.lower() in s.lower() or s.lower() in full.lower():
                return abbr
        return up[:3]


def american_to_implied(odds: float) -> float:
    """Convert American odds (e.g. -110, +135) to raw implied probability (0-1)."""
    if odds == 0:
        return 0.5
    if odds < 0:
        return abs(odds) / (abs(odds) + 100.0)
    return 100.0 / (odds + 100.0)


def power_devig_two_way(over_odds: float, under_odds: float) -> Tuple[float, float]:
    """Remove sportsbook margin using the Power method (balances favorite/longshot bias)."""
    p1 = american_to_implied(over_odds)
    p2 = american_to_implied(under_odds)
    total = p1 + p2
    if total <= 0:
        return 0.5, 0.5
    if abs(total - 1.0) < 1e-6:
        return p1, p2

    lo, hi = 0.25, 4.0
    for _ in range(45):
        mid = (lo + hi) / 2.0
        s = (p1 ** mid) + (p2 ** mid)
        if s > 1.0:
            lo = mid
        else:
            hi = mid
    k = (lo + hi) / 2.0
    fp1 = p1 ** k
    fp2 = p2 ** k
    norm = fp1 + fp2
    if norm <= 0:
        return p1 / total, p2 / total
    return fp1 / norm, fp2 / norm


def kalshi_taker_fee(price: float) -> float:
    """Kalshi taker fee per contract: 0.07 * p * (1 - p)."""
    p = max(0.001, min(0.999, float(price)))
    return 0.07 * p * (1.0 - p)


def kalshi_hurdle(ask_price: float) -> float:
    """Total break-even probability on Kalshi including taker fee."""
    p = max(0.01, min(0.99, float(ask_price)))
    return min(0.995, p + kalshi_taker_fee(p))


def normal_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def prob_over_distribution(line: float, mean: float, cv: float, skewed: bool) -> Tuple[float, float, float]:
    """Return (prob_over, median_est, std_dev) for either bell-curve or right-skewed lognormal."""
    m = max(0.05, float(mean))
    c = max(0.05, float(cv))
    sd = m * c
    if skewed:
        sigma2 = math.log(1.0 + c * c)
        sigma = math.sqrt(sigma2)
        mu = math.log(m) - 0.5 * sigma2
        median_est = math.exp(mu)
        if line <= 0:
            p_over = 0.995
        else:
            z = (math.log(line) - mu) / sigma
            p_over = 1.0 - normal_cdf(z)
    else:
        median_est = m
        z = (line - m) / sd
        p_over = 1.0 - normal_cdf(z)
    return max(0.01, min(0.99, p_over)), median_est, sd


def format_kickoff_short(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        t = dt.datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        # Display in US/Pacific or local-friendly short stamp
        return t.strftime("%b %d · %I:%M %p")
    except Exception:
        return iso_str[:16]


def get_secret_list(names: List[str]) -> List[str]:
    """Collect configured non-empty keys from Streamlit Secrets safely."""
    found: List[str] = []
    try:
        secrets = st.secrets
    except Exception:
        return found
    for key_name in names:
        try:
            val = secrets.get(key_name, "")
        except Exception:
            val = ""
        if isinstance(val, str) and val.strip():
            found.append(val.strip())
    return found


def safe_float(val: Any, default: Optional[float] = None) -> Optional[float]:
    if val is None or val == "":
        return default
    try:
        return float(val)
    except Exception:
        return default


# =============================================================================
# CACHED LIVE API FETCHERS (ALL 6 FEEDS + GAME LOGS)
# =============================================================================

@st.cache_data(ttl=86400, show_spinner=False)
def fetch_sleeper_nfl_players() -> Tuple[Dict[str, Any], str]:
    """Daily-cached Sleeper public NFL player database."""
    url = "https://api.sleeper.app/v1/players/nfl"
    try:
        resp = requests.get(url, timeout=18)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, dict) and len(data) > 500:
                return data, "Live"
        return {}, f"Missing (HTTP {resp.status_code})"
    except Exception:
        return {}, "Missing"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_espn_team_map(sport: str) -> Dict[str, str]:
    """Cache mapping of team abbreviation -> ESPN team ID for NFL or NBA."""
    path = ESPN_PATH_MAP.get(sport, "football/nfl")
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/teams?limit=50"
    mapping: Dict[str, str] = {}
    try:
        resp = requests.get(url, timeout=12)
        if resp.status_code != 200:
            return mapping
        data = resp.json()
        sports_list = data.get("sports", [])
        if not sports_list:
            return mapping
        leagues = sports_list[0].get("leagues", [])
        if not leagues:
            return mapping
        for entry in leagues[0].get("teams", []):
            team = entry.get("team", {})
            tid = str(team.get("id", "")).strip()
            abbr = normalize_team_abbr(team.get("abbreviation", ""), sport)
            display = normalize_team_abbr(team.get("displayName", ""), sport)
            if tid and abbr:
                mapping[abbr] = tid
            if tid and display:
                mapping[display] = tid
    except Exception:
        return mapping
    return mapping


@st.cache_data(ttl=43200, show_spinner=False)
def fetch_espn_team_roster(sport: str, team_abbr: str) -> List[Dict[str, str]]:
    """Fetch active roster for a single team from ESPN's public roster endpoint."""
    norm_abbr = normalize_team_abbr(team_abbr, sport)
    team_map = fetch_espn_team_map(sport)
    tid = team_map.get(norm_abbr, "")
    if not tid:
        return []
    path = ESPN_PATH_MAP.get(sport, "football/nfl")
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/teams/{tid}/roster"
    players: List[Dict[str, str]] = []
    try:
        resp = requests.get(url, timeout=12)
        if resp.status_code != 200:
            return []
        data = resp.json()
        athletes_raw = data.get("athletes", [])
        # ESPN NFL groups athletes inside position buckets; NBA often returns flat list
        flat_items: List[Dict[str, Any]] = []
        for item in athletes_raw:
            if isinstance(item, dict) and "items" in item and isinstance(item["items"], list):
                flat_items.extend(item["items"])
            elif isinstance(item, dict):
                flat_items.append(item)

        seen: set = set()
        for ath in flat_items:
            name = (ath.get("displayName") or ath.get("fullName") or "").strip()
            if not name or name in seen:
                continue
            status_obj = ath.get("status", {})
            status_type = str(status_obj.get("type", "")).lower() if isinstance(status_obj, dict) else ""
            if status_type and status_type not in ("active", ""):
                # Keep injured/active roster players, skip retired/waived if flagged
                if status_type in ("inactive", "free_agent", "retired"):
                    continue
            pos_obj = ath.get("position", {})
            pos = ""
            if isinstance(pos_obj, dict):
                pos = str(pos_obj.get("abbreviation") or pos_obj.get("name") or "").strip().upper()
            if sport == "NFL" and pos not in NFL_SKILL_POSITIONS:
                continue
            seen.add(name)
            players.append({
                "name": name,
                "team": norm_abbr,
                "pos": pos or ("ATH" if sport == "NBA" else ""),
                "label": f"{name} ({norm_abbr} · {pos})" if pos else f"{name} ({norm_abbr})",
                "source": "ESPN",
            })
    except Exception:
        return []
    return players


@st.cache_data(ttl=21600, show_spinner=False)
def get_matchup_players(sport: str, away_team: str, home_team: str) -> Tuple[List[Dict[str, str]], str]:
    """Return sorted active player options filtered strictly to the two matchup teams."""
    away_abbr = normalize_team_abbr(away_team, sport)
    home_abbr = normalize_team_abbr(home_team, sport)
    if not away_abbr or not home_abbr:
        return [], "Missing"

    team_order = {away_abbr: 0, home_abbr: 1}
    results: List[Dict[str, str]] = []
    source_used = "Missing"

    if sport == "NFL":
        sleeper_db, sleeper_status = fetch_sleeper_nfl_players()
        if sleeper_db:
            seen_keys: set = set()
            for pdata in sleeper_db.values():
                if not isinstance(pdata, dict):
                    continue
                raw_team = pdata.get("team")
                if not raw_team:
                    continue
                p_team = normalize_team_abbr(str(raw_team), "NFL")
                if p_team not in team_order:
                    continue
                pos = str(pdata.get("position") or "").strip().upper()
                if pos not in NFL_SKILL_POSITIONS:
                    continue
                # Respect active flag when provided
                if pdata.get("active") is False:
                    continue
                name = (
                    pdata.get("full_name")
                    or f"{pdata.get('first_name', '')} {pdata.get('last_name', '')}".strip()
                )
                name = str(name).strip()
                if not name:
                    continue
                dedupe_key = (p_team, name.lower())
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)
                results.append({
                    "name": name,
                    "team": p_team,
                    "pos": pos,
                    "label": f"{name} ({p_team} · {pos})",
                    "source": "Sleeper",
                })
            if results:
                source_used = "Sleeper"

        # Graceful fallback to ESPN NFL team rosters if Sleeper unavailable/empty
        if not results:
            for abbr in (away_abbr, home_abbr):
                results.extend(fetch_espn_team_roster("NFL", abbr))
            if results:
                source_used = "ESPN (Fallback)"

        results.sort(
            key=lambda x: (
                team_order.get(x["team"], 9),
                NFL_POS_ORDER.get(x["pos"], 9),
                x["name"].lower(),
            )
        )
        return results, source_used

    # NBA: ESPN public team roster endpoint
    for abbr in (away_abbr, home_abbr):
        results.extend(fetch_espn_team_roster("NBA", abbr))
    if results:
        source_used = "ESPN"
    results.sort(
        key=lambda x: (
            team_order.get(x["team"], 9),
            NBA_POS_ORDER.get(x["pos"], 9),
            x["name"].lower(),
        )
    )
    return results, source_used


def fetch_odds_api_matchups(sport: str) -> Tuple[List[Dict[str, Any]], str, str]:
    """Fetch upcoming matchups, spreads, and totals using up to 3 rotating keys."""
    keys = get_secret_list(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3", "ODDS_API_KEY"])
    if not keys:
        return [], "Missing", "No Odds API key set in Streamlit Secrets"

    sport_key = SPORT_KEY_MAP.get(sport, "americanfootball_nfl")
    last_err = "Could not load matchups"
    for idx, key in enumerate(keys, start=1):
        url = (
            f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
            f"?apiKey={key}&regions=us&markets=spreads,totals&oddsFormat=american"
            f"&bookmakers=pinnacle,draftkings,fanduel"
        )
        try:
            resp = requests.get(url, timeout=12)
            if resp.status_code in (401, 403, 429):
                last_err = f"Key {idx} limited (HTTP {resp.status_code})"
                continue
            if resp.status_code != 200:
                last_err = f"HTTP {resp.status_code}"
                continue
            raw_games = resp.json()
            if not isinstance(raw_games, list):
                last_err = "Unexpected response"
                continue
            games: List[Dict[str, Any]] = []
            for g in raw_games:
                home = g.get("home_team", "")
                away = g.get("away_team", "")
                commence = g.get("commence_time", "")
                spread_home: Optional[float] = None
                total_line: Optional[float] = None
                bms = g.get("bookmakers", [])
                # Prefer Pinnacle, then DraftKings, then FanDuel
                bm_sorted = sorted(
                    bms,
                    key=lambda b: {"pinnacle": 0, "draftkings": 1, "fanduel": 2}.get(b.get("key", ""), 9),
                )
                for bm in bm_sorted:
                    for mkt in bm.get("markets", []):
                        mkey = mkt.get("key")
                        if mkey == "spreads" and spread_home is None:
                            for out in mkt.get("outcomes", []):
                                if out.get("name") == home and out.get("point") is not None:
                                    spread_home = float(out["point"])
                        elif mkey == "totals" and total_line is None:
                            for out in mkt.get("outcomes", []):
                                if out.get("point") is not None:
                                    total_line = float(out["point"])
                                    break
                games.append({
                    "id": g.get("id", ""),
                    "away_team": away,
                    "home_team": home,
                    "away_abbr": normalize_team_abbr(away, sport),
                    "home_abbr": normalize_team_abbr(home, sport),
                    "commence_time": commence,
                    "label": f"{away} @ {home} ({format_kickoff_short(commence)})",
                    "spread_home": spread_home,
                    "total": total_line,
                })
            return games, "Live", f"Key {idx} active"
        except Exception:
            last_err = f"Key {idx} timed out"
            continue
    return [], "Missing", last_err


def fetch_odds_api_player_props(
    sport: str,
    event_id: str,
    market_key: str,
    player_name: str,
    target_line: float,
) -> Dict[str, Any]:
    """Pull live two-way Over/Under odds for a specific player & prop using rotating keys."""
    clean_name = clean_player_name(player_name)
    out: Dict[str, Any] = {
        "status": "Missing",
        "tier": "Tier 3 · Missing",
        "book_used": "Missing",
        "line_found": None,
        "line_mismatch": False,
        "over_odds": None,
        "under_odds": None,
        "fair_over": None,
        "fair_under": None,
        "all_books": [],
    }
    if not event_id or not clean_name:
        return out
    keys = get_secret_list(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3", "ODDS_API_KEY"])
    if not keys:
        return out

    sport_key = SPORT_KEY_MAP.get(sport, "americanfootball_nfl")
    target_low = clean_name.lower()

    for key in keys:
        url = (
            f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
            f"?apiKey={key}&regions=us,eu&markets={market_key}&oddsFormat=american"
        )
        try:
            resp = requests.get(url, timeout=12)
            if resp.status_code in (401, 403, 429):
                continue
            if resp.status_code != 200:
                return out
            data = resp.json()
            bookmakers = data.get("bookmakers", [])
            matched_books: List[Dict[str, Any]] = []
            for bm in bookmakers:
                bkey = bm.get("key", "")
                btitle = bm.get("title", bkey)
                for mkt in bm.get("markets", []):
                    if mkt.get("key") != market_key:
                        continue
                    over_price = None
                    under_price = None
                    point_val = None
                    for oc in mkt.get("outcomes", []):
                        desc = str(oc.get("description") or "").lower()
                        if target_low not in desc and desc not in target_low:
                            # Also allow last-name + first-initial fallback if unambiguous
                            parts = target_low.split()
                            if len(parts) < 2 or not (parts[-1] in desc and parts[0][:2] in desc):
                                continue
                        side = str(oc.get("name") or "").lower()
                        pt = safe_float(oc.get("point"))
                        pr = safe_float(oc.get("price"))
                        if pt is None or pr is None:
                            continue
                        if point_val is None or abs(pt - target_line) < abs(point_val - target_line):
                            if side == "over":
                                over_price = pr
                                point_val = pt
                            elif side == "under":
                                under_price = pr
                                point_val = pt
                        elif point_val == pt:
                            if side == "over":
                                over_price = pr
                            elif side == "under":
                                under_price = pr
                    if over_price is not None and under_price is not None and point_val is not None:
                        fo, fu = power_devig_two_way(over_price, under_price)
                        matched_books.append({
                            "key": bkey,
                            "title": btitle,
                            "line": point_val,
                            "over": over_price,
                            "under": under_price,
                            "fair_over": fo,
                            "fair_under": fu,
                        })

            if not matched_books:
                return out

            out["all_books"] = matched_books
            # Tier 1: Pinnacle on exact same line
            pin_exact = [b for b in matched_books if b["key"] == "pinnacle" and abs(b["line"] - target_line) < 0.01]
            if pin_exact:
                b = pin_exact[0]
                out.update({
                    "status": "Live",
                    "tier": "Tier 1 · Pinnacle",
                    "book_used": "Pinnacle",
                    "line_found": b["line"],
                    "line_mismatch": False,
                    "over_odds": b["over"],
                    "under_odds": b["under"],
                    "fair_over": b["fair_over"],
                    "fair_under": b["fair_under"],
                })
                return out

            # Tier 2: DraftKings + FanDuel or 2+ major books on exact line
            exact_major = [
                b for b in matched_books
                if abs(b["line"] - target_line) < 0.01
                and b["key"] in ("draftkings", "fanduel", "betmgm", "caesars", "betrivers", "espnbet")
            ]
            if exact_major:
                avg_o = sum(b["fair_over"] for b in exact_major) / len(exact_major)
                avg_u = sum(b["fair_under"] for b in exact_major) / len(exact_major)
                names = " + ".join(b["title"] for b in exact_major[:3])
                out.update({
                    "status": "Live",
                    "tier": "Tier 2 · Major Books",
                    "book_used": names,
                    "line_found": target_line,
                    "line_mismatch": False,
                    "over_odds": exact_major[0]["over"],
                    "under_odds": exact_major[0]["under"],
                    "fair_over": avg_o,
                    "fair_under": avg_u,
                })
                return out

            # Closest line fallback (flagged as mismatch)
            closest = min(matched_books, key=lambda b: abs(b["line"] - target_line))
            out.update({
                "status": "Line Mismatch",
                "tier": "Tier 2 · Mismatch",
                "book_used": closest["title"],
                "line_found": closest["line"],
                "line_mismatch": abs(closest["line"] - target_line) >= 0.01,
                "over_odds": closest["over"],
                "under_odds": closest["under"],
                "fair_over": closest["fair_over"],
                "fair_under": closest["fair_under"],
            })
            return out
        except Exception:
            continue
    return out


def check_sportsgameodds_status() -> Tuple[str, str]:
    """Ping SportsGameOdds with up to 2 rotating keys."""
    keys = get_secret_list(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2", "SPORTSGAMEODDS_KEY"])
    if not keys:
        return "Missing", "No SportsGameOdds key in Secrets"
    for idx, key in enumerate(keys, start=1):
        try:
            resp = requests.get(
                "https://api.sportsgameodds.com/v2/leagues",
                headers={"X-Api-Key": key},
                timeout=8,
            )
            if resp.status_code in (401, 403, 429):
                continue
            if resp.status_code == 200:
                return "Live", f"Key {idx} active (PrizePicks/Underdog)"
        except Exception:
            continue
    return "Missing", "Keys limited or unavailable"


@st.cache_data(ttl=120, show_spinner=False)
def fetch_kalshi_markets(sport: str, player_filter: str = "") -> Tuple[List[Dict[str, Any]], str]:
    """Fetch Kalshi public markets, strictly filtering out KXMVE combos, None prices, and 0 volume."""
    clean_filter = clean_player_name(player_filter).lower()
    urls = [
        "https://api.elections.kalshi.com/trade-api/v2/markets?status=open&limit=200",
    ]
    rows: List[Dict[str, Any]] = []
    for url in urls:
        try:
            resp = requests.get(url, timeout=10)
            if resp.status_code != 200:
                continue
            data = resp.json()
            markets = data.get("markets", [])
            for m in markets:
                ticker = str(m.get("ticker") or "")
                # Strictly exclude multi-leg / KXMVE combo tickers
                if ticker.upper().startswith("KXMVE") or "KXMVE" in ticker.upper():
                    continue
                yes_ask = m.get("yes_ask")
                no_ask = m.get("no_ask")
                if yes_ask is None and m.get("yes_ask_dollars") is not None:
                    yes_ask = safe_float(m.get("yes_ask_dollars"))
                    if yes_ask is not None:
                        yes_ask = yes_ask * 100.0
                if no_ask is None and m.get("no_ask_dollars") is not None:
                    no_ask = safe_float(m.get("no_ask_dollars"))
                    if no_ask is not None:
                        no_ask = no_ask * 100.0
                # Filter empty None prices
                if yes_ask is None or no_ask is None:
                    continue
                vol = safe_float(m.get("volume"), 0.0) or 0.0
                if vol <= 0:
                    vol = safe_float(m.get("volume_fp"), 0.0) or 0.0
                # Filter zero-volume rows
                if vol <= 0:
                    continue
                title = str(m.get("title") or m.get("subtitle") or ticker)
                if clean_filter:
                    if clean_filter not in title.lower():
                        parts = clean_filter.split()
                        if not (len(parts) >= 2 and parts[-1] in title.lower()):
                            continue
                rows.append({
                    "Ticker": ticker,
                    "Market": title,
                    "Yes Ask (¢)": round(float(yes_ask), 1),
                    "No Ask (¢)": round(float(no_ask), 1),
                    "Volume": int(vol),
                })
            return rows, "Live"
        except Exception:
            continue
    return [], "Missing"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_open_meteo_wind(home_abbr: str) -> Tuple[Optional[float], Optional[float], bool, str]:
    """Fetch live stadium wind (mph) & temp (°F) for NFL home stadium via Open-Meteo."""
    info = NFL_STADIUMS.get(home_abbr.upper())
    if not info:
        return None, None, False, "Missing"
    lat, lon, is_dome = info
    if is_dome:
        return 0.0, 70.0, True, "Live"
    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,wind_speed_10m&temperature_unit=fahrenheit&wind_speed_unit=mph"
    )
    try:
        resp = requests.get(url, timeout=8)
        if resp.status_code != 200:
            return None, None, False, "Missing"
        cur = resp.json().get("current", {})
        wind = safe_float(cur.get("wind_speed_10m"))
        temp = safe_float(cur.get("temperature_2m"))
        if wind is None:
            return None, None, False, "Missing"
        return wind, temp, False, "Live"
    except Exception:
        return None, None, False, "Missing"


@st.cache_data(ttl=300, show_spinner=False)
def fetch_espn_scoreboard(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch live ESPN scoreboard & headline status."""
    path = ESPN_PATH_MAP.get(sport, "football/nfl")
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard"
    games: List[Dict[str, Any]] = []
    try:
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200:
            return [], "Missing"
        data = resp.json()
        for ev in data.get("events", []):
            name = ev.get("shortName") or ev.get("name") or ""
            status_detail = (
                ev.get("status", {}).get("type", {}).get("shortDetail", "")
                if isinstance(ev.get("status"), dict)
                else ""
            )
            games.append({"Game": name, "Status": status_detail})
        return games, "Live"
    except Exception:
        return [], "Missing"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nfl_last10_log(player_name: str, stat_label: str) -> Tuple[Optional[float], int, str]:
    """Pull last 10 NFL games average via nflreadpy (gracefully skipped if unavailable)."""
    clean_name = clean_player_name(player_name)
    if not HAS_NFLREADPY or not clean_name:
        return None, 0, "Missing"
    col_map = {
        "Pass Attempts": "attempts",
        "Pass Yards": "passing_yards",
        "Pass TDs": "passing_tds",
        "Carries (Rush Att)": "carries",
        "Rush Yards": "rushing_yards",
        "Receptions": "receptions",
        "Receiving Yards": "receiving_yards",
    }
    col = col_map.get(stat_label)
    if not col:
        return None, 0, "Missing"
    try:
        df = nflreadpy.load_player_stats()
        if hasattr(df, "to_pandas"):
            df = df.to_pandas()
        name_col = "player_display_name" if "player_display_name" in df.columns else "player_name"
        sub = df[df[name_col].astype(str).str.lower() == clean_name.lower()]
        if sub.empty:
            sub = df[df[name_col].astype(str).str.lower().str.contains(clean_name.lower(), na=False)]
        if sub.empty or col not in sub.columns:
            return None, 0, "Missing"
        sort_cols = [c for c in ("season", "week") if c in sub.columns]
        if sort_cols:
            sub = sub.sort_values(sort_cols)
        last10 = sub[col].dropna().tail(10)
        if last10.empty:
            return None, 0, "Missing"
        return float(last10.mean()), int(len(last10)), "Live"
    except Exception:
        return None, 0, "Missing"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_nba_last10_log(player_name: str, stat_label: str) -> Tuple[Optional[float], Optional[float], int, str]:
    """Pull last 10 (excluding <8 min exits) & season avg via nba_api."""
    clean_name = clean_player_name(player_name)
    if not HAS_NBA_API or not clean_name:
        return None, None, 0, "Missing"
    col_map = {
        "Points": "PTS",
        "Rebounds": "REB",
        "Assists": "AST",
        "3-Pointers Made": "FG3M",
        "Steals": "STL",
        "Blocks": "BLK",
    }
    try:
        matches = nba_static_players.find_players_by_full_name(clean_name)
        if not matches:
            return None, None, 0, "Missing"
        pid = matches[0]["id"]
        gl = playergamelog.PlayerGameLog(player_id=pid, timeout=10)
        df = gl.get_data_frames()[0]
        if df.empty:
            return None, None, 0, "Missing"
        if "MIN" in df.columns:
            df = df[pd.to_numeric(df["MIN"], errors="coerce").fillna(0) >= 8]
        if df.empty:
            return None, None, 0, "Missing"
        if stat_label == "Pts + Reb + Ast":
            series = df["PTS"] + df["REB"] + df["AST"]
        else:
            col = col_map.get(stat_label)
            if not col or col not in df.columns:
                return None, None, 0, "Missing"
            series = pd.to_numeric(df[col], errors="coerce").dropna()
        if series.empty:
            return None, None, 0, "Missing"
        return float(series.head(10).mean()), float(series.mean()), int(min(10, len(series))), "Live"
    except Exception:
        return None, None, 0, "Missing"


# =============================================================================
# SESSION STATE INIT
# =============================================================================

if "bet_log" not in st.session_state:
    st.session_state.bet_log = pd.DataFrame(columns=LOG_COLUMNS)

if "bankroll_total" not in st.session_state:
    st.session_state.bankroll_total = 20.00
if "std_play" not in st.session_state:
    st.session_state.std_play = 0.50
if "strong_play" not in st.session_state:
    st.session_state.strong_play = 1.00
if "daily_cap" not in st.session_state:
    st.session_state.daily_cap = 2.50
if "sgp_legs" not in st.session_state:
    st.session_state.sgp_legs = [
        {"player": "", "stat": "Pass Yards Over", "label": "Adds", "reason": "", "same_game": True},
        {"player": "", "stat": "Receiving Yards Over", "label": "Adds", "reason": "", "same_game": True},
    ]


def compute_daily_staked() -> float:
    df = st.session_state.bet_log
    if df.empty:
        return 0.0
    today = dt.date.today().isoformat()
    sub = df[df["Date"].astype(str).str.startswith(today)]
    return float(pd.to_numeric(sub["Stake ($)"], errors="coerce").fillna(0.0).sum())


# =============================================================================
# TOP FEED STATUS CHECK (ONE COLLAPSED PILL IN HEADER)
# =============================================================================

def check_all_feeds_summary(sport: str) -> Dict[str, Tuple[str, str]]:
    odds_games, odds_st, odds_note = fetch_odds_api_matchups(sport)
    sgo_st, sgo_note = check_sportsgameodds_status()
    _, kalshi_st = fetch_kalshi_markets(sport)
    _, _, _, weather_st = fetch_open_meteo_wind("BAL" if sport == "NFL" else "KC")
    _, espn_st = fetch_espn_scoreboard(sport)
    sleeper_db, sleeper_st = fetch_sleeper_nfl_players()
    return {
        "The Odds API": (odds_st, odds_note),
        "SportsGameOdds": (sgo_st, sgo_note),
        "Kalshi Public": (kalshi_st, "Filters out combo & zero-volume rows"),
        "Open-Meteo Wind": (weather_st, "NFL stadium wind & dome check"),
        "ESPN Live": (espn_st, "Scoreboards, injuries & NBA/NFL rosters"),
        "Sleeper NFL": (sleeper_st, f"{len(sleeper_db):,} players cached daily" if sleeper_db else "Falls back to ESPN rosters"),
    }


active_sport_peek = st.session_state.get("slip_sport", "NFL")
feeds_map = check_all_feeds_summary(active_sport_peek)
live_count = sum(1 for st_val, _ in feeds_map.values() if st_val == "Live")
pill_cls = "feed-pill-ok" if live_count >= 5 else "feed-pill-warn"

st.markdown(
    f"""
    <div class="top-header">
      <div class="top-title-wrap">
        <span class="top-title">Prop Analyst</span>
        <span class="ver-badge">v2.2</span>
      </div>
      <div class="feed-pill {pill_cls}">
        <span class="feed-dot"></span>{live_count}/6 Feeds Live
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander(f"Feed details ({live_count}/6 live)", expanded=False):
    rows_html = []
    for fname, (fstat, fnote) in feeds_map.items():
        color = "#10b981" if fstat == "Live" else "#f59e0b"
        rows_html.append(
            f'<div class="feed-row">'
            f'<div><b>{fname}</b> <span style="color:#94a3b8;font-size:0.75rem;">— {fnote}</span></div>'
            f'<span style="color:{color};font-weight:700;">{fstat}</span>'
            f'</div>'
        )
    st.markdown("".join(rows_html), unsafe_allow_html=True)
    if st.button("Refresh live feeds", key="btn_refresh_feeds"):
        st.cache_data.clear()
        st.rerun()


# =============================================================================
# TABS (SHORT PHONE-FRIENDLY LABELS)
# =============================================================================

tab_slip, tab_slate, tab_feed, tab_log = st.tabs(["Slip", "Slate & SGP", "Live Feed", "Log"])


# =============================================================================
# TAB 1: SLIP (BET SLIP + LIVE ROSTER DROPDOWN + HERO VERDICT + DRAWERS)
# =============================================================================

with tab_slip:
    # Sport selector
    sport = st.selectbox("Sport", ["NFL", "NBA"], key="slip_sport")
    stat_options = NFL_STATS if sport == "NFL" else NBA_STATS
    stat_labels = [s[0] for s in stat_options]
    stat_market_lookup = {s[0]: s[1] for s in stat_options}
    stat_default_line = {s[0]: s[2] for s in stat_options}

    # Live matchups dropdown from The Odds API
    games_list, games_status, _ = fetch_odds_api_matchups(sport)
    matchup_options = [g["label"] for g in games_list] + [MANUAL_MATCHUP_OPTION]
    selected_matchup_label = st.selectbox(
        "Matchup",
        matchup_options,
        key="slip_matchup",
        help="Auto-fills spread, game total, home team, and filters the player dropdown to just the two teams playing.",
    )

    selected_game: Optional[Dict[str, Any]] = None
    for g in games_list:
        if g["label"] == selected_matchup_label:
            selected_game = g
            break

    is_manual_matchup = selected_game is None
    away_abbr = selected_game["away_abbr"] if selected_game else ""
    home_abbr = selected_game["home_abbr"] if selected_game else ""
    event_id = selected_game["id"] if selected_game else ""

    # -------------------------------------------------------------------------
    # NEW v2.2: LIVE PLAYER DROPDOWN FILTERED STRICTLY TO THE 2 MATCHUP TEAMS
    # -------------------------------------------------------------------------
    roster_players: List[Dict[str, str]] = []
    roster_source = "Missing"
    if not is_manual_matchup:
        roster_players, roster_source = get_matchup_players(sport, away_abbr, home_abbr)

    player_raw_selection = ""
    player_name = ""

    if not is_manual_matchup and roster_players:
        dropdown_options = [p["label"] for p in roster_players] + [MANUAL_PLAYER_OPTION]
        # Reset safely if user switched matchups and old selection isn't present
        if st.session_state.get("slip_player_dd") not in dropdown_options:
            st.session_state["slip_player_dd"] = dropdown_options[0]
        player_raw_selection = st.selectbox(
            "Player",
            dropdown_options,
            key="slip_player_dd",
            help=(
                f"Active players filtered strictly to {away_abbr} & {home_abbr} "
                f"(source: {roster_source}). Choose '{MANUAL_PLAYER_OPTION}' to type any name."
            ),
        )
        if player_raw_selection == MANUAL_PLAYER_OPTION:
            player_name = st.text_input(
                "Type player name",
                placeholder="e.g., Lamar Jackson or Jayson Tatum",
                key="slip_player_manual",
            ).strip()
        else:
            player_name = clean_player_name(player_raw_selection)
    else:
        if not is_manual_matchup and not roster_players:
            st.caption(
                f"Could not load live rosters for {away_abbr} / {home_abbr} right now — "
                "type the player name below (no fake players added)."
            )
        player_name = st.text_input(
            "Player",
            placeholder="e.g., Lamar Jackson or Jayson Tatum",
            key="slip_player_manual",
        ).strip()

    # Keep clean stripped name guaranteed for all downstream feeds
    player_name = clean_player_name(player_name)

    # Stat, Side, Line
    c_stat, c_side = st.columns([1.4, 0.8])
    with c_stat:
        stat_label = st.selectbox("Stat", stat_labels, key="slip_stat")
    with c_side:
        side = st.selectbox("Side", ["Over", "Under"], key="slip_side")

    c_line, c_plat = st.columns([1, 1.2])
    with c_line:
        line = st.number_input(
            "Line",
            min_value=0.0,
            max_value=600.0,
            value=float(stat_default_line.get(stat_label, 20.5)),
            step=0.5,
            key="slip_line",
        )
    with c_plat:
        platform = st.selectbox(
            "Platform",
            ["Kalshi", "PrizePicks", "Underdog Fantasy"],
            key="slip_platform",
        )

    # Platform break-even hurdle input
    platform_note = ""
    if platform == "Kalshi":
        ask_price = st.number_input(
            "Kalshi Ask ($)",
            min_value=0.01,
            max_value=0.99,
            value=0.50,
            step=0.01,
            format="%.2f",
            key="slip_kalshi_ask",
        )
        fee = kalshi_taker_fee(ask_price)
        hurdle = kalshi_hurdle(ask_price)
        platform_note = f"Ask ${ask_price:.2f} + fee ${fee:.3f} = {hurdle * 100:.1f}% break-even"
        st.caption(platform_note)
    elif platform == "PrizePicks":
        pp_mode = st.selectbox(
            "Entry Type",
            [
                "5-Pick Flex (~54.34%)",
                "6-Pick Flex (~54.21%)",
                "2-Pick Power (~57.74%)",
                "Custom %",
            ],
            key="slip_pp_mode",
        )
        if pp_mode.startswith("5-Pick"):
            hurdle = 0.5434
        elif pp_mode.startswith("6-Pick"):
            hurdle = 0.5421
        elif pp_mode.startswith("2-Pick"):
            hurdle = 0.5774
        else:
            hurdle = st.number_input("Custom Hurdle (%)", 40.0, 75.0, 54.34, 0.1, key="slip_pp_custom") / 100.0
    else:
        ud_mode = st.selectbox(
            "Entry Type",
            ["Standard 5-Pick (~54.95%)", "Discounted / Custom %"],
            key="slip_ud_mode",
        )
        if ud_mode.startswith("Standard"):
            hurdle = 0.5495
        else:
            hurdle = st.number_input("Custom Hurdle (%)", 40.0, 75.0, 54.95, 0.1, key="slip_ud_custom") / 100.0

    # -------------------------------------------------------------------------
    # AUTO-FETCH LIVE ODDS, GAME LOGS & WEATHER BEHIND THE SCENES
    # -------------------------------------------------------------------------
    market_key = stat_market_lookup[stat_label]
    sharp_res = fetch_odds_api_player_props(sport, event_id, market_key, player_name, line) if (event_id and player_name) else {
        "status": "Missing",
        "tier": "Tier 3 · Missing",
        "book_used": "Missing",
        "line_found": None,
        "line_mismatch": False,
        "over_odds": None,
        "under_odds": None,
        "fair_over": None,
        "fair_under": None,
        "all_books": [],
    }

    auto_wind_mph: Optional[float] = None
    auto_temp_f: Optional[float] = None
    auto_dome = False
    weather_status = "Missing"
    if sport == "NFL" and home_abbr:
        auto_wind_mph, auto_temp_f, auto_dome, weather_status = fetch_open_meteo_wind(home_abbr)

    # Free game logs (strictly clean player name)
    log_last10: Optional[float] = None
    log_season: Optional[float] = None
    log_games_n = 0
    if player_name:
        if sport == "NFL":
            log_last10, log_games_n, _ = fetch_nfl_last10_log(player_name, stat_label)
        else:
            log_last10, log_season, log_games_n, _ = fetch_nba_last10_log(player_name, stat_label)

    # Auto-fill defaults for Step 3
    default_spread = (
        float(selected_game["spread_home"])
        if (selected_game and selected_game.get("spread_home") is not None)
        else -2.5
    )
    default_total = (
        float(selected_game["total"])
        if (selected_game and selected_game.get("total") is not None)
        else (45.5 if sport == "NFL" else 224.5)
    )
    default_home = selected_game["home_team"] if selected_game else ""

    # Read session overrides if user opened drawers and edited values
    team_spread = float(st.session_state.get("step3_spread_val", default_spread))
    game_total = float(st.session_state.get("step3_total_val", default_total))
    rb_role = st.session_state.get("step4_rb_role", "Overall (0.56×)")
    manual_proj = st.session_state.get("step2_manual_proj", 0.0)
    use_manual_proj = bool(st.session_state.get("step2_use_manual_proj", False))
    opening_line = st.session_state.get("step1_open_line", float(line))

    # Build baseline projection from live log (if available) or user input
    base_proj: Optional[float] = None
    proj_source = "Missing"
    if use_manual_proj and manual_proj > 0:
        base_proj = float(manual_proj)
        proj_source = "Manual"
    elif sport == "NBA" and log_last10 is not None and log_season is not None:
        # Circles Off inspired 75/25 minutes + 50/50 repeatable volume blend proxy
        base_proj = 0.55 * log_last10 + 0.45 * log_season
        proj_source = f"NBA log ({log_games_n}g)"
    elif log_last10 is not None:
        base_proj = float(log_last10)
        proj_source = f"Last {log_games_n} games"

    # Mild Step 3 adjustments (capped ±5% per real factor, no double-counting Pinnacle)
    adj_pct = 0.0
    adj_notes: List[str] = []
    implied_team_total = (game_total / 2.0) - (team_spread / 2.0)
    if sport == "NFL":
        if implied_team_total >= 26.0 and stat_label in ("Pass Yards", "Pass TDs", "Receiving Yards"):
            adj_pct += 0.02
            adj_notes.append("+2% high implied team total")
        if auto_wind_mph is not None and not auto_dome and auto_wind_mph >= 15.0:
            if stat_label in ("Pass Yards", "Pass Attempts", "Pass TDs", "Receiving Yards"):
                adj_pct -= 0.03
                adj_notes.append(f"-3% strong wind ({auto_wind_mph:.0f} mph)")
            elif stat_label in ("Carries (Rush Att)", "Rush Yards"):
                adj_pct += 0.02
                adj_notes.append(f"+2% windy run script ({auto_wind_mph:.0f} mph)")
    else:
        if abs(team_spread) >= 11.5:
            adj_pct -= 0.03
            adj_notes.append("-3% blowout risk (11.5+ spread)")
        if st.session_state.get("step3_b2b", False):
            adj_pct -= 0.02
            adj_notes.append("-2% back-to-back fatigue")

    # Apply Step 2 NBA leading-scorer-out adjustment if toggled
    if sport == "NBA" and st.session_state.get("step2_star_out", False):
        adj_pct += 0.04
        adj_notes.append("+4% star out usage boost")

    adj_proj = base_proj * (1.0 + max(-0.08, min(0.08, adj_pct))) if base_proj is not None else None

    # Distribution math (Step 4)
    if sport == "NFL":
        cv, is_skewed, shape_label = NFL_CV_MAP.get(stat_label, (0.40, False, "bell"))
        if stat_label == "Rush Yards":
            if rb_role.startswith("Workhorse"):
                cv = 0.42
            elif rb_role.startswith("Committee"):
                cv = 0.63
            else:
                cv = 0.56
    else:
        cv, is_skewed, shape_label = NBA_CV_MAP.get(stat_label, (0.40, False, "bell"))

    model_prob_over: Optional[float] = None
    model_median: Optional[float] = None
    model_sd: Optional[float] = None
    if adj_proj is not None:
        model_prob_over, model_median, model_sd = prob_over_distribution(line, adj_proj, cv, is_skewed)

    # Blend sharp market anchor (60% weight) + model when both exist
    sharp_fair_side: Optional[float] = None
    if sharp_res["fair_over"] is not None:
        sharp_fair_side = sharp_res["fair_over"] if side == "Over" else sharp_res["fair_under"]

    model_prob_side: Optional[float] = None
    if model_prob_over is not None:
        model_prob_side = model_prob_over if side == "Over" else (1.0 - model_prob_over)

    # Market sanity check (>8% gap between model and sharp market)
    market_gap = (
        abs(model_prob_side - sharp_fair_side)
        if (model_prob_side is not None and sharp_fair_side is not None)
        else 0.0
    )
    sanity_flag = market_gap > 0.08

    # Compute Estimated True % Range & Confidence
    true_low: Optional[float] = None
    true_high: Optional[float] = None
    confidence = "Low"
    if sharp_fair_side is not None and model_prob_side is not None:
        mid_true = 0.60 * sharp_fair_side + 0.40 * model_prob_side
        half_width = 0.025 if sharp_res["tier"].startswith("Tier 1") else 0.038
        true_low = max(0.01, mid_true - half_width)
        true_high = min(0.99, mid_true + half_width)
        confidence = "High" if (sharp_res["tier"].startswith("Tier 1") and not sanity_flag) else "Medium"
    elif sharp_fair_side is not None:
        half_width = 0.025 if sharp_res["tier"].startswith("Tier 1") else 0.04
        true_low = max(0.01, sharp_fair_side - half_width)
        true_high = min(0.99, sharp_fair_side + half_width)
        confidence = "High" if sharp_res["tier"].startswith("Tier 1") else "Medium"
    elif model_prob_side is not None:
        true_low = max(0.01, model_prob_side - 0.05)
        true_high = min(0.99, model_prob_side + 0.05)
        confidence = "Low"

    # Flip-side edge check
    opp_edge: Optional[float] = None
    if true_high is not None:
        opp_true_low = max(0.01, 1.0 - true_high)
        opp_edge = opp_true_low - hurdle

    edge_low = (true_low - hurdle) if true_low is not None else None

    # Verdict logic
    if not player_name or true_low is None:
        verdict = "MISSING DATA"
        v_cls = "verdict-amber"
        vb_cls = "v-badge-amber"
        edge_cls = "mini-v-amber"
        reason_line = (
            "Pick a player and check sharp odds below before making a call — "
            "nothing is guessed."
        )
        biggest_risk = "Key sharp odds or game-log numbers are missing."
    elif edge_low is not None and edge_low >= 0.02:
        verdict = "PLAY"
        v_cls = "verdict-play"
        vb_cls = "v-badge-play"
        edge_cls = "mini-v-green"
        reason_line = f"Low-end true chance clears the {platform} hurdle by {edge_low * 100:.1f}%."
        biggest_risk = (
            "Model disagrees sharply with the market — ask what the market knows first."
            if sanity_flag
            else ("Line mismatch between book and slip." if sharp_res["line_mismatch"] else "Normal single-game stat swing.")
        )
    elif opp_edge is not None and opp_edge >= 0.02:
        flip_side = "Under" if side == "Over" else "Over"
        verdict = f"FLIP TO {flip_side.upper()}?"
        v_cls = "verdict-amber"
        vb_cls = "v-badge-amber"
        edge_cls = "mini-v-amber"
        reason_line = f"The {side} misses the hurdle, but the {flip_side} side looks worth a look."
        biggest_risk = "Confirm the opposite side price before placing anything."
    else:
        verdict = "PASS"
        v_cls = "verdict-pass"
        vb_cls = "v-badge-pass"
        edge_cls = "mini-v-slate"
        reason_line = "Not enough edge over the break-even hurdle right now."
        biggest_risk = (
            "Sharp line gap exceeds 8% — check injury news."
            if sanity_flag
            else "Fees and book margin eat up the slim edge."
        )

    # Bankroll sizing
    sizing_mode = st.session_state.get("sizing_mode", "Fixed Tiered ($0.50 / $1.00)")
    bankroll_total = float(st.session_state.bankroll_total)
    std_play = float(st.session_state.std_play)
    strong_play = float(st.session_state.strong_play)
    daily_cap = float(st.session_state.daily_cap)
    daily_used = compute_daily_staked()
    remaining_cap = max(0.0, daily_cap - daily_used)

    rec_stake = 0.0
    if verdict == "PLAY":
        if sizing_mode.startswith("Fixed"):
            rec_stake = strong_play if (confidence == "High" and (edge_low or 0) >= 0.04) else std_play
        else:
            # Conservative quarter-Kelly
            p_win = true_low or 0.5
            b_odds = (1.0 - hurdle) / max(0.01, hurdle)
            full_k = max(0.0, (p_win * b_odds - (1.0 - p_win)) / max(0.01, b_odds))
            rec_stake = round(bankroll_total * min(0.05, 0.25 * full_k), 2)
        rec_stake = min(rec_stake, remaining_cap)

    ev_dollars = 0.0
    if rec_stake > 0 and true_low is not None and hurdle > 0:
        payout_mult = 1.0 / hurdle
        ev_dollars = rec_stake * (true_low * payout_mult - 1.0)

    # -------------------------------------------------------------------------
    # HERO VERDICT CARD (RIGHT BELOW THE SLIP, TIGHT 2x3 MINI-GRID)
    # -------------------------------------------------------------------------
    true_str = f"{true_low * 100:.0f}–{true_high * 100:.0f}%" if (true_low is not None and true_high is not None) else "Missing"
    edge_str = f"{edge_low * 100:+.1f}%" if edge_low is not None else "Missing"
    stake_str = f"${rec_stake:.2f}" if verdict == "PLAY" else "$0.00"
    ev_str = f"${ev_dollars:+.2f}" if verdict == "PLAY" else "$0.00"
    anchor_short = sharp_res["tier"].replace("Tier 1 · ", "T1 ").replace("Tier 2 · ", "T2 ").replace("Tier 3 · ", "T3 ")

    display_player = player_name if player_name else "Select a player"
    st.markdown(
        f"""
        <div class="verdict-card {v_cls}">
          <div class="verdict-top">
            <span class="v-badge {vb_cls}">{verdict}</span>
            <span class="conf-pill">Confidence: {confidence}</span>
          </div>
          <div class="verdict-player">{display_player} · {side} {line:g} {stat_label}</div>
          <div class="verdict-sub">{platform} · {reason_line}</div>
          <div class="mini-grid">
            <div class="mini-cell">
              <div class="mini-k">Hurdle</div>
              <div class="mini-v">{hurdle * 100:.1f}%</div>
            </div>
            <div class="mini-cell">
              <div class="mini-k">True %</div>
              <div class="mini-v">{true_str}</div>
            </div>
            <div class="mini-cell">
              <div class="mini-k">Edge</div>
              <div class="mini-v {edge_cls}">{edge_str}</div>
            </div>
            <div class="mini-cell">
              <div class="mini-k">Stake</div>
              <div class="mini-v">{stake_str}</div>
            </div>
            <div class="mini-cell">
              <div class="mini-k">$ EV</div>
              <div class="mini-v {edge_cls}">{ev_str}</div>
            </div>
            <div class="mini-cell">
              <div class="mini-k">Anchor</div>
              <div class="mini-v" style="font-size:0.78rem;">{anchor_short}</div>
            </div>
          </div>
          <div class="risk-strip"><b>Biggest risk:</b> {biggest_risk}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if sanity_flag:
        st.warning(
            f"Market Sanity Check: your estimate and the sharp line differ by "
            f"{market_gap * 100:.1f}% (>8%). Pause and ask: what does the market know that I don't?"
        )

    # Save Pick to Log (always strips '(TEAM · POS)')
    if st.button("Save pick to log", type="primary", use_container_width=True, key="btn_save_pick"):
        clean_save_name = clean_player_name(player_name)
        if not clean_save_name:
            st.warning("Pick or type a player first before saving to the log.")
        else:
            new_row = {
                "Date": dt.date.today().isoformat(),
                "Sport": sport,
                "Matchup": selected_matchup_label if not is_manual_matchup else "Manual",
                "Player": clean_save_name,
                "Stat": stat_label,
                "Side": side,
                "Line": float(line),
                "Platform": platform,
                "Hurdle %": round(hurdle * 100.0, 2),
                "True % Low": round(true_low * 100.0, 1) if true_low is not None else None,
                "True % High": round(true_high * 100.0, 1) if true_high is not None else None,
                "Edge %": round(edge_low * 100.0, 1) if edge_low is not None else None,
                "Confidence": confidence,
                "Verdict": verdict,
                "Stake ($)": round(rec_stake, 2),
                "EV ($)": round(ev_dollars, 2),
                "Closing Pin Fair %": None,
                "CLV %": None,
                "Result": "Pending",
                "Profit ($)": 0.0,
                "Notes": "",
            }
            st.session_state.bet_log = pd.concat(
                [st.session_state.bet_log, pd.DataFrame([new_row])],
                ignore_index=True,
            )
            st.success(f"Saved {clean_save_name} ({side} {line:g} {stat_label}) to Log.")

    # -------------------------------------------------------------------------
    # CLOSED TAP-TO-OPEN DRAWERS (HEAVY MATH RUNS AUTOMATICALLY BEHIND SCENES)
    # -------------------------------------------------------------------------
    with st.expander("Step 1 · Sharp Odds & Line Movement", expanded=False):
        st.write(f"**Anchor:** {sharp_res['tier']} ({sharp_res['book_used']})")
        if sharp_res["fair_over"] is not None:
            st.write(
                f"Book line: **{sharp_res['line_found']}** | "
                f"Over {sharp_res['over_odds']:+.0f} / Under {sharp_res['under_odds']:+.0f} → "
                f"Fair Over **{sharp_res['fair_over'] * 100:.1f}%** / Under **{sharp_res['fair_under'] * 100:.1f}%**"
            )
            if sharp_res["line_mismatch"]:
                st.warning("Book line doesn't match the line on your slip. Double-check before playing.")
        else:
            st.write("Two-way sharp odds on this exact line are **Missing** right now.")
        if float(line).is_integer():
            st.caption("Whole-number line: watch for push risk (ties refund instead of win/lose).")
        op_line = st.number_input("Opening line (track movement)", 0.0, 600.0, float(line), 0.5, key="step1_open_line")
        diff_line = float(line) - float(op_line)
        if abs(diff_line) >= 0.5:
            direction = "up" if diff_line > 0 else "down"
            st.write(f"Line moved **{direction} by {abs(diff_line):g}** since opening.")

    with st.expander("Step 2 · Role & Usage Check", expanded=False):
        if proj_source != "Missing" and base_proj is not None:
            st.write(f"**Auto baseline ({proj_source}):** {base_proj:.1f} {stat_label}")
        else:
            st.write("Free game-log baseline is **Missing** for this player right now.")

        use_man = st.checkbox("Override baseline with my own projection", value=False, key="step2_use_manual_proj")
        if use_man:
            st.number_input("Your projected stat average", 0.0, 500.0, float(line), 0.5, key="step2_manual_proj")

        if sport == "NFL":
            st.caption(
                "Floors to check: QB ≥ 25 attempts · RB ≥ 10 carries · WR/TE ≥ 4 targets. "
                "Also glance at snap share, rush share, route share, target share, and red-zone looks."
            )
        else:
            st.caption(
                "NBA Circles Off method: blend **75% last 10 / 25% season** minutes, "
                "**50% last 10 / 50% season** shot attempts per minute, and do **not** chase hot last-10 3P% "
                "(regresses toward full season + half-weight last season + league-average cushion: 100 2s, 200 3s, 25 FTs)."
            )
            st.checkbox("Leading scorer out 5+ games (+~1.7 min / +11% shots/min boost)", key="step2_star_out")

    with st.expander("Step 3 · Game Script & Wind", expanded=False):
        c_sp, c_tot = st.columns(2)
        with c_sp:
            st.number_input("Home team spread", -30.0, 30.0, default_spread, 0.5, key="step3_spread_val")
        with c_tot:
            st.number_input("Game total (O/U)", 25.0, 270.0, default_total, 0.5, key="step3_total_val")
        st.text_input("Home team", value=default_home, disabled=not is_manual_matchup, key="step3_home_view")
        st.write(f"**Implied team total:** {implied_team_total:.1f}" + (" (vs ~22.5 NFL avg)" if sport == "NFL" else ""))
        if sport == "NFL":
            if auto_dome:
                st.write("**Stadium weather:** Dome / indoor (no wind impact).")
            elif auto_wind_mph is not None:
                wind_flag = " — strong wind!" if auto_wind_mph >= 15 else ""
                st.write(f"**Stadium weather:** {auto_wind_mph:.1f} mph wind, {auto_temp_f:.0f}°F{wind_flag}")
            else:
                st.write("**Stadium weather:** Missing.")
        else:
            st.checkbox("Back-to-back game (0 days rest)", key="step3_b2b")
            if abs(team_spread) >= 11.5:
                st.warning("Large spread (11.5+): blowout could trim 4th-quarter starter minutes.")
        if adj_notes:
            st.write("**Active adjustments:** " + " · ".join(adj_notes))
        else:
            st.caption("Keeping adjustments modest (±1% to ±5% per real factor) so we don't double-count sharp odds.")

    with st.expander("Step 4 · Range, Skew & Alternate Ladder", expanded=False):
        if sport == "NFL" and stat_label == "Rush Yards":
            st.selectbox(
                "RB role volatility",
                ["Overall (0.56×)", "Workhorse (0.42×)", "Committee (0.63×)"],
                key="step4_rb_role",
            )
        skew_text = "Right-skewed (boom games pull average above typical game)" if is_skewed else "Bell-curve shape"
        st.write(f"**Spread multiplier:** {cv:.2f}× · **{skew_text}**")
        if adj_proj is not None and model_median is not None and model_sd is not None:
            st.write(
                f"**Mean:** {adj_proj:.1f} vs **Median (typical game):** {model_median:.1f} · "
                f"**Typical swing (±):** {model_sd:.1f}"
            )
            st.caption("Alternate-Line Ladder (estimated true Over % / Under %):")
            step_sz = 10.0 if "Yards" in stat_label else (5.0 if stat_label == "Pass Attempts" else 1.0)
            ladder_rows = []
            for mult in (-2, -1, 0, 1, 2):
                alt_ln = max(0.5, round((line + mult * step_sz) * 2) / 2)
                po, _, _ = prob_over_distribution(alt_ln, adj_proj, cv, is_skewed)
                ladder_rows.append({
                    "Line": alt_ln,
                    "Over %": f"{po * 100:.1f}%",
                    "Under %": f"{(1 - po) * 100:.1f}%",
                })
            st.dataframe(pd.DataFrame(ladder_rows), hide_index=True, use_container_width=True)
            st.caption(
                "Volume vs. Efficiency: touches/minutes/attempts are far steadier than yards-per-attempt "
                "or 3-point shooting percentage."
            )
        else:
            st.write("Add a baseline in Step 2 (or wait for free game logs) to see the Mean vs. Median ladder.")

    with st.expander("Bankroll & Sizing", expanded=False):
        st.selectbox(
            "Sizing style",
            ["Fixed Tiered ($0.50 / $1.00)", "Conservative Kelly (%)"],
            key="sizing_mode",
        )
        b1, b2 = st.columns(2)
        with b1:
            st.session_state.bankroll_total = st.number_input(
                "Total bankroll ($)", 1.0, 100000.0, float(st.session_state.bankroll_total), 1.0
            )
            st.session_state.std_play = st.number_input(
                "Standard play ($)", 0.10, 5000.0, float(st.session_state.std_play), 0.25
            )
        with b2:
            st.session_state.strong_play = st.number_input(
                "Strong play ($)", 0.10, 10000.0, float(st.session_state.strong_play), 0.25
            )
            st.session_state.daily_cap = st.number_input(
                "Daily cap ($)", 0.50, 20000.0, float(st.session_state.daily_cap), 0.50
            )
        st.caption(f"Used today: **${daily_used:.2f}** of **${st.session_state.daily_cap:.2f}** daily cap.")

    # 3 Short Questions missing-data panel
    if verdict == "MISSING DATA" or sharp_res["status"] == "Missing":
        with st.expander("Missing data? 3 quick spot-check questions", expanded=(verdict == "MISSING DATA")):
            st.markdown(
                f"""
                1. **What is the two-way Over/Under on this exact line ({line:g})?**
                   Spot-check Pinnacle or major books on **Betwatch.io**, **WagerWise**, **PropCruncher**, **OddsPortal**, **SportsGameOdds**, or **The Odds API**.
                2. **Any late injury, snap-count, or minutes-limit news?**
                   Confirm active status before trusting a season average.
                3. **Did the line move from open?**
                   If it jumped 1.5+ points toward one side, note that in Step 1 before placing.
                """
            )


# =============================================================================
# TAB 2: SLATE & SGP (UPCOMING GAMES + STEP 6 PARLAY CALCULATOR)
# =============================================================================

with tab_slate:
    st.markdown('<div class="sb-label">Today\'s Live Slate</div>', unsafe_allow_html=True)
    slate_games, slate_status, _ = fetch_odds_api_matchups(sport)
    if slate_games:
        rows = []
        for g in slate_games[:12]:
            w_txt = "—"
            if sport == "NFL":
                wm, _, is_d, _ = fetch_open_meteo_wind(g["home_abbr"])
                w_txt = "Dome" if is_d else (f"{wm:.0f} mph" if wm is not None else "Missing")
            rows.append({
                "Matchup": f"{g['away_abbr']} @ {g['home_abbr']}",
                "Time": format_kickoff_short(g["commence_time"]),
                "Spread": g["spread_home"] if g["spread_home"] is not None else "—",
                "Total": g["total"] if g["total"] is not None else "—",
                "Wind": w_txt if sport == "NFL" else "Indoor",
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        st.info("Live slate matchups are Missing right now. Check the Live Feed tab for feed status.")

    st.markdown('<div class="sb-label" style="margin-top:0.85rem;">Step 6 · Same-Game Parlay / 5-Leg Check</div>', unsafe_allow_html=True)
    st.caption(
        "Skipped lightly for single-leg plays. **No Filler Leans:** never add a weak leg or let a parlay rescue a losing single."
    )

    tpl_choice = st.selectbox("Correlation template", ["Custom"] + list(SGP_TEMPLATES.keys()), key="sgp_tpl")
    if tpl_choice != "Custom":
        script_default, tpl_legs = SGP_TEMPLATES[tpl_choice]
        if st.button("Load template legs", key="btn_load_tpl"):
            st.session_state.sgp_script = script_default
            st.session_state.sgp_legs = [
                {"player": "", "stat": st_l, "label": lab, "reason": rsn, "same_game": True}
                for st_l, lab, rsn in tpl_legs
            ]
            st.rerun()

    sgp_script = st.text_input(
        "1-sentence game script",
        value=st.session_state.get("sgp_script", ""),
        placeholder="e.g., Close shootout keeps both quarterbacks throwing into the 4th quarter.",
        key="sgp_script",
    )

    if len(st.session_state.sgp_legs) < 5:
        if st.button("+ Add leg (up to 5)", key="btn_add_leg"):
            st.session_state.sgp_legs.append(
                {"player": "", "stat": "", "label": "Neutral", "reason": "", "same_game": True}
            )
            st.rerun()

    hurt_count = 0
    same_game_count = 0
    leg_probs: List[float] = []
    updated_legs = []
    for i, leg in enumerate(st.session_state.sgp_legs):
        with st.expander(f"Leg {i + 1}: {leg.get('stat') or 'Pick leg'} · {leg.get('label', 'Neutral')}", expanded=(i < 2)):
            lc1, lc2 = st.columns([1.2, 1])
            with lc1:
                lp = st.text_input("Player", value=clean_player_name(leg.get("player", "")), key=f"sgp_p_{i}")
            with lc2:
                ls = st.text_input("Stat / side", value=leg.get("stat", ""), key=f"sgp_s_{i}")
            lc3, lc4 = st.columns([1, 1])
            with lc3:
                lb = st.selectbox(
                    "Fit with script",
                    ["Adds", "Neutral", "Hurts"],
                    index=["Adds", "Neutral", "Hurts"].index(leg.get("label", "Neutral")),
                    key=f"sgp_l_{i}",
                )
            with lc4:
                leg_p = st.slider("Est. leg hit %", 20, 85, 55, key=f"sgp_prob_{i}") / 100.0
            sg_flag = st.checkbox("Same game as other legs", value=bool(leg.get("same_game", True)), key=f"sgp_sg_{i}")
            lr = st.text_input("1-sentence reason", value=leg.get("reason", ""), key=f"sgp_r_{i}")
            if lb == "Hurts":
                hurt_count += 1
            if sg_flag:
                same_game_count += 1
            leg_probs.append(leg_p)
            updated_legs.append({
                "player": clean_player_name(lp),
                "stat": ls,
                "label": lb,
                "reason": lr,
                "same_game": sg_flag,
            })
    st.session_state.sgp_legs = updated_legs

    # Joint probability (simple correlation adjustment vs independence)
    indep_prob = 1.0
    for p in leg_probs:
        indep_prob *= p
    adds_count = sum(1 for x in updated_legs if x["label"] == "Adds")
    corr_mult = 1.0
    if same_game_count >= 2:
        corr_mult += 0.06 * max(0, adds_count - 1)
        corr_mult -= 0.08 * hurt_count
    joint_prob = max(0.005, min(0.95, indep_prob * max(0.55, min(1.35, corr_mult))))

    m1, m2, m3 = st.columns(3)
    m1.metric("Independent %", f"{indep_prob * 100:.1f}%")
    m2.metric("Script-Adj %", f"{joint_prob * 100:.1f}%")
    m3.metric("Hurts Legs", str(hurt_count))

    if hurt_count >= 2:
        st.warning("2+ legs hurt each other — consider splitting these into separate plays or dropping the conflict.")


# =============================================================================
# TAB 3: LIVE FEED
# =============================================================================

with tab_feed:
    st.markdown('<div class="sb-label">Connected Feed Status</div>', unsafe_allow_html=True)
    for fname, (fstat, fnote) in feeds_map.items():
        color = "#10b981" if fstat == "Live" else "#f59e0b"
        st.markdown(
            f'<div class="sb-card-tight" style="display:flex;justify-content:space-between;align-items:center;">'
            f'<div><div style="font-weight:700;">{fname}</div><div class="sb-muted">{fnote}</div></div>'
            f'<div style="color:{color};font-weight:800;">{fstat}</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown('<div class="sb-label" style="margin-top:0.75rem;">Kalshi Public Markets (Clean Filtered)</div>', unsafe_allow_html=True)
    k_filter = st.text_input("Filter Kalshi by player", value=clean_player_name(player_name), key="feed_k_filter")
    k_rows, k_status = fetch_kalshi_markets(sport, k_filter)
    if k_rows:
        st.dataframe(pd.DataFrame(k_rows[:30]), hide_index=True, use_container_width=True)
    else:
        st.caption("No matching open Kalshi rows with live prices and volume right now (combos & empty rows filtered out).")

    st.markdown('<div class="sb-label" style="margin-top:0.75rem;">Active Matchup Roster Preview</div>', unsafe_allow_html=True)
    if not is_manual_matchup and roster_players:
        st.caption(f"Loaded **{len(roster_players)}** active players for **{away_abbr} & {home_abbr}** via **{roster_source}**.")
        st.dataframe(
            pd.DataFrame([{"Display Label": p["label"], "Clean Name": p["name"], "Team": p["team"], "Pos": p["pos"]} for p in roster_players[:25]]),
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.caption("Pick a live matchup on the Slip tab to preview its filtered active players.")

    st.markdown('<div class="sb-label" style="margin-top:0.75rem;">ESPN Scoreboard</div>', unsafe_allow_html=True)
    sb_rows, sb_status = fetch_espn_scoreboard(sport)
    if sb_rows:
        st.dataframe(pd.DataFrame(sb_rows[:12]), hide_index=True, use_container_width=True)
    else:
        st.caption("ESPN scoreboard is Missing right now.")


# =============================================================================
# TAB 4: POST-BET CLV LOG (DOWNLOAD / UPLOAD CSV)
# =============================================================================

with tab_log:
    st.markdown('<div class="sb-label">Post-Bet CLV Log</div>', unsafe_allow_html=True)
    log_df: pd.DataFrame = st.session_state.bet_log

    total_picks = len(log_df)
    wins = int((log_df["Result"] == "Win").sum()) if total_picks else 0
    losses = int((log_df["Result"] == "Loss").sum()) if total_picks else 0
    win_rate = (wins / (wins + losses) * 100.0) if (wins + losses) > 0 else 0.0
    total_pl = float(pd.to_numeric(log_df["Profit ($)"], errors="coerce").fillna(0.0).sum()) if total_picks else 0.0
    clv_series = pd.to_numeric(log_df["CLV %"], errors="coerce").dropna() if total_picks else pd.Series(dtype=float)
    avg_clv = float(clv_series.mean()) if not clv_series.empty else 0.0

    lm1, lm2, lm3, lm4 = st.columns(4)
    lm1.metric("Picks", str(total_picks))
    lm2.metric("Win %", f"{win_rate:.0f}%" if (wins + losses) else "—")
    lm3.metric("Avg CLV", f"{avg_clv:+.1f}%" if not clv_series.empty else "—")
    lm4.metric("P/L", f"${total_pl:+.2f}")

    st.caption(f"Daily staked today: **${compute_daily_staked():.2f}** / **${st.session_state.daily_cap:.2f}** cap.")

    edited_log = st.data_editor(
        log_df,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        key="log_editor",
    )
    # Recompute CLV automatically when Closing Pin Fair % is entered
    if not edited_log.empty:
        pin_vals = pd.to_numeric(edited_log["Closing Pin Fair %"], errors="coerce")
        hurd_vals = pd.to_numeric(edited_log["Hurdle %"], errors="coerce")
        calc_clv = (pin_vals - hurd_vals).round(2)
        edited_log["CLV %"] = calc_clv.where(pin_vals.notna(), edited_log["CLV %"])
        st.session_state.bet_log = edited_log

    # Download / Upload CSV (zero extra setup)
    dc1, dc2 = st.columns(2)
    with dc1:
        csv_bytes = st.session_state.bet_log.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download CSV Log",
            data=csv_bytes,
            file_name=f"prop_log_{dt.date.today().isoformat()}.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with dc2:
        uploaded = st.file_uploader("Upload CSV Log", type=["csv"], label_visibility="collapsed")
        if uploaded is not None:
            try:
                imp = pd.read_csv(io.BytesIO(uploaded.read()))
                for col in LOG_COLUMNS:
                    if col not in imp.columns:
                        imp[col] = None
                st.session_state.bet_log = imp[LOG_COLUMNS]
                st.success("Loaded CSV log!")
            except Exception:
                st.warning("Could not read that CSV file. Please upload a file saved from this app.")

    # Confidence calibration summary
    if not st.session_state.bet_log.empty:
        st.markdown('<div class="sb-label" style="margin-top:0.75rem;">Confidence Calibration</div>', unsafe_allow_html=True)
        cal_rows = []
        for clevel in ("High", "Medium", "Low"):
            sub = st.session_state.bet_log[st.session_state.bet_log["Confidence"] == clevel]
            w = int((sub["Result"] == "Win").sum())
            l = int((sub["Result"] == "Loss").sum())
            cal_rows.append({
                "Confidence": clevel,
                "Picks": len(sub),
                "Record": f"{w}-{l}",
                "Win %": f"{w / (w + l) * 100:.0f}%" if (w + l) > 0 else "—",
            })
        st.dataframe(pd.DataFrame(cal_rows), hide_index=True, use_container_width=True)