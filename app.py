"""
NFL & NBA Player Prop Analyst — Version 2.3
Sleek dark sportsbook mobile Bet Slip UI built for Streamlit Community Cloud.

Version 2.3 Bug Fixes:
1. Cleared stale Step 3 Matchup/Sport state by keying Game Script inputs
   (Home team, spread, total, rest) to the active sport + event_id so NFL
   numbers never linger inside an NBA matchup.
2. Restored always-visible manual Over/Under sharp odds controls inside
   Step 1 (Anchor Tier, Source, Sharp Line, Over Odds, Under Odds) with
   instant Power Devig display so the Hero Verdict updates immediately from
   MISSING DATA to PLAY / PASS / FLIP TO UNDER.
3. Auto-snapped Platform Line to the player's real matched line from
   The Odds API (Pinnacle / consensus) or SportsGameOdds (PrizePicks /
   Underdog), with a clear 1-line status note underneath.
"""

from __future__ import annotations

import io
import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests
import streamlit as st

try:
    import nflreadpy  # type: ignore

    HAS_NFLREADPY = True
except Exception:
    HAS_NFLREADPY = False

try:
    from nba_api.stats.endpoints import playergamelog  # type: ignore
    from nba_api.stats.static import players as nba_static_players  # type: ignore

    HAS_NBA_API = True
except Exception:
    HAS_NBA_API = False


# -----------------------------------------------------------------------------
# Page setup & dark sportsbook styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Prop Analyst v2.3",
    page_icon="📊",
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
    --text: #e5e7eb;
    --muted: #94a3b8;
    --play: #10b981;
    --pass: #64748b;
    --amber: #f59e0b;
    --danger: #ef4444;
  }

  .stApp {
    background-color: var(--bg);
    color: var(--text);
  }
  .block-container {
    max-width: 540px;
    padding-top: 0.7rem !important;
    padding-bottom: 3rem !important;
    padding-left: 0.85rem !important;
    padding-right: 0.85rem !important;
  }
  header[data-testid="stHeader"] {
    background: transparent;
    height: 2.2rem;
  }

  /* Compact header bar */
  .top-bar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 0.35rem;
  }
  .brand-wrap {
    display: flex;
    align-items: center;
    gap: 8px;
  }
  .brand-title {
    font-size: 1.25rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    color: #f8fafc;
    line-height: 1.1;
  }
  .version-badge {
    font-size: 0.68rem;
    font-weight: 700;
    color: #cbd5e1;
    background: #1e293b;
    border: 1px solid var(--border);
    padding: 2px 7px;
    border-radius: 999px;
  }
  .feed-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 0.72rem;
    font-weight: 700;
    padding: 4px 10px;
    border-radius: 999px;
    background: #0d261e;
    border: 1px solid #166534;
    color: #34d399;
    white-space: nowrap;
  }
  .feed-pill.warn {
    background: #271f0f;
    border: 1px solid #854d0e;
    color: #fbbf24;
  }
  .feed-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #10b981;
    display: inline-block;
  }
  .feed-pill.warn .feed-dot {
    background: #f59e0b;
  }

  /* Tabs */
  .stTabs [data-baseweb="tab-list"] {
    gap: 4px;
    border-bottom: 1px solid var(--border);
    margin-bottom: 0.75rem;
  }
  .stTabs [data-baseweb="tab"] {
    padding: 8px 10px;
    font-size: 0.84rem;
    font-weight: 600;
    color: var(--muted);
    background: transparent;
    border-radius: 8px 8px 0 0;
  }
  .stTabs [aria-selected="true"] {
    color: #f8fafc !important;
    border-bottom: 2px solid var(--play) !important;
  }

  /* Inputs */
  .stSelectbox > div > div,
  .stNumberInput > div > div,
  .stTextInput > div > div,
  .stTextArea > div > div {
    background-color: var(--card) !important;
    border-color: var(--border) !important;
    border-radius: 10px !important;
    color: var(--text) !important;
  }
  label, .stMarkdown p {
    color: #cbd5e1;
  }

  /* Match line note */
  .match-note {
    font-size: 0.76rem;
    color: #94a3b8;
    margin: -4px 0 10px 2px;
    line-height: 1.3;
  }
  .match-note.ok {
    color: #34d399;
  }
  .match-note.warn {
    color: #fbbf24;
  }

  /* Hero verdict card */
  .hero-card {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 16px;
    padding: 15px 15px 13px 15px;
    margin: 10px 0 12px 0;
    box-shadow: 0 6px 20px rgba(0, 0, 0, 0.35);
  }
  .hero-card.play {
    border-color: #10b981;
  }
  .hero-card.flip,
  .hero-card.missing {
    border-color: #b45309;
  }
  .hero-card.pass {
    border-color: #475569;
  }
  .hero-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    margin-bottom: 8px;
  }
  .verdict-pill {
    font-size: 0.72rem;
    font-weight: 800;
    letter-spacing: 0.04em;
    padding: 4px 11px;
    border-radius: 999px;
    text-transform: uppercase;
  }
  .verdict-pill.play {
    background: rgba(16, 185, 129, 0.16);
    border: 1px solid #10b981;
    color: #34d399;
  }
  .verdict-pill.pass {
    background: rgba(100, 116, 139, 0.22);
    border: 1px solid #64748b;
    color: #cbd5e1;
  }
  .verdict-pill.flip,
  .verdict-pill.missing {
    background: rgba(245, 158, 11, 0.16);
    border: 1px solid #f59e0b;
    color: #fbbf24;
  }
  .conf-pill {
    font-size: 0.72rem;
    font-weight: 600;
    padding: 3px 10px;
    border-radius: 999px;
    background: #1e293b;
    border: 1px solid #334155;
    color: #e2e8f0;
  }
  .hero-title {
    font-size: 1.08rem;
    font-weight: 800;
    color: #f8fafc;
    margin-bottom: 3px;
  }
  .hero-sub {
    font-size: 0.8rem;
    color: var(--muted);
    margin-bottom: 12px;
    line-height: 1.35;
  }

  /* 2x3 mini grid */
  .mini-grid {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    margin-bottom: 11px;
  }
  .mini-tile {
    background: #0e141c;
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 8px 9px;
  }
  .mini-label {
    font-size: 0.68rem;
    color: var(--muted);
    margin-bottom: 2px;
  }
  .mini-val {
    font-size: 0.92rem;
    font-weight: 800;
    color: #f8fafc;
    line-height: 1.2;
  }
  .mini-val.play { color: #34d399; }
  .mini-val.amber { color: #fbbf24; }
  .mini-val.muted { color: #cbd5e1; }

  .risk-box {
    background: #0e141c;
    border: 1px solid var(--border);
    border-left: 3px solid var(--amber);
    border-radius: 9px;
    padding: 8px 10px;
    font-size: 0.77rem;
    color: #e2e8f0;
    line-height: 1.35;
  }
  .risk-box.play { border-left-color: var(--play); }
  .risk-box.pass { border-left-color: var(--pass); }

  /* Feed status cards */
  .feed-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 6px 8px;
    margin-bottom: 4px;
    background: #0e141c;
    border: 1px solid var(--border);
    border-radius: 8px;
    font-size: 0.78rem;
  }
  .badge-ok { color: #34d399; font-weight: 700; }
  .badge-warn { color: #fbbf24; font-weight: 700; }
  .badge-off { color: #94a3b8; font-weight: 700; }

  /* Expanders */
  div[data-testid="stExpander"] {
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 12px;
    margin-bottom: 8px;
    overflow: hidden;
  }
  div[data-testid="stExpander"] summary {
    font-size: 0.88rem;
    font-weight: 700;
    color: #f1f5f9;
  }

  /* Primary save button */
  .stButton > button[kind="primary"] {
    background: #10b981 !important;
    color: #04130d !important;
    border: none !important;
    font-weight: 800 !important;
    border-radius: 10px !important;
    padding: 0.55rem 0.9rem !important;
  }
  .stButton > button[kind="primary"]:hover {
    background: #34d399 !important;
  }
  .stButton > button {
    border-radius: 10px !important;
  }
  .devig-strip {
    background: #0e141c;
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 8px 10px;
    font-size: 0.78rem;
    color: #e2e8f0;
    margin: 6px 0 8px 0;
  }
  .hint-box {
    background: #0e141c;
    border: 1px solid var(--border);
    border-radius: 9px;
    padding: 8px 10px;
    font-size: 0.76rem;
    color: #cbd5e1;
    line-height: 1.4;
    margin: 6px 0;
  }
  .warn-box {
    background: #221a0b;
    border: 1px solid #92400e;
    border-radius: 9px;
    padding: 8px 10px;
    font-size: 0.78rem;
    color: #fde68a;
    margin: 6px 0;
  }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# -----------------------------------------------------------------------------
# Reference tables & constants
# -----------------------------------------------------------------------------
NBA_STATS = [
    ("Points", "player_points"),
    ("Rebounds", "player_rebounds"),
    ("Assists", "player_assists"),
    ("3-Pointers Made", "player_threes"),
    ("Points + Rebounds + Assists", "player_points_rebounds_assists"),
    ("Steals", "player_steals"),
    ("Blocks", "player_blocks"),
]

NFL_STATS = [
    ("Pass Attempts", "player_pass_attempts"),
    ("Passing Yards", "player_pass_yds"),
    ("Pass TDs", "player_pass_tds"),
    ("Carries", "player_rush_attempts"),
    ("Rushing Yards", "player_rush_yds"),
    ("Receptions", "player_receptions"),
    ("Receiving Yards", "player_reception_yds"),
]

NFL_VOLATILITY = {
    "Pass Attempts": (0.25, False, "Symmetric bell curve"),
    "Carries": (0.39, False, "Symmetric bell curve"),
    "Passing Yards": (0.30, False, "Symmetric bell curve"),
    "Rushing Yards": (0.56, True, "Right-skewed (Workhorse 0.42× / Committee 0.63×)"),
    "Receiving Yards": (0.64, True, "Right-skewed curve"),
    "Receptions": (0.48, True, "Right-skewed low-count curve"),
    "Pass TDs": (0.72, True, "Volatile low-count curve"),
}

NBA_VOLATILITY = {
    "Points": (0.36, False, "Wide bell curve"),
    "Rebounds": (0.42, False, "Symmetric bell curve"),
    "Assists": (0.45, False, "Symmetric bell curve"),
    "3-Pointers Made": (0.68, True, "Volatile low-count curve"),
    "Points + Rebounds + Assists": (0.30, False, "Wide bell curve"),
    "Steals": (0.85, True, "Volatile low-count curve"),
    "Blocks": (0.85, True, "Volatile low-count curve"),
}

NFL_STADIUMS: Dict[str, Tuple[float, float, bool]] = {
    "Arizona Cardinals": (33.5276, -112.2626, True),
    "Atlanta Falcons": (33.7554, -84.4010, True),
    "Baltimore Ravens": (39.2780, -76.6227, False),
    "Buffalo Bills": (42.7738, -78.7870, False),
    "Carolina Panthers": (35.2258, -80.8528, False),
    "Chicago Bears": (41.8623, -87.6167, False),
    "Cincinnati Bengals": (39.0955, -84.5161, False),
    "Cleveland Browns": (41.5061, -81.6995, False),
    "Dallas Cowboys": (32.7473, -97.0945, True),
    "Denver Broncos": (39.7439, -105.0201, False),
    "Detroit Lions": (42.3400, -83.0456, True),
    "Green Bay Packers": (44.5013, -88.0622, False),
    "Houston Texans": (29.6847, -95.4107, True),
    "Indianapolis Colts": (39.7601, -86.1639, True),
    "Jacksonville Jaguars": (30.3240, -81.6373, False),
    "Kansas City Chiefs": (39.0489, -94.4839, False),
    "Las Vegas Raiders": (36.0909, -115.1833, True),
    "Los Angeles Chargers": (33.9535, -118.3390, True),
    "Los Angeles Rams": (33.9535, -118.3390, True),
    "Miami Dolphins": (25.9580, -80.2389, False),
    "Minnesota Vikings": (44.9736, -93.2575, True),
    "New England Patriots": (42.0909, -71.2643, False),
    "New Orleans Saints": (29.9511, -90.0812, True),
    "New York Giants": (40.8128, -74.0742, False),
    "New York Jets": (40.8128, -74.0742, False),
    "Philadelphia Eagles": (39.9008, -75.1675, False),
    "Pittsburgh Steelers": (40.4468, -80.0158, False),
    "San Francisco 49ers": (37.4030, -121.9698, False),
    "Seattle Seahawks": (47.5952, -122.3316, False),
    "Tampa Bay Buccaneers": (27.9759, -82.5033, False),
    "Tennessee Titans": (36.1665, -86.7713, False),
    "Washington Commanders": (38.9076, -76.8645, False),
}

NFL_TEAM_ABBR = {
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

NBA_TEAM_ABBR = {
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

ANCHOR_OPTIONS = [
    "Auto (from live APIs)",
    "Tier 1 (Pinnacle)",
    "Tier 2 (DK + FD / 2+ books backup)",
    "Tier 3 (Missing)",
]

SOURCE_OPTIONS = [
    "Auto (The Odds API)",
    "Betwatch.io",
    "WagerWise",
    "PropCruncher",
    "OddsPortal",
    "SportsGameOdds",
    "Manual",
]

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
    "True %",
    "Edge %",
    "Confidence",
    "Anchor",
    "Verdict",
    "Stake $",
    "$ EV",
    "Pinnacle Close (American)",
    "CLV %",
    "Result",
    "Biggest Risk",
]


# -----------------------------------------------------------------------------
# Math & parsing helpers
# -----------------------------------------------------------------------------
def parse_american_odds(raw: Any) -> Optional[int]:
    if raw is None:
        return None
    s = str(raw).strip().replace("−", "-").replace("+", "")
    if not s or s.lower() in {"none", "null", "missing", "-", "n/a"}:
        return None
    try:
        val = int(round(float(s)))
    except ValueError:
        return None
    if -99 < val < 100 or val == 0:
        return None
    return val


def american_to_implied(odds: Optional[int]) -> Optional[float]:
    if odds is None:
        return None
    if odds > 0:
        return 100.0 / (odds + 100.0)
    return abs(odds) / (abs(odds) + 100.0)


def prob_to_american(prob: float) -> str:
    p = max(0.005, min(0.995, prob))
    if p >= 0.5:
        val = -round((p / (1.0 - p)) * 100.0)
        return f"{int(val)}"
    val = round(((1.0 - p) / p) * 100.0)
    return f"+{int(val)}"


def power_devig(over_odds: Optional[int], under_odds: Optional[int]) -> Tuple[Optional[float], Optional[float]]:
    """Strip vig using the Power method (p_o^k + p_u^k = 1)."""
    p_o = american_to_implied(over_odds)
    p_u = american_to_implied(under_odds)
    if p_o is None or p_u is None:
        return None, None
    total = p_o + p_u
    if total <= 0:
        return None, None
    if abs(total - 1.0) < 1e-6:
        return p_o, p_u

    lo, hi = 0.25, 4.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        s = (p_o ** mid) + (p_u ** mid)
        if s > 1.0:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    fair_o = p_o ** k
    fair_u = p_u ** k
    norm = fair_o + fair_u
    if norm <= 0:
        return None, None
    return fair_o / norm, fair_u / norm


def norm_cdf(z: float) -> float:
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def prob_over_distribution(line: float, mean: float, sd: float, right_skewed: bool) -> float:
    if mean <= 0 or sd <= 0:
        return 0.5
    if right_skewed:
        var = sd * sd
        sigma2 = math.log(1.0 + var / (mean * mean))
        sigma = math.sqrt(max(sigma2, 1e-8))
        mu = math.log(mean) - 0.5 * sigma2
        if line <= 0:
            return 0.999
        z = (math.log(line) - mu) / sigma
        return max(0.001, min(0.999, 1.0 - norm_cdf(z)))
    z = (line - mean) / sd
    return max(0.001, min(0.999, 1.0 - norm_cdf(z)))


def lognormal_median(mean: float, sd: float) -> float:
    if mean <= 0 or sd <= 0:
        return mean
    sigma2 = math.log(1.0 + (sd * sd) / (mean * mean))
    return mean * math.exp(-0.5 * sigma2)


def kalshi_fee(price: float) -> float:
    p = max(0.0, min(1.0, price))
    return 0.07 * p * (1.0 - p)


def strip_player_suffix(display_name: str) -> str:
    """Strip ' (TEAM · POS)' or ' (TEAM - POS)' suffix cleanly."""
    if not display_name:
        return ""
    cleaned = re.sub(r"\s*\([^)]*\)\s*$", "", str(display_name)).strip()
    return cleaned


def norm_name(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def fmt_time_local(iso_str: str) -> str:
    if not iso_str:
        return "TBD"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        # Convert to US/Pacific-friendly display (UTC-8 in winter)
        pt = dt.astimezone(timezone(timedelta(hours=-8)))
        return pt.strftime("%b %d · %I:%M %p").replace(" 0", " ")
    except Exception:
        return iso_str[:16]


def get_secret_list(prefix: str, count: int) -> List[str]:
    keys: List[str] = []
    for i in range(1, count + 1):
        val = ""
        try:
            val = str(st.secrets.get(f"{prefix}_{i}", "") or "").strip()
        except Exception:
            val = ""
        if val:
            keys.append(val)
    return keys


def safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        return float(val)
    except Exception:
        return default


def safe_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


# -----------------------------------------------------------------------------
# Live data loaders (graceful fallback, never invent numbers)
# -----------------------------------------------------------------------------
def _odds_api_get(path: str, params: Dict[str, Any]) -> Tuple[Optional[Any], str]:
    keys = get_secret_list("ODDS_API_KEY", 3)
    if not keys:
        return None, "No key saved"
    last_err = "Unavailable"
    for idx, key in enumerate(keys, start=1):
        try:
            q = dict(params)
            q["apiKey"] = key
            resp = requests.get(f"https://api.the-odds-api.com/v4{path}", params=q, timeout=12)
            if resp.status_code == 200:
                return resp.json(), f"Loaded (Key {idx}/{len(keys)})"
            if resp.status_code in (401, 429):
                last_err = "Key Limit Reached"
                continue
            last_err = f"HTTP {resp.status_code}"
        except Exception:
            last_err = "Connection issue"
    return None, last_err


def _sgo_get(path: str, params: Dict[str, Any]) -> Tuple[Optional[Any], str]:
    keys = get_secret_list("SPORTSGAMEODDS_KEY", 2)
    if not keys:
        return None, "No key saved"
    last_err = "Unavailable"
    for idx, key in enumerate(keys, start=1):
        try:
            headers = {"X-Api-Key": key}
            resp = requests.get(
                f"https://api.sportsgameodds.com/v2{path}",
                params=params,
                headers=headers,
                timeout=12,
            )
            if resp.status_code == 200:
                return resp.json(), f"Loaded (Key {idx}/{len(keys)})"
            if resp.status_code in (401, 429):
                last_err = "Key Limit Reached"
                continue
            last_err = f"HTTP {resp.status_code}"
        except Exception:
            last_err = "Connection issue"
    return None, last_err


@st.cache_data(ttl=300, show_spinner=False)
def fetch_odds_games(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    data, status = _odds_api_get(
        f"/sports/{sport_key}/odds",
        {
            "regions": "us",
            "markets": "spreads,totals",
            "oddsFormat": "american",
            "bookmakers": "pinnacle,draftkings,fanduel",
        },
    )
    if not isinstance(data, list):
        return [], status

    games: List[Dict[str, Any]] = []
    for ev in data:
        ev_id = safe_str(ev.get("id"))
        home = safe_str(ev.get("home_team"))
        away = safe_str(ev.get("away_team"))
        commence = safe_str(ev.get("commence_time"))
        if not ev_id or not home or not away:
            continue

        spread_val: Optional[float] = None
        total_val: Optional[float] = None
        books = ev.get("bookmakers") or []
        preferred = ["pinnacle", "draftkings", "fanduel"]
        ordered = sorted(
            books,
            key=lambda b: preferred.index(b.get("key")) if b.get("key") in preferred else 99,
        )
        for bk in ordered:
            for mk in bk.get("markets") or []:
                mkey = mk.get("key")
                if mkey == "spreads" and spread_val is None:
                    for oc in mk.get("outcomes") or []:
                        if safe_str(oc.get("name")) == home and oc.get("point") is not None:
                            spread_val = safe_float(oc.get("point"))
                            break
                elif mkey == "totals" and total_val is None:
                    for oc in mk.get("outcomes") or []:
                        if oc.get("point") is not None:
                            total_val = safe_float(oc.get("point"))
                            break
            if spread_val is not None and total_val is not None:
                break

        time_label = fmt_time_local(commence)
        games.append(
            {
                "event_id": ev_id,
                "home_team": home,
                "away_team": away,
                "commence_time": commence,
                "home_spread": spread_val if spread_val is not None else 0.0,
                "total": total_val if total_val is not None else (45.5 if sport == "NFL" else 225.5),
                "has_spread": spread_val is not None,
                "has_total": total_val is not None,
                "display": f"{away} @ {home} ({time_label})",
            }
        )
    games.sort(key=lambda g: g.get("commence_time", ""))
    return games, status


@st.cache_data(ttl=180, show_spinner=False)
def fetch_odds_props(
    sport: str, event_id: str, market_key: str, player_name: str
) -> Tuple[Dict[str, Any], str]:
    empty = {
        "anchor_tier": "Tier 3 (Missing)",
        "anchor_source": "Missing",
        "line": None,
        "over_odds": None,
        "under_odds": None,
        "book_offers": [],
        "line_mismatch": False,
        "mismatch_note": "",
    }
    if not event_id or not market_key or not player_name:
        return empty, "Ready"

    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    data, status = _odds_api_get(
        f"/sports/{sport_key}/events/{event_id}/odds",
        {
            "regions": "us,eu",
            "markets": market_key,
            "oddsFormat": "american",
        },
    )
    if not isinstance(data, dict):
        return empty, status

    target = norm_name(player_name)
    offers: List[Dict[str, Any]] = []
    for bk in data.get("bookmakers") or []:
        bkey = safe_str(bk.get("key")).lower()
        btitle = safe_str(bk.get("title")) or bkey.title()
        for mk in bk.get("markets") or []:
            if mk.get("key") != market_key:
                continue
            by_point: Dict[float, Dict[str, Any]] = {}
            for oc in mk.get("outcomes") or []:
                desc = norm_name(safe_str(oc.get("description")))
                if not desc:
                    continue
                if target not in desc and desc not in target:
                    # Last-name fallback check if unique enough
                    parts = [p for p in re.split(r"\s+", player_name.lower()) if len(p) > 2]
                    if not (len(parts) >= 2 and norm_name(parts[-1]) in desc and norm_name(parts[0][:3]) in desc):
                        continue
                pt = oc.get("point")
                price = parse_american_odds(oc.get("price"))
                side = safe_str(oc.get("name")).lower()
                if pt is None or price is None or side not in ("over", "under"):
                    continue
                pt_f = round(float(pt), 2)
                row = by_point.setdefault(
                    pt_f, {"book_key": bkey, "book_title": btitle, "line": pt_f, "over": None, "under": None}
                )
                row[side] = price
            for row in by_point.values():
                if row["over"] is not None and row["under"] is not None:
                    offers.append(row)

    if not offers:
        return empty, status

    lines = sorted({o["line"] for o in offers})
    line_mismatch = len(lines) > 1 and (max(lines) - min(lines)) >= 1.0
    mismatch_note = f"Books disagree on line ({', '.join(str(x) for x in lines[:5])})." if line_mismatch else ""

    # Tier 1: Pinnacle exact two-way
    pin = [o for o in offers if "pinnacle" in o["book_key"]]
    if pin:
        chosen = pin[0]
        return {
            "anchor_tier": "Tier 1 (Pinnacle)",
            "anchor_source": "Pinnacle (The Odds API)",
            "line": chosen["line"],
            "over_odds": chosen["over"],
            "under_odds": chosen["under"],
            "book_offers": offers,
            "line_mismatch": line_mismatch,
            "mismatch_note": mismatch_note,
        }, status

    # Tier 2: Consensus DK/FD or 2+ books on the most common line
    line_counts: Dict[float, int] = {}
    for o in offers:
        line_counts[o["line"]] = line_counts.get(o["line"], 0) + 1
    best_line = max(line_counts.items(), key=lambda kv: kv[1])[0]
    same_line = [o for o in offers if o["line"] == best_line]
    dk_fd = [o for o in same_line if o["book_key"] in ("draftkings", "fanduel")]
    use_books = dk_fd if len(dk_fd) >= 2 else same_line

    if len(use_books) >= 2:
        fair_overs = []
        for o in use_books:
            fo, _ = power_devig(o["over"], o["under"])
            if fo is not None:
                fair_overs.append(fo)
        avg_fo = sum(fair_overs) / len(fair_overs) if fair_overs else 0.5
        avg_fu = 1.0 - avg_fo
        book_names = ", ".join(sorted({o["book_title"] for o in use_books})[:3])
        return {
            "anchor_tier": "Tier 2 (DK + FD / 2+ books backup)",
            "anchor_source": f"Consensus ({book_names})",
            "line": best_line,
            "over_odds": parse_american_odds(prob_to_american(avg_fo)),
            "under_odds": parse_american_odds(prob_to_american(avg_fu)),
            "book_offers": offers,
            "line_mismatch": line_mismatch,
            "mismatch_note": mismatch_note,
        }, status

    # Single non-Pinnacle book (still useful to snap line and show as Tier 2 backup)
    chosen = use_books[0]
    return {
        "anchor_tier": "Tier 2 (DK + FD / 2+ books backup)",
        "anchor_source": f"{chosen['book_title']} (single book backup)",
        "line": chosen["line"],
        "over_odds": chosen["over"],
        "under_odds": chosen["under"],
        "book_offers": offers,
        "line_mismatch": line_mismatch,
        "mismatch_note": mismatch_note,
    }, status


@st.cache_data(ttl=240, show_spinner=False)
def fetch_sgo_props(sport: str, player_name: str, stat_label: str) -> Tuple[List[Dict[str, Any]], str]:
    league = "NFL" if sport == "NFL" else "NBA"
    data, status = _sgo_get("/events", {"leagueID": league, "oddsAvailable": "true", "limit": 15})
    if not isinstance(data, dict):
        return [], status
    events = data.get("data") or []
    if not isinstance(events, list):
        return [], status

    stat_tokens = {
        "Points": ["points"],
        "Rebounds": ["rebounds"],
        "Assists": ["assists"],
        "3-Pointers Made": ["threepointers", "3pt", "threes"],
        "Points + Rebounds + Assists": ["pointsreboundsassists", "pra"],
        "Steals": ["steals"],
        "Blocks": ["blocks"],
        "Pass Attempts": ["passingattempts", "passattempts"],
        "Passing Yards": ["passingyards", "passyards"],
        "Pass TDs": ["passingtouchdowns", "passtd"],
        "Carries": ["rushingattempts", "rushattempts"],
        "Rushing Yards": ["rushingyards", "rushyards"],
        "Receptions": ["receptions"],
        "Receiving Yards": ["receivingyards", "recyards"],
    }.get(stat_label, [norm_name(stat_label)])

    target = norm_name(player_name)
    matches: List[Dict[str, Any]] = []
    for ev in events:
        odds_map = ev.get("odds") or {}
        if not isinstance(odds_map, dict):
            continue
        for _, item in odds_map.items():
            if not isinstance(item, dict):
                continue
            pname = norm_name(safe_str(item.get("playerID") or item.get("marketName")))
            stat_id = norm_name(safe_str(item.get("statID") or item.get("marketName")))
            if target and target not in pname:
                continue
            if not any(tok in stat_id for tok in stat_tokens):
                continue
            by_book = item.get("byBookmaker") or {}
            if not isinstance(by_book, dict):
                continue
            for bk_name in ("prizepicks", "underdog", "pinnacle", "draftkings", "fanduel"):
                bk = by_book.get(bk_name)
                if not isinstance(bk, dict):
                    continue
                line_val = bk.get("overUnder") or bk.get("spread")
                if line_val is None:
                    continue
                try:
                    lf = float(line_val)
                except Exception:
                    continue
                matches.append(
                    {
                        "source": bk_name.title(),
                        "line": round(lf, 2),
                        "odds": parse_american_odds(bk.get("odds")),
                    }
                )
    return matches, status


@st.cache_data(ttl=180, show_spinner=False)
def fetch_kalshi_markets(search_term: str = "") -> Tuple[List[Dict[str, Any]], str]:
    try:
        resp = requests.get(
            "https://api.elections.kalshi.com/trade-api/v2/markets",
            params={"status": "open", "limit": 200},
            timeout=10,
        )
        if resp.status_code != 200:
            return [], f"HTTP {resp.status_code}"
        raw = (resp.json() or {}).get("markets") or []
    except Exception:
        return [], "Unavailable"

    needle = (search_term or "").strip().lower()
    rows: List[Dict[str, Any]] = []
    for m in raw:
        ticker = safe_str(m.get("ticker"))
        if not ticker or "KXMVE" in ticker.upper():
            continue
        yes_ask = m.get("yes_ask")
        no_ask = m.get("no_ask")
        vol = safe_float(m.get("volume"), 0.0)
        if yes_ask is None and no_ask is None:
            continue
        if vol <= 0:
            continue
        title = safe_str(m.get("title") or m.get("subtitle") or ticker)
        if needle and needle not in title.lower() and needle not in ticker.lower():
            continue
        yes_p = (float(yes_ask) / 100.0) if yes_ask is not None else None
        no_p = (float(no_ask) / 100.0) if no_ask is not None else None
        rows.append(
            {
                "Ticker": ticker,
                "Market": title,
                "Yes Ask ($)": round(yes_p, 2) if yes_p is not None else None,
                "No Ask ($)": round(no_p, 2) if no_p is not None else None,
                "Volume": int(vol),
            }
        )
    rows.sort(key=lambda r: r["Volume"], reverse=True)
    return rows, "Loaded"


@st.cache_data(ttl=900, show_spinner=False)
def fetch_stadium_weather(home_team: str) -> Tuple[Optional[Dict[str, Any]], str]:
    info = NFL_STADIUMS.get(home_team)
    if not info:
        return None, "Ready"
    lat, lon, is_dome = info
    if is_dome:
        return {"wind_mph": 0.0, "temp_f": 72.0, "dome": True}, "Loaded (Dome)"
    try:
        resp = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,wind_speed_10m",
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
            },
            timeout=10,
        )
        if resp.status_code != 200:
            return None, f"HTTP {resp.status_code}"
        cur = (resp.json() or {}).get("current") or {}
        return {
            "wind_mph": safe_float(cur.get("wind_speed_10m"), 0.0),
            "temp_f": safe_float(cur.get("temperature_2m"), 60.0),
            "dome": False,
        }, "Loaded"
    except Exception:
        return None, "Unavailable"


@st.cache_data(ttl=300, show_spinner=False)
def fetch_espn_scoreboard(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    try:
        resp = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/scoreboard", timeout=10)
        if resp.status_code != 200:
            return [], f"HTTP {resp.status_code}"
        events = (resp.json() or {}).get("events") or []
    except Exception:
        return [], "Unavailable"

    rows: List[Dict[str, Any]] = []
    for ev in events:
        name = safe_str(ev.get("name"))
        status = safe_str(((ev.get("status") or {}).get("type") or {}).get("shortDetail"))
        comps = (ev.get("competitions") or [{}])[0].get("competitors") or []
        score_str = " vs ".join(
            f"{safe_str((c.get('team') or {}).get('abbreviation'))} {safe_str(c.get('score'))}".strip()
            for c in comps
        )
        rows.append({"Matchup": name, "Score": score_str, "Status": status})
    return rows, "Loaded"


@st.cache_data(ttl=600, show_spinner=False)
def fetch_espn_injuries(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    try:
        resp = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/injuries", timeout=10)
        if resp.status_code != 200:
            return [], f"HTTP {resp.status_code}"
        teams = (resp.json() or {}).get("injuries") or []
    except Exception:
        return [], "Unavailable"

    rows: List[Dict[str, Any]] = []
    for team in teams:
        tname = safe_str(team.get("displayName") or (team.get("team") or {}).get("displayName"))
        for inj in team.get("injuries") or []:
            ath = inj.get("athlete") or {}
            rows.append(
                {
                    "Team": tname,
                    "Player": safe_str(ath.get("displayName")),
                    "Status": safe_str(inj.get("status")),
                    "Note": safe_str(inj.get("shortComment") or inj.get("longComment"))[:120],
                }
            )
    return rows, "Loaded"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_sleeper_nfl_players() -> Tuple[Dict[str, Any], str]:
    try:
        resp = requests.get("https://api.sleeper.app/v1/players/nfl", timeout=18)
        if resp.status_code != 200:
            return {}, f"HTTP {resp.status_code}"
        data = resp.json()
        if isinstance(data, dict) and data:
            return data, "Loaded"
        return {}, "Empty"
    except Exception:
        return {}, "Unavailable"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_espn_team_map(sport: str) -> Dict[str, str]:
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    try:
        resp = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{path}/teams", timeout=10)
        if resp.status_code != 200:
            return {}
        data = resp.json() or {}
        teams = (((data.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams")) or []
        out: Dict[str, str] = {}
        for item in teams:
            t = item.get("team") or {}
            tid = safe_str(t.get("id"))
            dname = safe_str(t.get("displayName"))
            abbr = safe_str(t.get("abbreviation")).upper()
            if tid and dname:
                out[dname.lower()] = tid
            if tid and abbr:
                out[abbr.lower()] = tid
        return out
    except Exception:
        return {}


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_espn_roster(sport: str, team_name: str, team_abbr: str) -> List[Dict[str, str]]:
    tmap = fetch_espn_team_map(sport)
    tid = tmap.get(team_name.lower()) or tmap.get(team_abbr.lower())
    if not tid:
        # Try alias match (e.g., LA Clippers vs Los Angeles Clippers)
        for k, v in tmap.items():
            if team_name.lower().split()[-1] in k:
                tid = v
                break
    if not tid:
        return []
    path = "football/nfl" if sport == "NFL" else "basketball/nba"
    try:
        resp = requests.get(
            f"https://site.api.espn.com/apis/site/v2/sports/{path}/teams/{tid}/roster",
            timeout=10,
        )
        if resp.status_code != 200:
            return []
        data = resp.json() or {}
    except Exception:
        return []

    athletes_raw: List[Dict[str, Any]] = []
    for entry in data.get("athletes") or []:
        if "items" in entry and isinstance(entry["items"], list):
            athletes_raw.extend(entry["items"])
        else:
            athletes_raw.append(entry)

    allowed_nfl = {"QB", "RB", "WR", "TE"}
    out: List[Dict[str, str]] = []
    for ath in athletes_raw:
        name = safe_str(ath.get("fullName") or ath.get("displayName"))
        pos = safe_str((ath.get("position") or {}).get("abbreviation")).upper()
        if not name:
            continue
        if sport == "NFL" and pos not in allowed_nfl:
            continue
        out.append({"name": name, "team": team_abbr, "pos": pos or "—"})
    return out


def get_matchup_players(sport: str, home_team: str, away_team: str) -> Tuple[List[str], str]:
    """Return formatted player dropdown options filtered strictly to the 2 teams playing."""
    abbr_map = NFL_TEAM_ABBR if sport == "NFL" else NBA_TEAM_ABBR
    h_abbr = abbr_map.get(home_team, home_team[:3].upper())
    a_abbr = abbr_map.get(away_team, away_team[:3].upper())
    roster: List[Dict[str, str]] = []
    source_note = "Missing"

    if sport == "NFL":
        players_db, sl_status = fetch_sleeper_nfl_players()
        if players_db:
            pos_order = {"QB": 0, "RB": 1, "WR": 2, "TE": 3}
            target_abbrs = {a_abbr, h_abbr}
            for p in players_db.values():
                if not isinstance(p, dict):
                    continue
                if not p.get("active", True):
                    continue
                team = safe_str(p.get("team")).upper()
                pos = safe_str(p.get("position")).upper()
                if team not in target_abbrs or pos not in pos_order:
                    continue
                fname = safe_str(p.get("full_name")) or f"{safe_str(p.get('first_name'))} {safe_str(p.get('last_name'))}".strip()
                if fname:
                    roster.append({"name": fname, "team": team, "pos": pos})
            roster.sort(key=lambda r: (0 if r["team"] == a_abbr else 1, pos_order.get(r["pos"], 9), r["name"]))
            if roster:
                source_note = "Sleeper NFL"
        if not roster:
            for tname, tabbr in ((away_team, a_abbr), (home_team, h_abbr)):
                roster.extend(fetch_espn_roster("NFL", tname, tabbr))
            if roster:
                source_note = "ESPN Backup"
    else:
        for tname, tabbr in ((away_team, a_abbr), (home_team, h_abbr)):
            roster.extend(fetch_espn_roster("NBA", tname, tabbr))
        roster.sort(key=lambda r: (0 if r["team"] == a_abbr else 1, r["pos"], r["name"]))
        if roster:
            source_note = "ESPN NBA"

    seen = set()
    formatted: List[str] = []
    for r in roster:
        label = f"{r['name']} ({r['team']} · {r['pos']})"
        if label not in seen:
            seen.add(label)
            formatted.append(label)
    return formatted, source_note


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_player_baseline(sport: str, player_name: str, stat_label: str) -> Tuple[Optional[Dict[str, Any]], str]:
    if not player_name:
        return None, "Ready"
    if sport == "NBA" and HAS_NBA_API:
        try:
            matches = nba_static_players.find_players_by_full_name(player_name)
            if not matches:
                return None, "Player not found"
            pid = matches[0]["id"]
            gl = playergamelog.PlayerGameLog(player_id=pid, timeout=10).get_data_frames()[0]
            if gl is None or gl.empty:
                return None, "No games found"
            # Exclude injury-shortened exits (<8 min)
            gl["MIN_F"] = pd.to_numeric(gl["MIN"], errors="coerce").fillna(0.0)
            valid = gl[gl["MIN_F"] >= 8.0].copy()
            if valid.empty:
                return None, "No valid games"
            col_map = {
                "Points": "PTS",
                "Rebounds": "REB",
                "Assists": "AST",
                "3-Pointers Made": "FG3M",
                "Steals": "STL",
                "Blocks": "BLK",
            }
            if stat_label == "Points + Rebounds + Assists":
                vals = (
                    pd.to_numeric(valid["PTS"], errors="coerce").fillna(0)
                    + pd.to_numeric(valid["REB"], errors="coerce").fillna(0)
                    + pd.to_numeric(valid["AST"], errors="coerce").fillna(0)
                )
            else:
                col = col_map.get(stat_label)
                if not col or col not in valid.columns:
                    return None, "Stat unavailable"
                vals = pd.to_numeric(valid[col], errors="coerce").fillna(0)
            l10 = vals.head(10)
            l10_min = valid["MIN_F"].head(10).mean()
            szn_min = valid["MIN_F"].mean()
            return {
                "source": "nba_api",
                "l10_avg": float(l10.mean()),
                "szn_avg": float(vals.mean()),
                "l10_min": float(l10_min),
                "szn_min": float(szn_min),
                "games": int(len(valid)),
                "blend_proj": float(0.65 * l10.mean() + 0.35 * vals.mean()),
            }, "Loaded"
        except Exception:
            return None, "Unavailable"

    if sport == "NFL" and HAS_NFLREADPY:
        try:
            year = datetime.now().year
            df = nflreadpy.load_player_stats([year]).to_pandas()
            if df is None or df.empty:
                return None, "No games found"
            name_col = "player_display_name" if "player_display_name" in df.columns else "player_name"
            sub = df[df[name_col].astype(str).str.lower() == player_name.lower()].copy()
            if sub.empty:
                return None, "Player not found"
            col_map = {
                "Pass Attempts": "attempts",
                "Passing Yards": "passing_yards",
                "Pass TDs": "passing_tds",
                "Carries": "carries",
                "Rushing Yards": "rushing_yards",
                "Receptions": "receptions",
                "Receiving Yards": "receiving_yards",
            }
            col = col_map.get(stat_label)
            if not col or col not in sub.columns:
                return None, "Stat unavailable"
            sub = sub.sort_values(by="week", ascending=False)
            vals = pd.to_numeric(sub[col], errors="coerce").fillna(0)
            l10 = vals.head(10)
            return {
                "source": "nflreadpy",
                "l10_avg": float(l10.mean()),
                "szn_avg": float(vals.mean()),
                "games": int(len(vals)),
                "blend_proj": float(0.65 * l10.mean() + 0.35 * vals.mean()),
            }, "Loaded"
        except Exception:
            return None, "Unavailable"

    return None, "Optional log feed"


# -----------------------------------------------------------------------------
# Session state initialization
# -----------------------------------------------------------------------------
if "bet_log" not in st.session_state:
    st.session_state["bet_log"] = pd.DataFrame(columns=LOG_COLUMNS)
if "sgp_legs" not in st.session_state:
    st.session_state["sgp_legs"] = []
if "bankroll" not in st.session_state:
    st.session_state["bankroll"] = 20.0
if "std_stake" not in st.session_state:
    st.session_state["std_stake"] = 0.50
if "strong_stake" not in st.session_state:
    st.session_state["strong_stake"] = 1.00
if "daily_cap" not in st.session_state:
    st.session_state["daily_cap"] = 2.50
if "sizing_mode" not in st.session_state:
    st.session_state["sizing_mode"] = "Tiered Dollar ($0.50 / $1.00)"
if "last_active_game_key" not in st.session_state:
    st.session_state["last_active_game_key"] = ""
if "last_active_prop_key" not in st.session_state:
    st.session_state["last_active_prop_key"] = ""


# -----------------------------------------------------------------------------
# Fetch status snapshot for top header pill
# -----------------------------------------------------------------------------
odds_keys_n = len(get_secret_list("ODDS_API_KEY", 3))
sgo_keys_n = len(get_secret_list("SPORTSGAMEODDS_KEY", 2))
sleeper_db_check, sleeper_status = fetch_sleeper_nfl_players()
kalshi_check, kalshi_status = fetch_kalshi_markets("")
espn_check, espn_status = fetch_espn_scoreboard("NBA")
wx_check, wx_status = fetch_stadium_weather("Baltimore Ravens")

feeds_status = [
    ("The Odds API (Pinnacle/DK/FD)", f"Ready ({odds_keys_n}/3 keys)" if odds_keys_n else "No key saved", odds_keys_n > 0),
    ("SportsGameOdds (PP/Underdog)", f"Ready ({sgo_keys_n}/2 keys)" if sgo_keys_n else "No key saved", sgo_keys_n > 0),
    ("Kalshi Public API", kalshi_status, kalshi_status.startswith("Loaded")),
    ("Open-Meteo Stadium Wind", wx_status, wx_status.startswith("Loaded")),
    ("ESPN Scoreboards & Rosters", espn_status, espn_status.startswith("Loaded")),
    ("Sleeper NFL Rosters", sleeper_status, sleeper_status.startswith("Loaded")),
]
live_count = sum(1 for _, _, ok in feeds_status if ok)
pill_cls = "" if live_count == 6 else "warn"

st.markdown(
    f"""
    <div class="top-bar">
      <div class="brand-wrap">
        <span class="brand-title">Prop Analyst</span>
        <span class="version-badge">v2.3</span>
      </div>
      <span class="feed-pill {pill_cls}">
        <span class="feed-dot"></span>{live_count}/6 Feeds Live
      </span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.expander(f"Feed details ({live_count}/6 live)", expanded=False):
    for label, status_txt, ok in feeds_status:
        badge_cls = "badge-ok" if ok else ("badge-warn" if "Limit" in status_txt else "badge-off")
        st.markdown(
            f'<div class="feed-row"><span>{label}</span><span class="{badge_cls}">{status_txt}</span></div>',
            unsafe_allow_html=True,
        )
    logs_txt = (
        f"NFL logs: {'Ready' if HAS_NFLREADPY else 'Missing'} · "
        f"NBA logs: {'Ready' if HAS_NBA_API else 'Missing'}"
    )
    st.caption(logs_txt)


# -----------------------------------------------------------------------------
# Navigation tabs
# -----------------------------------------------------------------------------
tab_slip, tab_sgp, tab_feed, tab_log = st.tabs(["Slip", "Slate & SGP", "Live Feed", "Log"])


# =============================================================================
# TAB 1: SLIP
# =============================================================================
with tab_slip:
    sport = st.selectbox("Sport", ["NBA", "NFL"], index=0, key="sel_sport")
    stat_pairs = NBA_STATS if sport == "NBA" else NFL_STATS
    stat_labels = [p[0] for p in stat_pairs]
    stat_map = dict(stat_pairs)

    games, games_status = fetch_odds_games(sport)
    matchup_options = [g["display"] for g in games] + ["Enter matchup manually"]
    matchup_choice = st.selectbox(
        "Matchup",
        matchup_options,
        index=0,
        key=f"sel_matchup_{sport}",
        help="Live matchups auto-fill spread, total, and home team in Step 3.",
    )

    selected_game: Optional[Dict[str, Any]] = None
    if matchup_choice != "Enter matchup manually":
        for g in games:
            if g["display"] == matchup_choice:
                selected_game = g
                break

    active_event_id = selected_game["event_id"] if selected_game else "manual"
    active_game_key = f"{sport}__{active_event_id}"

    # CRITICAL FIX #1: Reset Step 3 & transient state immediately when Sport or Matchup changes
    if st.session_state["last_active_game_key"] != active_game_key:
        st.session_state["last_active_game_key"] = active_game_key
        st.session_state["last_active_prop_key"] = ""
        # Clear any old game-specific widget keys so stale NFL numbers never persist into NBA
        for k in list(st.session_state.keys()):
            if k.startswith(("home_team_", "spread_", "total_", "b2b_")):
                if not k.endswith(active_game_key):
                    del st.session_state[k]

    # Player dropdown strictly filtered to the 2 teams playing
    manual_player_mode = False
    if selected_game:
        player_options, roster_src = get_matchup_players(
            sport, selected_game["home_team"], selected_game["away_team"]
        )
        if player_options:
            player_choice = st.selectbox(
                "Player",
                player_options + ["Type player name manually"],
                index=0,
                key=f"sel_player_{active_game_key}",
                help=f"Filtered strictly to {selected_game['away_team']} and {selected_game['home_team']} ({roster_src}).",
            )
            if player_choice == "Type player name manually":
                manual_player_mode = True
                clean_player = st.text_input(
                    "Type player name",
                    value="",
                    placeholder="e.g., Jayson Tatum or Josh Allen",
                    key=f"txt_player_{active_game_key}",
                ).strip()
            else:
                clean_player = strip_player_suffix(player_choice)
        else:
            manual_player_mode = True
            clean_player = st.text_input(
                "Player (rosters temporarily unavailable — type name)",
                value="",
                placeholder="e.g., Jayson Tatum or Josh Allen",
                key=f"txt_player_{active_game_key}",
            ).strip()
    else:
        manual_player_mode = True
        clean_player = st.text_input(
            "Player",
            value="",
            placeholder="e.g., Jayson Tatum or Josh Allen",
            key=f"txt_player_{active_game_key}",
        ).strip()

    stat_label = st.selectbox("Stat", stat_labels, index=0, key=f"sel_stat_{sport}")
    market_key = stat_map[stat_label]
    side = st.selectbox("Side", ["Over", "Under"], index=0, key="sel_side")

    # Unique key for this exact Matchup + Player + Stat
    active_prop_key = f"{active_game_key}__{norm_name(clean_player)}__{norm_name(stat_label)}"

    # Auto-fetch sharp props + SGO DFS line for the active player & stat
    auto_prop, auto_prop_status = fetch_odds_props(
        sport,
        selected_game["event_id"] if selected_game else "",
        market_key,
        clean_player,
    )
    sgo_matches, sgo_status = (
        fetch_sgo_props(sport, clean_player, stat_label) if clean_player else ([], "Ready")
    )

    # CRITICAL FIX #3: Determine real matched line (Pinnacle -> Consensus -> DFS)
    matched_line: Optional[float] = None
    matched_note_label = ""
    if auto_prop.get("line") is not None:
        matched_line = float(auto_prop["line"])
        if "Pinnacle" in auto_prop["anchor_source"]:
            matched_note_label = f"Matched Pinnacle line: {matched_line:g}"
        else:
            matched_note_label = f"Matched consensus line ({auto_prop['anchor_source']}): {matched_line:g}"
    elif sgo_matches:
        matched_line = float(sgo_matches[0]["line"])
        matched_note_label = f"Matched DFS line ({sgo_matches[0]['source']}): {matched_line:g}"

    # When Matchup + Player + Stat changes, snap Line & clear old Step 1 manual overrides
    if st.session_state["last_active_prop_key"] != active_prop_key:
        st.session_state["last_active_prop_key"] = active_prop_key
        for k in list(st.session_state.keys()):
            if k.startswith(("platform_line_", "s1_tier_", "s1_src_", "s1_line_", "s1_over_", "s1_under_", "s1_open_")):
                if not k.endswith(active_prop_key):
                    del st.session_state[k]
        # Default when truly no line exists yet (never pretend it's a matched Pinnacle line)
        fallback_line = 0.0
        st.session_state[f"platform_line_{active_prop_key}"] = float(
            matched_line if matched_line is not None else fallback_line
        )
        st.session_state[f"s1_line_{active_prop_key}"] = float(
            matched_line if matched_line is not None else fallback_line
        )
        st.session_state[f"s1_open_{active_prop_key}"] = float(
            matched_line if matched_line is not None else fallback_line
        )
        st.session_state[f"s1_over_{active_prop_key}"] = (
            str(auto_prop["over_odds"]) if auto_prop.get("over_odds") is not None else ""
        )
        st.session_state[f"s1_under_{active_prop_key}"] = (
            str(auto_prop["under_odds"]) if auto_prop.get("under_odds") is not None else ""
        )
        st.session_state[f"s1_tier_{active_prop_key}"] = "Auto (from live APIs)"
        st.session_state[f"s1_src_{active_prop_key}"] = "Auto (The Odds API)"

    # Platform Line input — auto-snapped to matched_line when available
    platform_line = st.number_input(
        "Line",
        min_value=0.0,
        max_value=500.0,
        step=0.5,
        format="%.2f",
        key=f"platform_line_{active_prop_key}",
    )

    if matched_line is not None:
        st.markdown(
            f'<div class="match-note ok">✓ {matched_note_label}</div>',
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            '<div class="match-note warn">No exact line auto-found — enter the real line &amp; odds in Step 1 below</div>',
            unsafe_allow_html=True,
        )

    # Platform & break-even hurdle
    platform = st.selectbox(
        "Platform",
        ["Kalshi", "PrizePicks", "Underdog Fantasy"],
        index=0,
        key="sel_platform",
    )

    if platform == "Kalshi":
        kalshi_ask = st.number_input(
            "Kalshi Ask ($)",
            min_value=0.01,
            max_value=0.99,
            value=0.50,
            step=0.01,
            format="%.2f",
            key="kalshi_ask",
        )
        fee = kalshi_fee(kalshi_ask)
        hurdle = min(0.999, kalshi_ask + fee)
        st.caption(f"Ask ${kalshi_ask:.2f} + fee ${fee:.3f} = {hurdle * 100:.1f}% break-even")
    elif platform == "PrizePicks":
        pp_type = st.selectbox(
            "Entry type",
            ["5-Pick Flex (~54.34%)", "6-Pick Flex (~54.21%)", "Custom hurdle %"],
            index=0,
            key="pp_type",
        )
        if pp_type.startswith("5-Pick"):
            hurdle = 0.5434
        elif pp_type.startswith("6-Pick"):
            hurdle = 0.5421
        else:
            hurdle = st.number_input("Custom hurdle %", 30.0, 85.0, 54.34, 0.1) / 100.0
        st.caption(f"PrizePicks break-even hurdle: {hurdle * 100:.2f}%")
    else:
        ud_type = st.selectbox(
            "Entry type",
            ["Standard (~54.95%)", "Custom / discounted %"],
            index=0,
            key="ud_type",
        )
        if ud_type.startswith("Standard"):
            hurdle = 0.5495
        else:
            hurdle = st.number_input("Custom hurdle %", 30.0, 85.0, 54.95, 0.1) / 100.0
        st.caption(f"Underdog break-even hurdle: {hurdle * 100:.2f}%")

    # Read Step 1 manual/auto state BEFORE rendering Hero Verdict so Hero updates instantly
    cur_tier_sel = st.session_state.get(f"s1_tier_{active_prop_key}", "Auto (from live APIs)")
    cur_src_sel = st.session_state.get(f"s1_src_{active_prop_key}", "Auto (The Odds API)")
    cur_sharp_line = safe_float(st.session_state.get(f"s1_line_{active_prop_key}"), platform_line)
    cur_over_raw = st.session_state.get(f"s1_over_{active_prop_key}", "")
    cur_under_raw = st.session_state.get(f"s1_under_{active_prop_key}", "")
    cur_open_line = safe_float(st.session_state.get(f"s1_open_{active_prop_key}"), platform_line)

    # Resolve active sharp odds (manual entries always override live auto-fill immediately)
    man_over = parse_american_odds(cur_over_raw)
    man_under = parse_american_odds(cur_under_raw)
    if man_over is not None and man_under is not None:
        eff_over = man_over
        eff_under = man_under
        if cur_tier_sel == "Auto (from live APIs)":
            # If live API returned Pinnacle/backup use it; if user typed odds manually, assume Tier 2 backup
            if auto_prop.get("anchor_tier") != "Tier 3 (Missing)" and (
                man_over == auto_prop.get("over_odds") and man_under == auto_prop.get("under_odds")
            ):
                eff_tier = auto_prop["anchor_tier"]
            else:
                eff_tier = "Tier 2 (DK + FD / 2+ books backup)"
        else:
            eff_tier = cur_tier_sel
        eff_source = auto_prop["anchor_source"] if cur_src_sel == "Auto (The Odds API)" else cur_src_sel
    else:
        eff_over = None
        eff_under = None
        eff_tier = "Tier 3 (Missing)" if cur_tier_sel == "Auto (from live APIs)" else cur_tier_sel
        eff_source = "Missing" if cur_src_sel == "Auto (The Odds API)" else cur_src_sel

    fair_over, fair_under = power_devig(eff_over, eff_under)
    has_sharp_anchor = fair_over is not None and fair_under is not None and eff_tier != "Tier 3 (Missing)"

    # Read Step 2 / Step 3 / Step 4 state for Hero Verdict math
    baseline_data, baseline_status = fetch_player_baseline(sport, clean_player, stat_label)

    # Step 3 defaults tied STRICTLY to selected_game (never stale!)
    if selected_game:
        def_home = selected_game["home_team"]
        def_spread = float(selected_game["home_spread"])
        def_total = float(selected_game["total"])
    else:
        def_home = ""
        def_spread = 0.0
        def_total = 45.5 if sport == "NFL" else 225.5

    cur_home = st.session_state.get(f"home_team_{active_game_key}", def_home)
    cur_spread = safe_float(st.session_state.get(f"spread_{active_game_key}"), def_spread)
    cur_total = safe_float(st.session_state.get(f"total_{active_game_key}"), def_total)
    cur_b2b = bool(st.session_state.get(f"b2b_{active_game_key}", False))

    # Weather (NFL outdoor wind)
    wx_data, wx_note = fetch_stadium_weather(cur_home) if sport == "NFL" and cur_home else (None, "Ready")
    wind_mph = safe_float((wx_data or {}).get("wind_mph"), 0.0)
    is_dome = bool((wx_data or {}).get("dome", False))

    # Step 2 overrides
    override_proj_on = bool(st.session_state.get(f"s2_ovr_on_{active_prop_key}", False))
    override_proj_val = safe_float(st.session_state.get(f"s2_ovr_val_{active_prop_key}"), platform_line or 0.0)
    scorer_out = bool(st.session_state.get(f"s2_vac_{active_prop_key}", False))
    role_note_boost = 0.04 if scorer_out and sport == "NBA" else 0.0

    raw_baseline = (
        override_proj_val
        if override_proj_on and override_proj_val > 0
        else (baseline_data["blend_proj"] if baseline_data else None)
    )

    # Step 3 script adjustment (±1% to ±5% cap, never double-count Pinnacle)
    script_adj = 0.0
    if sport == "NFL" and not is_dome and wind_mph >= 15.0:
        if stat_label in ("Pass Attempts", "Passing Yards", "Pass TDs", "Receptions", "Receiving Yards"):
            script_adj -= 0.03
        elif stat_label in ("Carries", "Rushing Yards"):
            script_adj += 0.02
    if sport == "NBA":
        if abs(cur_spread) >= 11.5:
            script_adj -= 0.03
        if cur_b2b:
            script_adj -= 0.02
    script_adj = max(-0.05, min(0.05, script_adj))

    # Step 4 volatility curve
    vol_map = NFL_VOLATILITY if sport == "NFL" else NBA_VOLATILITY
    default_mult, right_skewed, curve_desc = vol_map.get(stat_label, (0.40, False, "Symmetric bell curve"))
    rb_role = st.session_state.get(f"s4_rb_role_{active_prop_key}", "Standard (0.56×)")
    if sport == "NFL" and stat_label == "Rushing Yards":
        if "Workhorse" in rb_role:
            default_mult = 0.42
        elif "Committee" in rb_role:
            default_mult = 0.63

    vol_driver = st.session_state.get(f"s4_driver_{active_prop_key}", "Volume-driven")
    adj_proj = raw_baseline * (1.0 + role_note_boost + script_adj) if raw_baseline is not None else None
    sd_val = (adj_proj * default_mult) if adj_proj is not None else None

    model_prob_over: Optional[float] = None
    if adj_proj is not None and sd_val is not None and platform_line > 0:
        model_prob_over = prob_over_distribution(platform_line, adj_proj, sd_val, right_skewed)

    # Combine Sharp Anchor (60%) + Model/Role/Script (40%) when both exist, or pure Sharp Anchor
    true_over_low: Optional[float] = None
    true_over_high: Optional[float] = None
    line_mismatch_flag = (
        cur_sharp_line > 0 and platform_line > 0 and abs(cur_sharp_line - platform_line) >= 0.5
    ) or bool(auto_prop.get("line_mismatch"))

    if has_sharp_anchor and fair_over is not None:
        if model_prob_over is not None:
            blended = 0.60 * fair_over + 0.40 * model_prob_over
            spread_band = 0.02 if eff_tier.startswith("Tier 1") else 0.035
        else:
            blended = fair_over
            spread_band = 0.02 if eff_tier.startswith("Tier 1") else 0.03
        if line_mismatch_flag:
            spread_band += 0.03
        true_over_low = max(0.01, blended - spread_band)
        true_over_high = min(0.99, blended + spread_band)
    elif model_prob_over is not None:
        # Still missing sharp anchor — keep status MISSING DATA per no-guessing rule
        true_over_low = None
        true_over_high = None

    # Active side true range
    if true_over_low is not None and true_over_high is not None:
        if side == "Over":
            true_low, true_high = true_over_low, true_over_high
            opp_low = 1.0 - true_over_high
        else:
            true_low, true_high = 1.0 - true_over_high, 1.0 - true_over_low
            opp_low = true_over_low
    else:
        true_low = true_high = opp_low = None

    # Confidence cap rules
    if not has_sharp_anchor:
        confidence = "Low"
    elif eff_tier.startswith("Tier 1") and not line_mismatch_flag:
        confidence = "High"
    elif eff_tier.startswith("Tier 2") and not line_mismatch_flag:
        confidence = "Medium"
    else:
        confidence = "Low"
    if vol_driver == "Efficiency-driven" and confidence == "High":
        confidence = "Medium"

    # Verdict gate (Step 5: single-leg first)
    edge_pct: Optional[float] = None
    suggested_stake = 0.0
    dollar_ev = 0.0
    verdict_key = "missing"
    verdict_label = "MISSING DATA"
    verdict_sub = "Pick a player and enter or load sharp odds in Step 1 below — nothing is guessed."
    biggest_risk = "Key sharp odds or exact line details are missing."

    if true_low is not None and true_high is not None and platform_line > 0 and clean_player:
        edge_pct = (true_low - hurdle) * 100.0
        opp_edge_pct = (opp_low - hurdle) * 100.0 if opp_low is not None else -99.0

        # Sizing rules
        if st.session_state["sizing_mode"].startswith("Tiered"):
            base_stake = (
                st.session_state["strong_stake"]
                if confidence == "High" and edge_pct >= 3.0
                else st.session_state["std_stake"]
            )
            if confidence == "Low" or vol_driver == "Efficiency-driven":
                base_stake = round(base_stake * 0.5, 2)
        else:
            # Conservative quarter-Kelly
            p_win = true_low
            b = (1.0 - hurdle) / max(hurdle, 0.01)
            q = 1.0 - p_win
            kelly = max(0.0, (b * p_win - q) / max(b, 0.01)) * 0.25
            base_stake = round(min(st.session_state["daily_cap"], st.session_state["bankroll"] * kelly), 2)

        if edge_pct >= 0.5:
            verdict_key = "play"
            verdict_label = "PLAY"
            suggested_stake = min(base_stake, st.session_state["daily_cap"])
            dollar_ev = suggested_stake * ((true_low / max(hurdle, 0.01)) - 1.0)
            verdict_sub = f"{platform} · Low-end true chance clears the {hurdle * 100:.1f}% hurdle."
            if line_mismatch_flag:
                biggest_risk = f"Line gap between sharp line ({cur_sharp_line:g}) and platform line ({platform_line:g})."
            elif vol_driver == "Efficiency-driven":
                biggest_risk = "Efficiency-driven prop carries higher variance — keep stake small."
            else:
                biggest_risk = f"Role/minutes variance and late injury news on {clean_player}."
        elif opp_edge_pct >= 1.0:
            opp_side = "Under" if side == "Over" else "Over"
            verdict_key = "flip"
            verdict_label = f"FLIP TO {opp_side.upper()}"
            verdict_sub = f"{platform} · Current side trails hurdle; check {opp_side} instead."
            biggest_risk = f"Market leans strongly toward {opp_side} relative to the {hurdle * 100:.1f}% hurdle."
        else:
            verdict_key = "pass"
            verdict_label = "PASS"
            verdict_sub = f"{platform} · Low-end true chance ({true_low * 100:.1f}%) is below the {hurdle * 100:.1f}% hurdle."
            biggest_risk = "Insufficient edge after platform fee and vig stripping."

    # Anchor short display
    if eff_tier.startswith("Tier 1"):
        anchor_short = "T1 Pin"
    elif eff_tier.startswith("Tier 2"):
        anchor_short = "T2 Backup"
    else:
        anchor_short = "T3 Missing"

    edge_txt = f"{edge_pct:+.1f}%" if edge_pct is not None else "Missing"
    edge_cls = "play" if (edge_pct is not None and edge_pct >= 0.5) else ("amber" if edge_pct is None else "muted")
    true_txt = f"{true_low * 100:.1f}–{true_high * 100:.1f}%" if true_low is not None and true_high is not None else "Missing"
    ev_txt = f"${dollar_ev:+.2f}" if suggested_stake > 0 else "$0.00"
    ev_cls = "play" if dollar_ev > 0 else ("amber" if verdict_key == "missing" else "muted")

    # -------------------------------------------------------------------------
    # Hero Verdict Card (2x3 mini-grid)
    # -------------------------------------------------------------------------
    hero_player = clean_player if clean_player else "Select a player"
    hero_line = f"{platform_line:g}" if platform_line > 0 else "—"
    st.markdown(
        f"""
        <div class="hero-card {verdict_key}">
          <div class="hero-top">
            <span class="verdict-pill {verdict_key}">{verdict_label}</span>
            <span class="conf-pill">Confidence: {confidence}</span>
          </div>
          <div class="hero-title">{hero_player} · {side} {hero_line} {stat_label}</div>
          <div class="hero-sub">{verdict_sub}</div>
          <div class="mini-grid">
            <div class="mini-tile">
              <div class="mini-label">Hurdle</div>
              <div class="mini-val">{hurdle * 100:.1f}%</div>
            </div>
            <div class="mini-tile">
              <div class="mini-label">True %</div>
              <div class="mini-val">{true_txt}</div>
            </div>
            <div class="mini-tile">
              <div class="mini-label">Edge</div>
              <div class="mini-val {edge_cls}">{edge_txt}</div>
            </div>
            <div class="mini-tile">
              <div class="mini-label">Stake</div>
              <div class="mini-val">${suggested_stake:.2f}</div>
            </div>
            <div class="mini-tile">
              <div class="mini-label">$ EV</div>
              <div class="mini-val {ev_cls}">{ev_txt}</div>
            </div>
            <div class="mini-tile">
              <div class="mini-label">Anchor</div>
              <div class="mini-val">{anchor_short}</div>
            </div>
          </div>
          <div class="risk-box {verdict_key}">
            <strong>Biggest risk:</strong> {biggest_risk}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Save pick to log", type="primary", use_container_width=True):
        if not clean_player:
            st.warning("Pick or type a player name first.")
        else:
            new_row = {
                "Date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "Sport": sport,
                "Matchup": matchup_choice,
                "Player": clean_player,
                "Stat": stat_label,
                "Side": side,
                "Line": platform_line,
                "Platform": platform,
                "Hurdle %": round(hurdle * 100.0, 2),
                "True %": round(true_low * 100.0, 1) if true_low is not None else None,
                "Edge %": round(edge_pct, 1) if edge_pct is not None else None,
                "Confidence": confidence,
                "Anchor": anchor_short,
                "Verdict": verdict_label,
                "Stake $": round(suggested_stake, 2),
                "$ EV": round(dollar_ev, 2),
                "Pinnacle Close (American)": "",
                "CLV %": None,
                "Result": "Pending",
                "Biggest Risk": biggest_risk,
            }
            st.session_state["bet_log"] = pd.concat(
                [pd.DataFrame([new_row]), st.session_state["bet_log"]], ignore_index=True
            )
            st.success(f"Saved {clean_player} {side} {hero_line} {stat_label} to Log.")

    # -------------------------------------------------------------------------
    # STEP 1 DRAWER — CRITICAL FIX #2 (Always show manual Over/Under inputs!)
    # -------------------------------------------------------------------------
    with st.expander("Step 1 · Sharp Odds & Line Movement", expanded=False):
        st.markdown(f"**Anchor:** {eff_tier} ({eff_source})")

        st.selectbox(
            "Anchor Tier",
            ANCHOR_OPTIONS,
            key=f"s1_tier_{active_prop_key}",
            help="Leave on Auto to use live APIs, or pick a tier when typing sharp odds manually.",
        )
        st.selectbox(
            "Source",
            SOURCE_OPTIONS,
            key=f"s1_src_{active_prop_key}",
            help="Track where you checked the sharp two-way odds.",
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            st.number_input(
                "Sharp Line",
                min_value=0.0,
                max_value=500.0,
                step=0.5,
                format="%.2f",
                key=f"s1_line_{active_prop_key}",
            )
        with c2:
            st.text_input(
                "Over Odds",
                placeholder="e.g. -112",
                key=f"s1_over_{active_prop_key}",
            )
        with c3:
            st.text_input(
                "Under Odds",
                placeholder="e.g. -108",
                key=f"s1_under_{active_prop_key}",
            )

        if fair_over is not None and fair_under is not None:
            st.markdown(
                f'<div class="devig-strip">⚡ Stripped fair odds (Power method): '
                f'<strong>Over {fair_over * 100:.1f}%</strong> · '
                f'<strong>Under {fair_under * 100:.1f}%</strong></div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="hint-box">Enter both Over and Under American odds (like <strong>-112</strong> and <strong>-108</strong>) to strip vig and update the Verdict card immediately.</div>',
                unsafe_allow_html=True,
            )

        st.number_input(
            "Opening line (track movement)",
            min_value=0.0,
            max_value=500.0,
            step=0.5,
            format="%.2f",
            key=f"s1_open_{active_prop_key}",
        )
        if cur_open_line > 0 and cur_sharp_line > 0 and cur_open_line != cur_sharp_line:
            shift = cur_sharp_line - cur_open_line
            st.caption(f"Line movement: {cur_open_line:g} → {cur_sharp_line:g} ({shift:+.1f})")

        if line_mismatch_flag:
            note_txt = auto_prop.get("mismatch_note") or (
                f"Sharp line ({cur_sharp_line:g}) differs from platform line ({platform_line:g})."
            )
            st.markdown(f'<div class="warn-box">⚠ Line check: {note_txt}</div>', unsafe_allow_html=True)

        if platform_line > 0 and abs(platform_line - round(platform_line)) < 1e-6:
            st.caption("Whole-number line: push risk is active if the player lands exactly on this number.")

        # Market Sanity Check (>8% gap)
        if has_sharp_anchor and fair_over is not None and model_prob_over is not None:
            gap = abs(model_prob_over - fair_over) * 100.0
            if gap > 8.0:
                st.markdown(
                    f'<div class="warn-box">⚠ Market Sanity Check ({gap:.1f}% gap): '
                    'Ask yourself: what does the market know that I don\'t?</div>',
                    unsafe_allow_html=True,
                )

    # -------------------------------------------------------------------------
    # STEP 2 DRAWER — Role & Circles Off Helper
    # -------------------------------------------------------------------------
    with st.expander("Step 2 · Role & Usage Check", expanded=False):
        if baseline_data:
            st.markdown(
                f"**{baseline_data['source']} baseline ({baseline_data['games']} valid games):** "
                f"Last 10 avg **{baseline_data['l10_avg']:.2f}** · Season avg **{baseline_data['szn_avg']:.2f}** · "
                f"Blended **{baseline_data['blend_proj']:.2f}**"
            )
        else:
            st.markdown(f"**Free game-log baseline is {baseline_status} for this player right now.**")

        ovr_on = st.checkbox(
            "Override baseline with my own projection",
            key=f"s2_ovr_on_{active_prop_key}",
        )
        if ovr_on:
            st.number_input(
                "My baseline projection",
                min_value=0.0,
                max_value=500.0,
                value=float(platform_line or 0.0),
                step=0.5,
                key=f"s2_ovr_val_{active_prop_key}",
            )

        if sport == "NBA":
            st.markdown(
                '<div class="hint-box">'
                '<strong>Circles Off NBA method:</strong> blend 75% last 10 / 25% season minutes, '
                '50% last 10 / 50% season shot attempts per minute, and do not chase hot last-10 3P% '
                '(regresses toward full season + half-weight last season + league-average cushion: '
                '100 2s, 200 3s, 25 FTs). Avoid raw hit rates at extremes (18/20 ≈ 86%, 20/20 ≈ 92%).'
                '</div>',
                unsafe_allow_html=True,
            )
            st.checkbox(
                "Leading scorer out 5+ games (+1.7 min / +11% shots/min boost)",
                key=f"s2_vac_{active_prop_key}",
            )
        else:
            st.markdown(
                '<div class="hint-box">'
                '<strong>NFL opportunity floors:</strong> QB ≥25 pass att · RB ≥10 carries · WR/TE ≥4 targets. '
                'Check snap share, route participation, target share, TPRR, and red-zone usage.'
                '</div>',
                unsafe_allow_html=True,
            )

    # -------------------------------------------------------------------------
    # STEP 3 DRAWER — CRITICAL FIX #1 (Keyed strictly to active_game_key!)
    # -------------------------------------------------------------------------
    with st.expander("Step 3 · Game Script & Wind", expanded=False):
        s3_spread = st.number_input(
            "Home team spread",
            min_value=-40.0,
            max_value=40.0,
            value=def_spread,
            step=0.5,
            format="%.2f",
            key=f"spread_{active_game_key}",
        )
        s3_total = st.number_input(
            "Game total (O/U)",
            min_value=20.0,
            max_value=300.0,
            value=def_total,
            step=0.5,
            format="%.2f",
            key=f"total_{active_game_key}",
        )
        s3_home = st.text_input(
            "Home team",
            value=def_home,
            key=f"home_team_{active_game_key}",
        )

        implied_home = (s3_total - s3_spread) / 2.0
        implied_away = (s3_total + s3_spread) / 2.0
        st.markdown(
            f"**Implied team total:** {s3_home or 'Home'} **{implied_home:.1f}** · Away **{implied_away:.1f}**"
        )

        if sport == "NBA":
            st.checkbox("Back-to-back game (0 days rest)", key=f"b2b_{active_game_key}")
            if abs(s3_spread) >= 11.5:
                st.caption("Blowout watch: 11.5+ spread trims starter minutes (−3% adjustment).")
        else:
            if is_dome:
                st.caption("Stadium weather: Dome / indoor (no wind impact).")
            elif wx_data:
                wind_flag = "⚠ High wind (15+ mph)" if wind_mph >= 15.0 else "Normal wind"
                st.caption(
                    f"Stadium weather: {wind_mph:.1f} mph · {wx_data['temp_f']:.0f}°F · {wind_flag}"
                )
            else:
                st.caption(f"Stadium weather: {wx_note}")

        active_notes = []
        if role_note_boost > 0:
            active_notes.append(f"+{role_note_boost * 100:.0f}% star out usage boost")
        if script_adj != 0:
            active_notes.append(f"{script_adj * 100:+.0f}% script/weather filter")
        st.caption("Active adjustments: " + (", ".join(active_notes) if active_notes else "None (neutral)"))

    # -------------------------------------------------------------------------
    # STEP 4 DRAWER — Range, Skew & Alternate-Line Ladder
    # -------------------------------------------------------------------------
    with st.expander("Step 4 · Range, Skew & Alternate Ladder", expanded=False):
        if sport == "NFL" and stat_label == "Rushing Yards":
            st.selectbox(
                "RB workload shape",
                ["Standard (0.56×)", "Workhorse 80+ ypg (0.42×)", "Committee <60 ypg (0.63×)"],
                key=f"s4_rb_role_{active_prop_key}",
            )
        st.selectbox(
            "Uncertainty driver",
            ["Volume-driven", "Efficiency-driven"],
            key=f"s4_driver_{active_prop_key}",
            help="Efficiency-driven props swing wider — size down when unsure.",
        )
        st.markdown(f"**Spread multiplier:** {default_mult:.2f}× · {curve_desc}")

        if adj_proj is not None and sd_val is not None and platform_line > 0:
            med_val = lognormal_median(adj_proj, sd_val) if right_skewed else adj_proj
            st.markdown(
                f"Projected Average (Mean): **{adj_proj:.1f}** · Typical Game (Median): **{med_val:.1f}**"
            )
            step = 1.0 if platform_line < 20 else (2.5 if platform_line < 60 else 5.0)
            ladder_rows = []
            for delta in (-2, -1, 0, 1, 2):
                ln = max(0.5, round((platform_line + delta * step) * 2.0) / 2.0)
                po = prob_over_distribution(ln, adj_proj, sd_val, right_skewed)
                ladder_rows.append(
                    {
                        "Line": ln,
                        "True Over %": f"{po * 100:.1f}%",
                        "Fair Over": prob_to_american(po),
                        "Fair Under": prob_to_american(1.0 - po),
                    }
                )
            st.dataframe(pd.DataFrame(ladder_rows), hide_index=True, use_container_width=True)
        else:
            st.caption("Add a baseline in Step 2 (or wait for free game logs) to see the Mean vs. Median ladder.")

    # -------------------------------------------------------------------------
    # Bankroll & Sizing Drawer
    # -------------------------------------------------------------------------
    with st.expander("Bankroll & Sizing", expanded=False):
        st.session_state["sizing_mode"] = st.radio(
            "Sizing style",
            ["Tiered Dollar ($0.50 / $1.00)", "Conservative Kelly (25%)"],
            index=0 if st.session_state["sizing_mode"].startswith("Tiered") else 1,
            horizontal=True,
        )
        b1, b2 = st.columns(2)
        with b1:
            st.session_state["bankroll"] = st.number_input(
                "Total bankroll ($)", 5.0, 50000.0, float(st.session_state["bankroll"]), 1.0
            )
            st.session_state["std_stake"] = st.number_input(
                "Standard play ($)", 0.10, 5000.0, float(st.session_state["std_stake"]), 0.10
            )
        with b2:
            st.session_state["strong_stake"] = st.number_input(
                "Strong / High-conf ($)", 0.10, 5000.0, float(st.session_state["strong_stake"]), 0.10
            )
            st.session_state["daily_cap"] = st.number_input(
                "Daily cap ($)", 0.50, 10000.0, float(st.session_state["daily_cap"]), 0.50
            )

    # -------------------------------------------------------------------------
    # 3 Quick Spot-Check Questions
    # -------------------------------------------------------------------------
    with st.expander("Missing data? 3 quick spot-check questions", expanded=False):
        st.markdown(
            """
1. **What are the exact two-way Over/Under odds on this line** from Pinnacle (The Odds API), DraftKings/FanDuel, Betwatch.io, WagerWise, PropCruncher, OddsPortal, or SportsGameOdds?
2. **Has any starter or high-usage teammate been ruled out** (or placed on a minutes/snap limit) in the last 2 hours?
3. **Is this a single-leg Kalshi play or part of a PrizePicks / Underdog slip**, and what is the exact posted line & payout hurdle?
            """
        )


# =============================================================================
# TAB 2: SLATE & SGP
# =============================================================================
with tab_sgp:
    st.markdown("### Saved Picks Summary")
    log_df = st.session_state["bet_log"]
    if log_df.empty:
        st.info("No picks saved yet. Check a prop on the Slip tab and tap **Save pick to log**.")
    else:
        show_cols = ["Player", "Stat", "Side", "Line", "Hurdle %", "True %", "Edge %", "Confidence", "Verdict", "Stake $", "$ EV"]
        existing = [c for c in show_cols if c in log_df.columns]
        st.dataframe(log_df[existing].head(20), hide_index=True, use_container_width=True)

        st.markdown("#### Biggest Risk (latest picks)")
        for _, r in log_df.head(5).iterrows():
            st.markdown(f"- **{r['Player']} ({r['Side']} {r['Line']} {r['Stat']}):** {r['Biggest Risk']}")

    st.markdown("### Step 6 · Same-Game Parlay & 5-Leg Check")
    st.caption("Skipped lightly for single-leg plays (Kalshi / straight bets). Never let a parlay rescue a losing single.")

    template = st.selectbox(
        "Correlation template",
        [
            "Custom",
            "NFL: Leading RB + Trailing QB/WR1",
            "NBA: PG Assists + Roll-Man Points/Rebounds",
        ],
    )
    if template == "NFL: Leading RB + Trailing QB/WR1":
        default_script = "One team controls the clock with the run while the trailing team throws to catch up."
    elif template == "NBA: PG Assists + Roll-Man Points/Rebounds":
        default_script = "Heavy pick-and-roll volume feeds both the point guard's assists and the big man's finishes."
    else:
        default_script = ""

    game_script = st.text_input("1-sentence game script", value=default_script, placeholder="State who leads and how pace plays out.")
    st.caption("Reminder: **No Filler Leans** — every leg must pass Step 5 on its own.")

    n_legs = st.slider("Number of legs to check", 2, 5, 2)
    hurts_count = 0
    combined_prob = 1.0
    for i in range(1, n_legs + 1):
        with st.container():
            lc1, lc2, lc3 = st.columns([2, 1, 1])
            with lc1:
                leg_name = st.text_input(f"Leg {i}", placeholder="Player + Prop", key=f"sgp_name_{i}")
            with lc2:
                leg_fit = st.selectbox("Fit", ["Adds", "Neutral", "Hurts"], key=f"sgp_fit_{i}")
            with lc3:
                leg_p = st.number_input("Low %", 10.0, 95.0, 55.0, 0.5, key=f"sgp_p_{i}")
            st.text_input(f"Why (1 sentence)", placeholder="How it fits the game script", key=f"sgp_why_{i}")
            if leg_fit == "Hurts":
                hurts_count += 1
            combined_prob *= leg_p / 100.0

    payout_mult = st.number_input("Actual slip payout multiplier (e.g., 3.0x, 10.0x, 20.0x)", 1.5, 100.0, 3.0, 0.5)
    breakeven_slip = 1.0 / payout_mult
    if hurts_count >= 2:
        st.warning(f"⚠ {hurts_count} legs Hurt each other under this game script. Consider cutting a leg.")
    st.markdown(
        f"**Naive independent hit %:** {combined_prob * 100:.2f}% · "
        f"**Payout break-even %:** {breakeven_slip * 100:.2f}% "
        "(Note: sportsbooks and DFS apps trim correlated payouts.)"
    )
    if game_script:
        st.caption(f"Script locked: {game_script}")


# =============================================================================
# TAB 3: LIVE FEED
# =============================================================================
with tab_feed:
    feed_sport = st.radio("Feed sport", ["NBA", "NFL"], horizontal=True, key="feed_sport_radio")
    f_tab1, f_tab2, f_tab3 = st.tabs(["Scores", "Injuries", "Kalshi"])

    with f_tab1:
        sb_rows, sb_status = fetch_espn_scoreboard(feed_sport)
        st.caption(f"ESPN scoreboard status: {sb_status}")
        if sb_rows:
            st.dataframe(pd.DataFrame(sb_rows), hide_index=True, use_container_width=True)
        else:
            st.info("No live scoreboard games found right now.")

    with f_tab2:
        inj_rows, inj_status = fetch_espn_injuries(feed_sport)
        st.caption(f"ESPN injury report status: {inj_status}")
        filter_q = st.text_input("Filter team or player", "", key="inj_filter")
        if inj_rows:
            idf = pd.DataFrame(inj_rows)
            if filter_q:
                m = (
                    idf["Team"].str.contains(filter_q, case=False, na=False)
                    | idf["Player"].str.contains(filter_q, case=False, na=False)
                )
                idf = idf[m]
            st.dataframe(idf.head(60), hide_index=True, use_container_width=True)
        else:
            st.info("No injury rows loaded.")

    with f_tab3:
        k_search = st.text_input("Search Kalshi markets", "", placeholder="e.g. Lakers, Chiefs, points", key="k_search")
        k_rows, k_status = fetch_kalshi_markets(k_search)
        st.caption(f"Kalshi status: {k_status} (combo tickers, empty asks, and zero-volume rows hidden)")
        if k_rows:
            st.dataframe(pd.DataFrame(k_rows).head(40), hide_index=True, use_container_width=True)
        else:
            st.info("No matching liquid Kalshi markets found right now.")


# =============================================================================
# TAB 4: LOG (CLV & CALIBRATION + CSV BACKUP/RESTORE)
# =============================================================================
with tab_log:
    st.markdown("### Post-Bet CLV & Calibration Log")
    lc_a, lc_b = st.columns(2)
    with lc_a:
        csv_bytes = st.session_state["bet_log"].to_csv(index=False).encode("utf-8")
        st.download_button(
            "Download Log (CSV)",
            data=csv_bytes,
            file_name="prop_analyst_log.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with lc_b:
        uploaded = st.file_uploader("Upload Saved Log (CSV)", type=["csv"], label_visibility="collapsed")
        if uploaded is not None:
            try:
                loaded_df = pd.read_csv(io.BytesIO(uploaded.read()))
                for col in LOG_COLUMNS:
                    if col not in loaded_df.columns:
                        loaded_df[col] = None
                st.session_state["bet_log"] = loaded_df[LOG_COLUMNS]
                st.success(f"Restored {len(loaded_df)} saved pick(s).")
            except Exception:
                st.error("Could not read that CSV file.")

    if st.session_state["bet_log"].empty:
        st.info("Your bet log is empty. Save picks from the Slip tab or upload a previous CSV backup.")
    else:
        edited = st.data_editor(
            st.session_state["bet_log"],
            use_container_width=True,
            hide_index=True,
            num_rows="dynamic",
            column_config={
                "Result": st.column_config.SelectboxColumn("Result", options=["Pending", "Win", "Loss", "Push"]),
            },
            key="log_editor",
        )
        # Recompute CLV % when Pinnacle Close is entered
        if "Pinnacle Close (American)" in edited.columns and "Hurdle %" in edited.columns:
            clvs: List[Optional[float]] = []
            for _, row in edited.iterrows():
                close_odds = parse_american_odds(row.get("Pinnacle Close (American)"))
                close_imp = american_to_implied(close_odds)
                hurdle_pct = safe_float(row.get("Hurdle %"), 0.0)
                if close_imp is not None and hurdle_pct > 0:
                    clvs.append(round((close_imp * 100.0) - hurdle_pct, 2))
                else:
                    clvs.append(None)
            edited["CLV %"] = clvs
        st.session_state["bet_log"] = edited

        settled = edited[edited["Result"].isin(["Win", "Loss", "Push"])]
        if not settled.empty:
            cal = (
                settled.groupby("Confidence")["Result"]
                .agg(
                    Picks="count",
                    Wins=lambda s: int((s == "Win").sum()),
                )
                .reset_index()
            )
            cal["Win %"] = (cal["Wins"] / cal["Picks"] * 100.0).round(1)
            st.markdown("#### Calibration (Low / Medium / High)")
            st.dataframe(cal, hide_index=True, use_container_width=True)