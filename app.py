"""
NFL & NBA Player Prop Analyst (Version 1.0)
Plain-English Streamlit web app for single-leg player prop evaluation,
same-game parlay checks, and post-bet CLV & calibration tracking.
"""

from __future__ import annotations

import datetime as dt
import math
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Page Setup & Mobile-Friendly Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="NFL & NBA Player Prop Analyst",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

CUSTOM_CSS = """
<style>
    /* Comfortable mobile padding & readable typography */
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 3rem;
        max-width: 1120px;
    }
    /* Larger touch targets for phones */
    .stButton > button {
        min-height: 44px;
        border-radius: 10px;
        font-weight: 600;
    }
    /* Status badges */
    .status-pill {
        display: inline-block;
        padding: 4px 10px;
        border-radius: 999px;
        font-size: 0.80rem;
        font-weight: 600;
        margin: 2px 6px 2px 0;
        line-height: 1.4;
    }
    .pill-loaded {
        background-color: #e6f4ea;
        color: #137333;
        border: 1px solid #b7dfc1;
    }
    .pill-missing {
        background-color: #fef7e0;
        color: #8a5a00;
        border: 1px solid #f4d88a;
    }
    .pill-limit {
        background-color: #fce8e6;
        color: #a50e0e;
        border: 1px solid #f5b9b4;
    }
    .pill-play {
        background-color: #e6f4ea;
        color: #0d652d;
        border: 1px solid #a8dab5;
    }
    .pill-pass {
        background-color: #f1f3f4;
        color: #3c4043;
        border: 1px solid #dadce0;
    }
    .pill-flip {
        background-color: #e8f0fe;
        color: #1967d2;
        border: 1px solid #aecbfa;
    }
    .metric-card {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 10px;
    }
    .metric-label {
        font-size: 0.78rem;
        color: #475569;
        margin-bottom: 2px;
    }
    .metric-value {
        font-size: 1.15rem;
        font-weight: 700;
        color: #0f172a;
    }
    .section-card {
        background: #ffffff;
        border: 1px solid #e5e7eb;
        border-radius: 12px;
        padding: 14px 16px;
        margin-bottom: 14px;
    }
</style>
"""
st.markdown(CUSTOM_CSS, unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Reference Data: Team Names, Stadiums, Markets & Optional Anchor Sources
# ---------------------------------------------------------------------------
NFL_TEAM_ABBR: Dict[str, str] = {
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

NBA_TEAM_ABBR: Dict[str, str] = {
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
    "Los Angeles Clippers": "LAC",
    "LA Clippers": "LAC",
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

NFL_STADIUMS: Dict[str, Dict[str, Any]] = {
    "ARI": {"name": "State Farm Stadium (Glendale, AZ)", "lat": 33.5276, "lon": -112.2626, "dome": True},
    "ATL": {"name": "Mercedes-Benz Stadium (Atlanta, GA)", "lat": 33.7554, "lon": -84.4010, "dome": True},
    "BAL": {"name": "M&T Bank Stadium (Baltimore, MD)", "lat": 39.2780, "lon": -76.6227, "dome": False},
    "BUF": {"name": "Highmark Stadium (Orchard Park, NY)", "lat": 42.7738, "lon": -78.7870, "dome": False},
    "CAR": {"name": "Bank of America Stadium (Charlotte, NC)", "lat": 35.2258, "lon": -80.8528, "dome": False},
    "CHI": {"name": "Soldier Field (Chicago, IL)", "lat": 41.8623, "lon": -87.6167, "dome": False},
    "CIN": {"name": "Paycor Stadium (Cincinnati, OH)", "lat": 39.0955, "lon": -84.5161, "dome": False},
    "CLE": {"name": "Huntington Bank Field (Cleveland, OH)", "lat": 41.5061, "lon": -81.6995, "dome": False},
    "DAL": {"name": "AT&T Stadium (Arlington, TX)", "lat": 32.7473, "lon": -97.0945, "dome": True},
    "DEN": {"name": "Empower Field at Mile High (Denver, CO)", "lat": 39.7439, "lon": -105.0201, "dome": False},
    "DET": {"name": "Ford Field (Detroit, MI)", "lat": 42.3400, "lon": -83.0456, "dome": True},
    "GB":  {"name": "Lambeau Field (Green Bay, WI)", "lat": 44.5013, "lon": -88.0622, "dome": False},
    "HOU": {"name": "NRG Stadium (Houston, TX)", "lat": 29.6847, "lon": -95.4107, "dome": True},
    "IND": {"name": "Lucas Oil Stadium (Indianapolis, IN)", "lat": 39.7601, "lon": -86.1639, "dome": True},
    "JAX": {"name": "EverBank Stadium (Jacksonville, FL)", "lat": 30.3240, "lon": -81.6373, "dome": False},
    "KC":  {"name": "Arrowhead Stadium (Kansas City, MO)", "lat": 39.0489, "lon": -94.4839, "dome": False},
    "LA":  {"name": "SoFi Stadium (Inglewood, CA)", "lat": 33.9535, "lon": -118.3390, "dome": True},
    "LAC": {"name": "SoFi Stadium (Inglewood, CA)", "lat": 33.9535, "lon": -118.3390, "dome": True},
    "LAR": {"name": "SoFi Stadium (Inglewood, CA)", "lat": 33.9535, "lon": -118.3390, "dome": True},
    "LV":  {"name": "Allegiant Stadium (Las Vegas, NV)", "lat": 36.0909, "lon": -115.1833, "dome": True},
    "MIA": {"name": "Hard Rock Stadium (Miami Gardens, FL)", "lat": 25.9580, "lon": -80.2389, "dome": False},
    "MIN": {"name": "U.S. Bank Stadium (Minneapolis, MN)", "lat": 44.9736, "lon": -93.2575, "dome": True},
    "NE":  {"name": "Gillette Stadium (Foxborough, MA)", "lat": 42.0909, "lon": -71.2643, "dome": False},
    "NO":  {"name": "Caesars Superdome (New Orleans, LA)", "lat": 29.9511, "lon": -90.0812, "dome": True},
    "NYG": {"name": "MetLife Stadium (East Rutherford, NJ)", "lat": 40.8128, "lon": -74.0742, "dome": False},
    "NYJ": {"name": "MetLife Stadium (East Rutherford, NJ)", "lat": 40.8128, "lon": -74.0742, "dome": False},
    "PHI": {"name": "Lincoln Financial Field (Philadelphia, PA)", "lat": 39.9008, "lon": -75.1675, "dome": False},
    "PIT": {"name": "Acrisure Stadium (Pittsburgh, PA)", "lat": 40.4468, "lon": -80.0158, "dome": False},
    "SEA": {"name": "Lumen Field (Seattle, WA)", "lat": 47.5952, "lon": -122.3316, "dome": False},
    "SF":  {"name": "Levi's Stadium (Santa Clara, CA)", "lat": 37.4032, "lon": -121.9698, "dome": False},
    "TB":  {"name": "Raymond James Stadium (Tampa, FL)", "lat": 27.9759, "lon": -82.5033, "dome": False},
    "TEN": {"name": "Nissan Stadium (Nashville, TN)", "lat": 36.1665, "lon": -86.7713, "dome": False},
    "WAS": {"name": "Northwest Stadium (Landover, MD)", "lat": 38.9076, "lon": -76.8645, "dome": False},
}

NFL_MARKETS = {
    "Passing Yards": "player_pass_yds",
    "Passing Touchdowns": "player_pass_tds",
    "Pass Attempts": "player_pass_attempts",
    "Pass Completions": "player_pass_completions",
    "Rushing Yards": "player_rush_yds",
    "Rush Attempts": "player_rush_attempts",
    "Receiving Yards": "player_reception_yds",
    "Receptions": "player_receptions",
    "Anytime Touchdown": "player_anytime_td",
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

ANCHOR_SOURCE_OPTIONS = [
    "Auto (The Odds API)",
    "Pinnacle (manual entry)",
    "Betwatch.io",
    "WagerWise",
    "PropCruncher",
    "OddsPortal",
    "SportsGameOdds",
    "The Odds API (manual entry)",
    "DraftKings + FanDuel Average",
    "2+ Major Sportsbooks Average",
    "Missing (no sharp line available)",
]

LOG_COLUMNS = [
    "Date",
    "Sport",
    "Game",
    "Player",
    "Prop",
    "Side",
    "Line",
    "Platform",
    "Platform Implied %",
    "Est True Low %",
    "Est True High %",
    "Edge %",
    "Confidence",
    "Verdict",
    "Pinnacle Closing Odds (American)",
    "Closing Fair %",
    "CLV %",
    "Outcome",
    "Notes",
]

MANUAL_GAME_OPTION = "Enter matchup manually"


def get_team_abbr(team_name: str, sport: str) -> str:
    """Convert full team name to standard abbreviation (fallback to original if unknown)."""
    lookup = NFL_TEAM_ABBR if sport == "NFL" else NBA_TEAM_ABBR
    name = (team_name or "").strip()
    if name in lookup:
        return lookup[name]
    for full, abbr in lookup.items():
        if full.lower() == name.lower():
            return abbr
    return ""


def format_game_dropdown_label(game_obj: Dict[str, Any], sport: str) -> str:
    """Build readable matchup label, e.g. 'Golden State Warriors @ Phoenix Suns (GSW @ PHX)'."""
    away = str(game_obj.get("away_team") or "").strip()
    home = str(game_obj.get("home_team") or "").strip()
    away_abbr = get_team_abbr(away, sport)
    home_abbr = get_team_abbr(home, sport)
    if away_abbr and home_abbr:
        return f"{away} @ {home} ({away_abbr} @ {home_abbr})"
    return f"{away} @ {home}"


# ---------------------------------------------------------------------------
# Odds, Probability & Distribution Math (Pure Python)
# ---------------------------------------------------------------------------
def american_to_implied_prob(odds: Optional[float]) -> Optional[float]:
    """Convert American odds (e.g. -110, +135) into raw implied probability (0..1)."""
    if odds is None or odds == 0:
        return None
    try:
        o = float(odds)
    except (TypeError, ValueError):
        return None
    if o == 0:
        return None
    if o < 0:
        return (-o) / (-o + 100.0)
    return 100.0 / (o + 100.0)


def prob_to_american(prob: Optional[float]) -> str:
    """Convert probability (0..1) to readable American odds string."""
    if prob is None or prob <= 0.001 or prob >= 0.999:
        return "N/A"
    if prob >= 0.5:
        return f"{int(round(-100.0 * prob / (1.0 - prob)))}"
    return f"+{int(round(100.0 * (1.0 - prob) / prob))}"


def power_devig(over_odds: Optional[float], under_odds: Optional[float]) -> Tuple[Optional[float], Optional[float]]:
    """
    Power Devig for a two-way Over/Under market.
    Solves p_over^k + p_under^k = 1 for exponent k > 0 using binary search.
    Returns (fair_over_prob, fair_under_prob).
    """
    p1 = american_to_implied_prob(over_odds)
    p2 = american_to_implied_prob(under_odds)
    if p1 is None or p2 is None:
        return None, None
    if not (0 < p1 < 1 and 0 < p2 < 1):
        return None, None

    total = p1 + p2
    if abs(total - 1.0) < 1e-6:
        return p1, p2

    lo, hi = 0.05, 20.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        val = (p1 ** mid) + (p2 ** mid)
        if total > 1.0:
            if val > 1.0:
                lo = mid
            else:
                hi = mid
        else:
            if val < 1.0:
                hi = mid
            else:
                lo = mid

    k = (lo + hi) / 2.0
    fair1 = p1 ** k
    fair2 = p2 ** k
    s = fair1 + fair2
    return fair1 / s, fair2 / s


def kalshi_break_even(ask_price_prob: float) -> Tuple[float, float]:
    """
    Kalshi taker break-even = ask price + taker fee.
    Taker fee formula: 0.07 * p * (1 - p)
    Returns (fee, total_break_even_prob).
    """
    p = max(0.01, min(0.99, float(ask_price_prob)))
    fee = 0.07 * p * (1.0 - p)
    return fee, p + fee


def is_whole_number_line(line: Optional[float]) -> bool:
    if line is None:
        return False
    try:
        return abs(float(line) - round(float(line))) < 1e-9
    except (TypeError, ValueError):
        return False


def classify_distribution(prop_name: str) -> Tuple[str, str, float]:
    """
    Step 4: Distribution Sanity Check.
    Returns (label, plain_english_note, extra_uncertainty_band_pct).
    """
    p = prop_name.lower()
    if any(k in p for k in ["yard", "points", "pra", "pass attempts", "completions", "rush attempts"]):
        return (
            "Right-Skewed Total (Steadier)",
            "Big games pull the average above the typical outcome, so check median/recent games—not just season average.",
            1.5,
        )
    if any(k in p for k in ["td", "touchdown", "steal", "block", "3-pointer", "reception", "three"]):
        return (
            "Volatile Low-Count Stat (Boom/Bust)",
            "One single play can swing this pick. Expect wider swings and demand a bigger safety margin.",
            3.0,
        )
    return (
        "Moderate-Variance Stat",
        "Normal game-to-game swings. Check recent role consistency before trusting the average.",
        2.0,
    )


def weighted_average(values: List[float]) -> Optional[float]:
    """Weight recent games more heavily (input assumed newest-first)."""
    clean = [float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))]
    if not clean:
        return None
    n = len(clean)
    weights = np.arange(n, 0, -1, dtype=float)
    return float(np.average(clean, weights=weights))


def status_badge_html(label: str, state: str) -> str:
    cls = {
        "loaded": "pill-loaded",
        "missing": "pill-missing",
        "limit": "pill-limit",
        "play": "pill-play",
        "pass": "pill-pass",
        "flip": "pill-flip",
    }.get(state, "pill-missing")
    return f'<span class="status-pill {cls}">{label}</span>'


def _parse_float(s: Any) -> Optional[float]:
    if s is None:
        return None
    text = str(s).strip().replace("%", "").replace("$", "").replace("+", "")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _fmt_odds(v: Any) -> str:
    num = _parse_float(v)
    if num is None:
        return ""
    iv = int(round(num))
    return f"+{iv}" if iv > 0 else f"{iv}"


# ---------------------------------------------------------------------------
# Secrets & Rotating Key Helpers
# ---------------------------------------------------------------------------
def get_configured_keys(names: List[str]) -> List[Tuple[str, str]]:
    """Read non-empty, non-placeholder keys from Streamlit Secrets."""
    found: List[Tuple[str, str]] = []
    for name in names:
        try:
            val = st.secrets.get(name, "")
        except Exception:
            val = ""
        val = str(val).strip()
        if not val:
            continue
        upper = val.upper()
        if "PASTE_" in upper or "YOUR_" in upper or "REPLACE_" in upper or "PLACEHOLDER" in upper:
            continue
        found.append((name, val))
    return found


def request_with_rotating_keys(
    url: str,
    keys: List[Tuple[str, str]],
    key_mode: str,
    params: Optional[Dict[str, Any]] = None,
    timeout: int = 12,
) -> Tuple[Optional[Any], str, str]:
    """
    Try each configured backup key in order.
    Rotate to the next key on HTTP 401 or 429 (or quota exhaustion messages).
    Returns: (json_data_or_None, status_state ['loaded'|'missing'|'limit'], status_message)
    """
    if not keys:
        return None, "missing", "Missing (no key added in Secrets yet)"

    last_err = ""
    limit_hits = 0

    for key_name, key_value in keys:
        req_params = dict(params or {})
        headers = {"Accept": "application/json"}
        if key_mode == "query_apiKey":
            req_params["apiKey"] = key_value
        elif key_mode == "header_x_api_key":
            headers["x-api-key"] = key_value

        try:
            resp = requests.get(url, params=req_params, headers=headers, timeout=timeout)
        except requests.RequestException as exc:
            last_err = f"Connection issue ({type(exc).__name__})"
            continue

        if resp.status_code == 200:
            try:
                return resp.json(), "loaded", f"Loaded (using {key_name})"
            except ValueError:
                return None, "missing", "Missing (unexpected response format)"

        if resp.status_code in (401, 429):
            limit_hits += 1
            last_err = f"Key limit/access issue on {key_name} (code {resp.status_code})"
            continue

        body_lower = resp.text.lower()
        if any(word in body_lower for word in ["quota", "rate limit", "usage limit", "out of usage"]):
            limit_hits += 1
            last_err = f"Key limit reached on {key_name}"
            continue

        last_err = f"Service returned status {resp.status_code}"

    if limit_hits == len(keys):
        return None, "limit", f"Key Limit Reached ({len(keys)} key(s) tried)"
    return None, "missing", f"Missing ({last_err or 'unavailable'})"


# ---------------------------------------------------------------------------
# Cached Live Data Pullers (Graceful Fallback — Never Invent Numbers)
# ---------------------------------------------------------------------------
@st.cache_data(ttl=900, show_spinner=False)
def fetch_odds_api_games(sport: str) -> Tuple[List[Dict[str, Any]], str, str]:
    """Pull upcoming games + spreads/totals from The Odds API using 3 rotating keys."""
    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    keys = get_configured_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds"
    params = {
        "regions": "us,eu",
        "markets": "spreads,totals",
        "oddsFormat": "american",
        "bookmakers": "pinnacle,draftkings,fanduel",
    }
    data, state, msg = request_with_rotating_keys(url, keys, "query_apiKey", params=params)
    if state != "loaded" or not isinstance(data, list):
        return [], state, msg
    return data, "loaded", f"Loaded ({len(data)} games) — {msg.split('—')[-1].strip() if '—' in msg else msg}"


@st.cache_data(ttl=600, show_spinner=False)
def fetch_odds_api_event_props(sport: str, event_id: str, market_key: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
    """Pull Pinnacle / DraftKings / FanDuel two-way player props for one game."""
    if not event_id:
        return None, "missing", "Missing (no game selected)"
    sport_key = "americanfootball_nfl" if sport == "NFL" else "basketball_nba"
    keys = get_configured_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/events/{event_id}/odds"
    params = {
        "markets": market_key,
        "oddsFormat": "american",
        "bookmakers": "pinnacle,draftkings,fanduel",
    }
    data, state, msg = request_with_rotating_keys(url, keys, "query_apiKey", params=params)
    if state != "loaded" or not isinstance(data, dict):
        return None, state, msg
    return data, "loaded", msg


def parse_prop_book_lines(event_payload: Optional[Dict[str, Any]], market_key: str) -> pd.DataFrame:
    """Flatten The Odds API player prop response into a tidy table."""
    if not event_payload or not isinstance(event_payload, dict):
        return pd.DataFrame()
    rows: List[Dict[str, Any]] = []
    for bm in event_payload.get("bookmakers", []):
        book_key = bm.get("key", "")
        book_title = bm.get("title", book_key)
        for mkt in bm.get("markets", []):
            if mkt.get("key") != market_key:
                continue
            grouped: Dict[Tuple[str, Optional[float]], Dict[str, Any]] = {}
            for out in mkt.get("outcomes", []):
                player = str(out.get("description") or out.get("name") or "").strip()
                side = str(out.get("name") or "").strip().lower()
                point = out.get("point")
                price = out.get("price")
                if not player:
                    continue
                k = (player, float(point) if point is not None else None)
                entry = grouped.setdefault(
                    k,
                    {"Book": book_title, "BookKey": book_key, "Player": player, "Line": k[1], "Over": None, "Under": None},
                )
                if side == "over":
                    entry["Over"] = price
                elif side == "under":
                    entry["Under"] = price
            rows.extend(grouped.values())
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows)


def extract_game_environment(game_obj: Optional[Dict[str, Any]]) -> Dict[str, Optional[float]]:
    """Extract consensus spread and total from an Odds API game object."""
    out: Dict[str, Optional[float]] = {
        "home_spread": None,
        "total": None,
        "home_implied_total": None,
        "away_implied_total": None,
    }
    if not game_obj:
        return out
    home = game_obj.get("home_team", "")
    spreads: List[float] = []
    totals: List[float] = []
    bookmakers = sorted(
        game_obj.get("bookmakers", []),
        key=lambda b: 0 if b.get("key") == "pinnacle" else 1,
    )
    for bm in bookmakers:
        for mkt in bm.get("markets", []):
            if mkt.get("key") == "spreads" and not spreads:
                for outcome in mkt.get("outcomes", []):
                    if outcome.get("name") == home and outcome.get("point") is not None:
                        spreads.append(float(outcome["point"]))
            if mkt.get("key") == "totals" and not totals:
                for outcome in mkt.get("outcomes", []):
                    if outcome.get("point") is not None:
                        totals.append(float(outcome["point"]))
                        break
    if spreads:
        out["home_spread"] = spreads[0]
    if totals:
        out["total"] = totals[0]
    if out["total"] is not None and out["home_spread"] is not None:
        out["home_implied_total"] = round((out["total"] - out["home_spread"]) / 2.0, 1)
        out["away_implied_total"] = round((out["total"] + out["home_spread"]) / 2.0, 1)
    return out


def pick_best_anchor_from_prop_df(prop_df: pd.DataFrame, player_name: str) -> Optional[Dict[str, Any]]:
    """
    Pick the best available two-way Over/Under anchor for a player from live Odds API rows.
    Prefers Tier 1 Pinnacle; falls back to Tier 2 DraftKings + FanDuel average.
    """
    if prop_df.empty or not player_name.strip():
        return None
    q = player_name.strip().lower()
    sub = prop_df[prop_df["Player"].fillna("").str.lower() == q]
    if sub.empty:
        sub = prop_df[prop_df["Player"].fillna("").str.lower().str.contains(q, regex=False)]
    if sub.empty:
        return None

    # Keep only rows that have both Over and Under prices
    two_way = sub[sub["Over"].notna() & sub["Under"].notna()].copy()
    if two_way.empty:
        return None

    pin = two_way[two_way["BookKey"] == "pinnacle"]
    if not pin.empty:
        row = pin.iloc[0]
        return {
            "tier": "Tier 1",
            "book_label": "Pinnacle",
            "player": str(row["Player"]),
            "line": row["Line"],
            "over": row["Over"],
            "under": row["Under"],
            "bk2_over": None,
            "bk2_under": None,
        }

    dk = two_way[two_way["BookKey"] == "draftkings"]
    fd = two_way[two_way["BookKey"] == "fanduel"]
    if not dk.empty and not fd.empty:
        r1 = dk.iloc[0]
        r2 = fd.iloc[0]
        return {
            "tier": "Tier 2",
            "book_label": "DraftKings + FanDuel",
            "player": str(r1["Player"]),
            "line": r1["Line"],
            "over": r1["Over"],
            "under": r1["Under"],
            "bk2_over": r2["Over"],
            "bk2_under": r2["Under"],
        }

    row = two_way.iloc[0]
    return {
        "tier": "Tier 2",
        "book_label": str(row["Book"]),
        "player": str(row["Player"]),
        "line": row["Line"],
        "over": row["Over"],
        "under": row["Under"],
        "bk2_over": None,
        "bk2_under": None,
    }


@st.cache_data(ttl=900, show_spinner=False)
def fetch_sportsgameodds_dfs(sport: str) -> Tuple[List[Dict[str, Any]], str, str]:
    """Pull PrizePicks & Underdog Fantasy lines from SportsGameOdds using 2 rotating keys."""
    keys = get_configured_keys(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2"])
    url = "https://api.sportsgameodds.com/v2/events"
    params = {
        "leagueID": sport,
        "oddsAvailable": "true",
        "limit": 12,
    }
    data, state, msg = request_with_rotating_keys(url, keys, "header_x_api_key", params=params)
    if state != "loaded":
        return [], state, msg
    events = data.get("data", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    if not isinstance(events, list):
        return [], "missing", "Missing (unexpected data shape)"
    return events, "loaded", f"Loaded ({len(events)} events)"


def parse_sgo_dfs_lines(events: List[Dict[str, Any]], player_filter: str = "") -> pd.DataFrame:
    """Extract PrizePicks & Underdog Fantasy lines when present in SportsGameOdds response."""
    rows: List[Dict[str, Any]] = []
    pf = player_filter.strip().lower()
    for ev in events:
        odds_map = ev.get("odds", {})
        if not isinstance(odds_map, dict):
            continue
        teams = ev.get("teams", {})
        home_name = teams.get("home", {}).get("names", {}).get("short", "")
        away_name = teams.get("away", {}).get("names", {}).get("short", "")
        matchup = f"{away_name} @ {home_name}".strip(" @")
        for odd_id, odd in odds_map.items():
            by_book = odd.get("byBookmaker", {})
            if not isinstance(by_book, dict):
                continue
            stat_id = str(odd.get("statID", ""))
            player_id = str(odd.get("playerID", ""))
            if not player_id or player_id.lower() in ("all", "home", "away"):
                continue
            if pf and pf not in player_id.lower().replace("_", " "):
                continue
            for dfs_key, dfs_label in [("prizepicks", "PrizePicks"), ("underdog", "Underdog Fantasy")]:
                if dfs_key in by_book:
                    info = by_book[dfs_key]
                    line = info.get("overUnder") or info.get("spread") or odd.get("bookOverUnder")
                    if line is not None:
                        rows.append(
                            {
                                "Game": matchup or "Upcoming",
                                "Platform": dfs_label,
                                "Player": player_id.replace("_", " ").title(),
                                "Stat": stat_id,
                                "Line": line,
                            }
                        )
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates().head(60)


@st.cache_data(ttl=600, show_spinner=False)
def fetch_kalshi_markets(search_text: str = "") -> Tuple[pd.DataFrame, str, str]:
    """Check Kalshi public open markets (no key required)."""
    urls = [
        "https://api.elections.kalshi.com/trade-api/v2/markets",
        "https://external-api-read.kalshi.com/trade-api/v2/markets",
    ]
    params = {"status": "open", "limit": 100}
    last_err = ""
    for url in urls:
        try:
            resp = requests.get(url, params=params, timeout=10)
            if resp.status_code != 200:
                last_err = f"Status {resp.status_code}"
                continue
            payload = resp.json()
            markets = payload.get("markets", [])
            rows = []
            q = search_text.strip().lower()
            for m in markets:
                title = str(m.get("title", "") or "")
                ticker = str(m.get("ticker", "") or "")
                subtitle = str(m.get("subtitle", "") or "")
                hay = f"{title} {ticker} {subtitle}".lower()
                if q and q not in hay:
                    continue
                yes_ask = m.get("yes_ask")
                no_ask = m.get("no_ask")
                yes_prob = None
                if yes_ask is not None:
                    val = float(yes_ask)
                    yes_prob = val / 100.0 if val > 1.0 else val
                no_prob = None
                if no_ask is not None:
                    val = float(no_ask)
                    no_prob = val / 100.0 if val > 1.0 else val
                rows.append(
                    {
                        "Ticker": ticker,
                        "Title": title,
                        "Yes Ask": f"${yes_prob:.2f}" if yes_prob is not None else "Missing",
                        "No Ask": f"${no_prob:.2f}" if no_prob is not None else "Missing",
                        "Volume": m.get("volume", 0),
                    }
                )
            df = pd.DataFrame(rows)
            if df.empty and q:
                return df, "loaded", f"Loaded (no open Kalshi markets matched '{search_text}')"
            return df, "loaded", f"Loaded ({len(df)} open markets shown)"
        except requests.RequestException as exc:
            last_err = f"Connection issue ({type(exc).__name__})"
            continue
        except ValueError:
            last_err = "Unexpected response format"
            continue
    return pd.DataFrame(), "missing", f"Missing ({last_err or 'Kalshi unavailable'})"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_stadium_weather(home_team_abbr: str) -> Tuple[Dict[str, Any], str, str]:
    """Fetch live stadium wind & weather from Open-Meteo (no key required)."""
    abbr = home_team_abbr.strip().upper()
    info = NFL_STADIUMS.get(abbr)
    if not info:
        return {}, "missing", "Missing (pick a valid NFL home team)"
    if info["dome"]:
        return (
            {
                "stadium": info["name"],
                "dome": True,
                "temp_f": None,
                "wind_mph": 0.0,
                "gust_mph": 0.0,
                "precip_in": 0.0,
            },
            "loaded",
            "Loaded (Indoor / Dome — wind not a factor)",
        )
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": info["lat"],
        "longitude": info["lon"],
        "current": "temperature_2m,wind_speed_10m,wind_gusts_10m,precipitation",
        "temperature_unit": "fahrenheit",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
    }
    try:
        resp = requests.get(url, params=params, timeout=10)
        if resp.status_code != 200:
            return {"stadium": info["name"], "dome": False}, "missing", f"Missing (weather status {resp.status_code})"
        cur = resp.json().get("current", {})
        return (
            {
                "stadium": info["name"],
                "dome": False,
                "temp_f": cur.get("temperature_2m"),
                "wind_mph": cur.get("wind_speed_10m"),
                "gust_mph": cur.get("wind_gusts_10m"),
                "precip_in": cur.get("precipitation"),
            },
            "loaded",
            "Loaded (Live outdoor stadium weather)",
        )
    except Exception:
        return {"stadium": info["name"], "dome": False}, "missing", "Missing (Open-Meteo unreachable)"


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_nfl_player_stats_cached() -> Tuple[pd.DataFrame, str, str]:
    """Load current-season NFL weekly player stats via nflreadpy (no key required)."""
    try:
        import nflreadpy as nfl

        raw = nfl.load_player_stats(summary_level="week")
        df = raw.to_pandas() if hasattr(raw, "to_pandas") else pd.DataFrame(raw)
        if df.empty:
            return pd.DataFrame(), "missing", "Missing (no NFL rows returned)"
        return df, "loaded", f"Loaded ({len(df):,} NFL weekly rows)"
    except Exception as exc:
        return pd.DataFrame(), "missing", f"Missing (NFL stats loader unavailable: {type(exc).__name__})"


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_nba_active_players() -> Tuple[List[str], str, str]:
    """Return active NBA player names via nba_api static list (no key required)."""
    try:
        from nba_api.stats.static import players as nba_players

        active = nba_players.get_active_players()
        names = sorted({p["full_name"] for p in active if p.get("full_name")})
        return names, "loaded", f"Loaded ({len(names)} active NBA players)"
    except Exception as exc:
        return [], "missing", f"Missing (NBA player list unavailable: {type(exc).__name__})"


@st.cache_data(ttl=21600, show_spinner=False)
def fetch_nba_last_10_games(player_name: str) -> Tuple[pd.DataFrame, str, str, int]:
    """
    Pull last 10 regular-season games for an NBA player via nba_api.
    Excludes injury-shortened exits (<8 minutes).
    Returns (df_newest_first, state, message, excluded_count).
    """
    if not player_name.strip():
        return pd.DataFrame(), "missing", "Missing (no player selected)", 0
    try:
        from nba_api.stats.endpoints import playergamelog
        from nba_api.stats.static import players as nba_players

        matches = nba_players.find_players_by_full_name(player_name.strip())
        if not matches:
            return pd.DataFrame(), "missing", f"Missing (could not find '{player_name}')", 0
        pid = matches[0]["id"]
        now = dt.date.today()
        start_year = now.year if now.month >= 10 else now.year - 1
        season_str = f"{start_year}-{str(start_year + 1)[-2:]}"

        gl = playergamelog.PlayerGameLog(player_id=pid, season=season_str, timeout=15)
        df = gl.get_data_frames()[0]
        if df.empty:
            return pd.DataFrame(), "missing", f"Missing (no {season_str} games found yet)", 0

        def parse_min(v: Any) -> float:
            if v is None:
                return 0.0
            s = str(v).strip()
            if ":" in s:
                parts = s.split(":")
                try:
                    return float(parts[0]) + float(parts[1]) / 60.0
                except ValueError:
                    return 0.0
            try:
                return float(s)
            except ValueError:
                return 0.0

        df["MIN_NUM"] = df["MIN"].apply(parse_min)
        recent = df.head(12).copy()
        valid = recent[recent["MIN_NUM"] >= 8.0].head(10).copy()
        excluded = int((recent["MIN_NUM"] < 8.0).sum())
        if valid.empty:
            return pd.DataFrame(), "missing", "Missing (only <8 min exits found)", excluded
        return valid, "loaded", f"Loaded ({len(valid)} games; {excluded} exit(s) <8 min excluded)", excluded
    except Exception as exc:
        return pd.DataFrame(), "missing", f"Missing (NBA game logs rate-limited or offline: {type(exc).__name__})", 0


def summarize_nfl_player_last_10(df: pd.DataFrame, player_name: str) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """Return last 10 NFL games for the selected player and weighted averages."""
    if df.empty or not player_name.strip():
        return pd.DataFrame(), {}
    name_col = "player_display_name" if "player_display_name" in df.columns else "player_name"
    sub = df[df[name_col].fillna("").str.lower() == player_name.strip().lower()].copy()
    if sub.empty:
        return pd.DataFrame(), {}
    sort_cols = [c for c in ["season", "week"] if c in sub.columns]
    if sort_cols:
        sub = sub.sort_values(sort_cols, ascending=False)
    last10 = sub.head(10).copy()

    stats: Dict[str, Any] = {}
    col_map = {
        "pass_att": "attempts",
        "pass_yds": "passing_yards",
        "pass_tds": "passing_tds",
        "carries": "carries",
        "rush_yds": "rushing_yards",
        "targets": "targets",
        "receptions": "receptions",
        "rec_yds": "receiving_yards",
        "target_share": "target_share",
    }
    for out_k, col in col_map.items():
        if col in last10.columns:
            stats[out_k] = weighted_average(last10[col].fillna(0).tolist())
        else:
            stats[out_k] = None
    return last10, stats


# ---------------------------------------------------------------------------
# Core 6-Step Analysis Engine
# ---------------------------------------------------------------------------
def evaluate_leg(leg: Dict[str, Any]) -> Dict[str, Any]:
    """
    Runs the exact Version 1.0 6-Step Framework on a single player prop leg.
    Never invents numbers; caps confidence when sharp anchor is missing/backup.
    """
    sport = leg["sport"]
    player = leg["player"].strip() or "Unnamed Player"
    prop = leg["prop"]
    side = leg["side"]
    platform = leg["platform"]
    platform_line = leg.get("platform_line")
    anchor_line = leg.get("anchor_line")
    anchor_tier = leg["anchor_tier"]
    anchor_source = leg["anchor_source"]

    over_odds = leg.get("over_odds")
    under_odds = leg.get("under_odds")
    bk2_over_odds = leg.get("bk2_over_odds")
    bk2_under_odds = leg.get("bk2_under_odds")

    missing_items: List[str] = []
    warnings: List[str] = []

    # ---- Step 1: Sharp Market Anchor (60% weight) ----
    anchor_prob: Optional[float] = None
    fair_over, fair_under = power_devig(over_odds, under_odds)
    if anchor_tier == "Tier 2" and bk2_over_odds is not None and bk2_under_odds is not None:
        fo2, fu2 = power_devig(bk2_over_odds, bk2_under_odds)
        if fair_over is not None and fo2 is not None:
            fair_over = (fair_over + fo2) / 2.0
            fair_under = (fair_under + fu2) / 2.0

    if fair_over is not None and fair_under is not None:
        anchor_prob = fair_over if side == "Over" else fair_under
    else:
        missing_items.append("Two-way Over/Under sharp anchor odds")

    if anchor_tier == "Tier 1" and anchor_prob is not None:
        confidence = "High"
        base_half_band = 2.0
    elif anchor_tier == "Tier 2" and anchor_prob is not None:
        confidence = "Med"
        base_half_band = 3.2
    else:
        confidence = "Low"
        base_half_band = 5.0

    if platform_line is not None and anchor_line is not None:
        diff = abs(float(platform_line) - float(anchor_line))
        if diff >= 0.5:
            warnings.append(
                f"Line mismatch: platform shows {platform_line}, anchor shows {anchor_line} (gap of {diff:.1f})."
            )
            if confidence == "High":
                confidence = "Med"
            base_half_band += min(4.0, diff * 1.2)
    if is_whole_number_line(platform_line):
        warnings.append(
            f"Push risk: {platform_line} is a whole number (exact tie refunds or reverts)."
        )

    # ---- Step 2: Role & Opportunity Floor (25% weight) ----
    role_floor_status = leg.get("role_floor_status", "Missing")
    role_adj_pct = float(leg.get("role_adj_pct", 0.0))
    if role_floor_status == "Missing":
        missing_items.append("Role / opportunity floor check (snaps, targets, carries, or minutes)")
        role_adj_pct = 0.0
    elif role_floor_status == "Below Floor":
        warnings.append("Player is below the recommended volume floor—role risk is higher.")
        if confidence == "High":
            confidence = "Med"
        base_half_band += 1.5

    # ---- Step 3: Game Environment & Script Filters (15% weight) ----
    env_adj_pct = float(leg.get("env_adj_pct", 0.0))
    env_notes = leg.get("env_notes", "")
    if leg.get("env_missing", True):
        missing_items.append("Game environment details (spread, total, weather/pace, rest)")

    # ---- Step 4: Distribution Sanity Check ----
    dist_label, dist_note, dist_band = classify_distribution(prop)
    if "Volatile" in dist_label and confidence == "High":
        confidence = "Med"

    # ---- Blend Estimated True % Range ----
    if anchor_prob is not None:
        center_pct = anchor_prob * 100.0
        max_total_shift = 5.0 if anchor_tier == "Tier 1" else 7.5
        raw_shift = (0.25 * role_adj_pct * 4.0) + (0.15 * env_adj_pct * 4.0)
        capped_shift = max(-max_total_shift, min(max_total_shift, raw_shift))
        center_pct = max(2.0, min(98.0, center_pct + capped_shift))
    else:
        manual_est = leg.get("manual_base_prob_pct")
        if manual_est is None:
            center_pct = None
            missing_items.append("Estimated True % (no sharp anchor or manual estimate entered)")
        else:
            center_pct = max(2.0, min(98.0, float(manual_est)))

    half_band = base_half_band + (dist_band * 0.5)
    if center_pct is not None:
        true_low = max(1.0, round(center_pct - half_band, 1))
        true_high = min(99.0, round(center_pct + half_band, 1))
    else:
        true_low, true_high = None, None

    # ---- Step 5: Platform Break-Even Gate (Single-Leg First) ----
    hurdle_pct = leg.get("platform_implied_pct")
    if hurdle_pct is None:
        missing_items.append("Platform break-even / implied %")

    edge_pct: Optional[float] = None
    flip_edge_pct: Optional[float] = None
    verdict = "Pass"

    if true_low is not None and hurdle_pct is not None:
        edge_pct = round(true_low - hurdle_pct, 2)
        opp_low = max(1.0, round((100.0 - true_high), 1))
        flip_edge_pct = round(opp_low - hurdle_pct, 2)

        if edge_pct >= 0.0 and anchor_tier != "Tier 3":
            verdict = "Play"
        elif edge_pct >= 0.0 and anchor_tier == "Tier 3":
            verdict = "Pass"
            warnings.append("Missing sharp anchor: Version 1.0 caps confidence at Low and advises passing.")
        elif flip_edge_pct >= 0.0 and anchor_tier != "Tier 3":
            verdict = "Flip-to-Under Check" if side == "Over" else "Flip-to-Over Check"
        else:
            verdict = "Pass"
    else:
        verdict = "Pass (Missing Data)"

    if warnings:
        biggest_risk = warnings[0]
    elif "Volatile" in dist_label:
        biggest_risk = f"{prop} is a volatile low-count stat where one unexpected play can flip the result."
    elif anchor_tier == "Tier 3":
        biggest_risk = "No sharp Pinnacle or major two-way market anchor is available to confirm the true price."
    elif sport == "NFL" and leg.get("wind_mph") is not None and leg["wind_mph"] >= 15:
        biggest_risk = f"Strong outdoor wind ({leg['wind_mph']:.0f} mph) can disrupt passing volume and efficiency."
    elif sport == "NBA" and leg.get("spread_abs") is not None and leg["spread_abs"] >= 11.5:
        biggest_risk = f"Blowout risk (spread {leg['spread_abs']:.1f}) could pull starters early in the 4th quarter."
    elif sport == "NBA" and leg.get("is_b2b"):
        biggest_risk = "Back-to-back fatigue (0 days rest) can lower minutes or shooting legs late."
    else:
        biggest_risk = "Normal game-script variance could shift usage below the player's recent floor."

    return {
        "sport": sport,
        "game": leg.get("game", "Unknown Game"),
        "player": player,
        "prop": prop,
        "side": side,
        "line": platform_line,
        "platform": platform,
        "anchor_source": anchor_source,
        "anchor_tier": anchor_tier,
        "platform_implied_pct": round(hurdle_pct, 2) if hurdle_pct is not None else None,
        "true_low_pct": true_low,
        "true_high_pct": true_high,
        "edge_pct": edge_pct,
        "confidence": confidence,
        "verdict": verdict,
        "dist_label": dist_label,
        "dist_note": dist_note,
        "warnings": warnings,
        "missing_items": missing_items,
        "biggest_risk": biggest_risk,
        "env_notes": env_notes,
        "anchor_fair_pct": round(anchor_prob * 100.0, 2) if anchor_prob is not None else None,
    }


def evaluate_sgp_correlation(results: List[Dict[str, Any]], game_scripts: Dict[str, str]) -> List[Dict[str, Any]]:
    """
    Step 6: Same-Game Parlay Check.
    Checks any game with 2+ legs. Labels each leg Adds / Neutral / Hurts with a 1-sentence reason.
    """
    by_game: Dict[str, List[Dict[str, Any]]] = {}
    for r in results:
        by_game.setdefault(r["game"], []).append(r)

    checks: List[Dict[str, Any]] = []
    for game, legs in by_game.items():
        if len(legs) < 2:
            continue
        script = game_scripts.get(game, "").strip() or "No game script entered yet — assume a normal competitive game."
        leg_rows = []
        hurts_count = 0

        has_pass_over = any(
            ("pass" in x["prop"].lower() or "passing" in x["prop"].lower()) and x["side"] == "Over"
            for x in legs
        )
        has_rec_over = any(
            ("receiv" in x["prop"].lower() or "reception" in x["prop"].lower()) and x["side"] == "Over"
            for x in legs
        )
        has_rush_over = any("rush" in x["prop"].lower() and x["side"] == "Over" for x in legs)
        has_pts_overs = sum(1 for x in legs if "points" in x["prop"].lower() and x["side"] == "Over")

        for x in legs:
            pl = x["prop"].lower()
            side = x["side"]
            label = "Neutral"
            reason = "Moves mostly independently of the other legs in this game."

            if x["sport"] == "NFL":
                if ("pass" in pl or "receiv" in pl or "reception" in pl) and side == "Over" and has_pass_over and has_rec_over:
                    label = "Adds"
                    reason = "Passing and receiving Overs naturally rise together when the team throws more."
                elif "rush" in pl and side == "Over" and has_pass_over:
                    label = "Hurts"
                    reason = "Heavy rushing volume can eat clock and pull plays away from passing Overs."
                elif "pass" in pl and side == "Over" and has_rush_over:
                    label = "Hurts"
                    reason = "A pass-heavy script can limit rushing attempts unless the game stays very high-scoring."
                elif "td" in pl and side == "Over" and any("td" in o["prop"].lower() and o["side"] == "Over" and o["player"] != x["player"] for o in legs):
                    label = "Hurts"
                    reason = "Multiple touchdown Overs compete for a limited number of team trips to the end zone."
            else:
                if "points" in pl and side == "Over" and has_pts_overs >= 2:
                    label = "Hurts"
                    reason = "Multiple scorers going Over together compete for the same team shot attempts."
                elif "assist" in pl and side == "Over" and has_pts_overs >= 1:
                    label = "Adds"
                    reason = "Assists and teammate scoring Overs naturally support each other on made baskets."
                elif "rebound" in pl and side == "Over" and has_pts_overs >= 1:
                    label = "Neutral"
                    reason = "Rebounds depend on missed shots and team pace rather than one teammate's points."

            if label == "Hurts":
                hurts_count += 1

            leg_rows.append(
                {
                    "player_prop": f"{x['player']} — {x['side']} {x['line'] if x['line'] is not None else ''} {x['prop']}".strip(),
                    "label": label,
                    "reason": reason,
                }
            )

        checks.append(
            {
                "game": game,
                "script": script,
                "legs": leg_rows,
                "hurts_count": hurts_count,
                "warning": hurts_count >= 2,
            }
        )
    return checks


# ---------------------------------------------------------------------------
# Session State Defaults
# ---------------------------------------------------------------------------
if "slate_legs" not in st.session_state:
    st.session_state["slate_legs"] = []
if "bet_log" not in st.session_state:
    st.session_state["bet_log"] = pd.DataFrame(columns=LOG_COLUMNS)
if "game_scripts" not in st.session_state:
    st.session_state["game_scripts"] = {}
if "selected_event_id" not in st.session_state:
    st.session_state["selected_event_id"] = ""


# ---------------------------------------------------------------------------
# Header & Live Connection Status Strip
# ---------------------------------------------------------------------------
st.title("📊 NFL & NBA Player Prop Analyst")
st.caption("Version 1.0 • Plain-English single-leg prop checks, parlay conflict warnings & post-bet tracking")

odds_keys = get_configured_keys(["ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3"])
sgo_keys = get_configured_keys(["SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2"])

with st.expander("Live Data Connection Status (tap to view)", expanded=False):
    st.markdown(
        (
            status_badge_html(f"The Odds API: {len(odds_keys)}/3 backup keys", "loaded" if odds_keys else "missing")
            + status_badge_html(f"SportsGameOdds: {len(sgo_keys)}/2 backup keys", "loaded" if sgo_keys else "missing")
            + status_badge_html("Kalshi Public: Ready (no key needed)", "loaded")
            + status_badge_html("Open-Meteo Weather: Ready (no key needed)", "loaded")
        ),
        unsafe_allow_html=True,
    )
    st.write(
        "If any live data feed is missing or hits a key limit, the app never makes up numbers. "
        "It marks missing items clearly and lets you type lines manually from Betwatch.io, WagerWise, "
        "PropCruncher, OddsPortal, SportsGameOdds, or The Odds API."
    )

# ---------------------------------------------------------------------------
# Main Navigation Tabs
# ---------------------------------------------------------------------------
tab_analyze, tab_live, tab_results, tab_log = st.tabs(
    ["1. Add & Check Pick", "2. Live Feeds & Stats", "3. Analysis Report", "4. Bet Log & CLV"]
)

# ---------------------------------------------------------------------------
# TAB 1: Add & Check Pick (Auto-Loaded Games + Exact 6-Step Inputs)
# ---------------------------------------------------------------------------
with tab_analyze:
    st.subheader("Add a Single Player Prop")
    st.write(
        "Rule of thumb: always test each pick as a **single bet first**. "
        "A parlay can never fix a losing single pick."
    )

    col_s1, col_s2 = st.columns([1, 2.2])
    with col_s1:
        sport = st.selectbox("Sport", ["NFL", "NBA"], key="in_sport")

    # Automatically load live games for the selected sport (cached to save API credits)
    live_games_t1, live_games_state, live_games_msg = fetch_odds_api_games(sport)
    st.session_state[f"odds_games_{sport}"] = live_games_t1
    st.session_state[f"odds_msg_{sport}"] = (live_games_state, live_games_msg)

    game_option_map: Dict[str, Dict[str, Any]] = {}
    dropdown_options: List[str] = []
    if live_games_state == "loaded" and live_games_t1:
        for g in live_games_t1:
            lbl = format_game_dropdown_label(g, sport)
            # Avoid duplicate labels if doubleheader/duplicate ever appears
            if lbl in game_option_map:
                lbl = f"{lbl} [{str(g.get('commence_time', ''))[:10]}]"
            game_option_map[lbl] = g
            dropdown_options.append(lbl)
    dropdown_options.append(MANUAL_GAME_OPTION)

    with col_s2:
        chosen_game_opt = st.selectbox(
            "Game Matchup (live games loaded automatically)",
            dropdown_options,
            key=f"in_game_select_{sport}",
        )

    selected_game_obj: Optional[Dict[str, Any]] = game_option_map.get(chosen_game_opt)
    selected_event_id: str = ""
    if selected_game_obj is not None:
        selected_event_id = str(selected_game_obj.get("id", "") or "")
        st.session_state["selected_event_id"] = selected_event_id
        game_label = chosen_game_opt
        st.markdown(status_badge_html(live_games_msg, "loaded"), unsafe_allow_html=True)

        # Auto-fill Step 3 Spread, Total, and Home Team when user switches games
        auto_game_key = f"{sport}:{selected_event_id}"
        if st.session_state.get("last_auto_game_key") != auto_game_key:
            env_auto = extract_game_environment(selected_game_obj)
            home_team_full = str(selected_game_obj.get("home_team", "") or "")
            home_abbr_auto = get_team_abbr(home_team_full, sport)
            if sport == "NFL":
                st.session_state["in_nfl_spread"] = (
                    f"{env_auto['home_spread']:+.1f}" if env_auto["home_spread"] is not None else ""
                )
                st.session_state["in_nfl_total"] = (
                    f"{env_auto['total']:.1f}" if env_auto["total"] is not None else ""
                )
                st.session_state["in_nfl_home"] = home_abbr_auto if home_abbr_auto in NFL_STADIUMS else ""
            else:
                st.session_state["in_nba_spread"] = (
                    f"{env_auto['home_spread']:+.1f}" if env_auto["home_spread"] is not None else ""
                )
            st.session_state["last_auto_game_key"] = auto_game_key
            st.session_state["last_auto_prop_key"] = ""
    else:
        st.session_state["selected_event_id"] = ""
        st.session_state["last_auto_game_key"] = ""
        if live_games_state != "loaded":
            st.markdown(status_badge_html(live_games_msg, live_games_state), unsafe_allow_html=True)
        game_label = st.text_input(
            "Enter Matchup Manually",
            placeholder="e.g. KC @ BUF or GSW @ PHX",
            key="in_game_manual",
        )

    col_p0, col_p1, col_p2, col_p3 = st.columns([1.6, 1.4, 0.9, 1.0])
    with col_p0:
        player_name = st.text_input("Player Name", placeholder="e.g. Josh Allen or Stephen Curry", key="in_player")
    market_options = list(NFL_MARKETS.keys()) if sport == "NFL" else list(NBA_MARKETS.keys())
    with col_p1:
        prop_type = st.selectbox("Stat / Prop", market_options, key="in_prop")
    with col_p2:
        side = st.selectbox("Side", ["Over", "Under"], key="in_side")
    with col_p3:
        platform_line_str = st.text_input("Platform Line", placeholder="e.g. 245.5", key="in_plat_line")

    # Step 1: Sharp Market Anchor (Seamless Auto-Fetch when live game is selected)
    st.markdown("#### Step 1: Sharp Market Anchor (60% weight)")
    anchor_source = st.selectbox("Where are you getting the anchor line?", ANCHOR_SOURCE_OPTIONS, key="in_anchor_src")

    auto_prop_match: Optional[Dict[str, Any]] = None
    auto_prop_state = ""
    auto_prop_msg = ""

    if anchor_source == "Auto (The Odds API)" and selected_event_id:
        mkt_dict = NFL_MARKETS if sport == "NFL" else NBA_MARKETS
        mkt_key = mkt_dict[prop_type]
        with st.spinner("Checking live Pinnacle, DraftKings & FanDuel odds for this game..."):
            ev_payload, auto_prop_state, auto_prop_msg = fetch_odds_api_event_props(sport, selected_event_id, mkt_key)
        prop_df_auto = parse_prop_book_lines(ev_payload, mkt_key)

        if auto_prop_state != "loaded":
            st.markdown(status_badge_html(auto_prop_msg, auto_prop_state), unsafe_allow_html=True)
        elif prop_df_auto.empty:
            st.markdown(status_badge_html("Missing (no two-way player props posted for this stat yet)", "missing"), unsafe_allow_html=True)
        else:
            # Show optional quick picker so users don't have to worry about exact spelling
            available_players = sorted({str(p) for p in prop_df_auto["Player"].dropna().unique()})
            if not player_name.strip():
                st.caption(f"Live props loaded for {len(available_players)} player(s) — type a player name above (or pick below) to auto-fill odds.")
            else:
                auto_prop_match = pick_best_anchor_from_prop_df(prop_df_auto, player_name)
                if auto_prop_match:
                    ap_key = f"{selected_event_id}:{mkt_key}:{auto_prop_match['player']}:{auto_prop_match['line']}:{auto_prop_match['book_label']}"
                    if st.session_state.get("last_auto_prop_key") != ap_key:
                        st.session_state["in_anch_line"] = str(auto_prop_match["line"]) if auto_prop_match["line"] is not None else ""
                        st.session_state["in_over_odds"] = _fmt_odds(auto_prop_match["over"])
                        st.session_state["in_under_odds"] = _fmt_odds(auto_prop_match["under"])
                        if auto_prop_match["tier"] == "Tier 2":
                            st.session_state["in_bk2_o"] = _fmt_odds(auto_prop_match["bk2_over"])
                            st.session_state["in_bk2_u"] = _fmt_odds(auto_prop_match["bk2_under"])
                            st.session_state["in_tier_pick"] = "Tier 2 (Backup): DraftKings + FanDuel or 2+ major books (cap: Med)"
                        else:
                            st.session_state["in_tier_pick"] = "Tier 1 (Best): Pinnacle exact line (max confidence: High)"
                        st.session_state["last_auto_prop_key"] = ap_key
                    st.markdown(
                        status_badge_html(
                            f"Auto-filled from {auto_prop_match['book_label']} ({auto_prop_match['tier']}) — Line {auto_prop_match['line']}",
                            "loaded",
                        ),
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        status_badge_html(
                            f"Missing — '{player_name}' not found in live {prop_type} lines (check spelling or enter manually)",
                            "missing",
                        ),
                        unsafe_allow_html=True,
                    )

    anchor_tier = "Tier 1"
    if "Missing" in anchor_source:
        anchor_tier = "Tier 3"
    elif "DraftKings" in anchor_source or "2+ Major" in anchor_source:
        anchor_tier = "Tier 2"
    else:
        tier_pick = st.radio(
            "Anchor Quality Tier",
            [
                "Tier 1 (Best): Pinnacle exact line (max confidence: High)",
                "Tier 2 (Backup): DraftKings + FanDuel or 2+ major books (cap: Med)",
                "Tier 3 (Missing): No sharp anchor yet (cap: Low)",
            ],
            horizontal=False,
            key="in_tier_pick",
        )
        anchor_tier = "Tier 1" if "Tier 1" in tier_pick else ("Tier 2" if "Tier 2" in tier_pick else "Tier 3")

    c_a1, c_a2, c_a3 = st.columns(3)
    with c_a1:
        anchor_line_str = st.text_input("Anchor Line (leave blank if missing)", placeholder="e.g. 245.5", key="in_anch_line")
    with c_a2:
        over_odds_str = st.text_input("Over Odds (American)", placeholder="e.g. -112", key="in_over_odds")
    with c_a3:
        under_odds_str = st.text_input("Under Odds (American)", placeholder="e.g. -104", key="in_under_odds")

    bk2_over_odds_str, bk2_under_odds_str = "", ""
    if anchor_tier == "Tier 2":
        c_b1, c_b2 = st.columns(2)
        with c_b1:
            bk2_over_odds_str = st.text_input("2nd Book Over Odds (optional)", placeholder="e.g. -115", key="in_bk2_o")
        with c_b2:
            bk2_under_odds_str = st.text_input("2nd Book Under Odds (optional)", placeholder="e.g. -115", key="in_bk2_u")

    manual_est_str = ""
    if anchor_tier == "Tier 3":
        manual_est_str = st.text_input(
            "Optional: Your own estimated win % (only if no sharp odds exist)",
            placeholder="Leave blank to keep marked Missing",
            key="in_manual_est",
        )

    _fo, _fu = power_devig(_parse_float(over_odds_str), _parse_float(under_odds_str))
    if _fo is not None and _fu is not None:
        if anchor_tier == "Tier 2" and _parse_float(bk2_over_odds_str) is not None and _parse_float(bk2_under_odds_str) is not None:
            _fo2, _fu2 = power_devig(_parse_float(bk2_over_odds_str), _parse_float(bk2_under_odds_str))
            if _fo2 is not None and _fu2 is not None:
                _fo = (_fo + _fo2) / 2.0
                _fu = (_fu + _fu2) / 2.0
        st.info(
            f"**Fair odds after removing book fee (Power Devig):** "
            f"Over **{_fo*100:.2f}%** ({prob_to_american(_fo)})  |  "
            f"Under **{_fu*100:.2f}%** ({prob_to_american(_fu)})"
        )

    # Step 2: Role & Opportunity Floor
    st.markdown("#### Step 2: Role & Opportunity Floor (25% weight)")
    if sport == "NFL":
        st.caption("Healthy floors: **QB ≥ 25 pass attempts**, **RB ≥ 10 carries**, **WR/TE ≥ 4 targets**. Also check snap %, route %, target share, TPRR, and red-zone role.")
    else:
        st.caption("Healthy floor: **≥ 24 projected minutes**. Also check usage %, potential assists/rebound chances, and teammate injuries. Ignore <8 min injury exits.")

    c_r1, c_r2 = st.columns([1.4, 1.6])
    with c_r1:
        role_floor_status = st.selectbox(
            "Volume Floor Check",
            ["Missing", "Meets Floor", "Above Floor (Strong Role)", "Below Floor"],
            key="in_role_status",
        )
    with c_r2:
        role_adj_pct = st.slider(
            "Role Adjustment (modest % shift, avoid overreacting)",
            min_value=-5.0,
            max_value=5.0,
            value=0.0,
            step=0.5,
            key="in_role_adj",
        )

    # Step 3: Game Environment & Script Filters
    st.markdown("#### Step 3: Game Environment & Script Filters (15% weight)")
    st.caption("Reminder: keep adjustments modest (±1% to ±5% per real factor). Do **not** double-count things already priced into Pinnacle.")

    wind_val: Optional[float] = None
    spread_abs: Optional[float] = None
    is_b2b = False
    env_notes_parts: List[str] = []

    if sport == "NFL":
        ce1, ce2, ce3 = st.columns(3)
        with ce1:
            nfl_spread = st.text_input("Team Spread", placeholder="e.g. -3.5", key="in_nfl_spread")
        with ce2:
            nfl_total = st.text_input("Game Total", placeholder="e.g. 46.5 (avg ~45)", key="in_nfl_total")
        with ce3:
            home_abbr = st.selectbox("Home Team (for stadium wind)", [""] + sorted(NFL_STADIUMS.keys()), key="in_nfl_home")

        if home_abbr:
            wdata, wstate, wmsg = fetch_stadium_weather(home_abbr)
            if wstate == "loaded":
                if wdata.get("dome"):
                    st.markdown(status_badge_html("Dome / Indoor — 0 mph wind", "loaded"), unsafe_allow_html=True)
                    env_notes_parts.append(f"Dome ({wdata.get('stadium')})")
                else:
                    wind_val = wdata.get("wind_mph")
                    temp_val = wdata.get("temp_f")
                    badge_state = "limit" if (wind_val is not None and wind_val >= 15) else "loaded"
                    st.markdown(
                        status_badge_html(
                            f"Wind: {wind_val:.0f} mph | Temp: {temp_val:.0f}°F ({wdata.get('stadium')})",
                            badge_state,
                        ),
                        unsafe_allow_html=True,
                    )
                    if wind_val is not None:
                        env_notes_parts.append(f"Outdoor wind {wind_val:.0f} mph")
            else:
                st.markdown(status_badge_html(wmsg, "missing"), unsafe_allow_html=True)

        sp_f = _parse_float(nfl_spread)
        tot_f = _parse_float(nfl_total)
        if sp_f is not None:
            spread_abs = abs(sp_f)
        if sp_f is not None and tot_f is not None:
            implied_team = (tot_f - sp_f) / 2.0
            st.caption(f"Implied team total: **{implied_team:.1f}** points (NFL league average is ~22.5).")
            env_notes_parts.append(f"Implied team total {implied_team:.1f} vs ~22.5 avg")
        env_missing = (sp_f is None and tot_f is None and not home_abbr)
    else:
        ce1, ce2, ce3 = st.columns(3)
        with ce1:
            nba_spread = st.text_input("Game Spread", placeholder="e.g. -12.5 (blowout risk 11.5+)", key="in_nba_spread")
        with ce2:
            nba_pace = st.selectbox("Pace / Defense Setup", ["Missing", "Fast / Friendly", "Average / Neutral", "Slow / Tough"], key="in_nba_pace")
        with ce3:
            is_b2b = st.checkbox("Back-to-back game (0 days rest)", key="in_nba_b2b")

        sp_f = _parse_float(nba_spread)
        if sp_f is not None:
            spread_abs = abs(sp_f)
            if spread_abs >= 11.5:
                st.warning(f"Blowout risk alert: spread is {spread_abs:.1f} (above 11.5 threshold).")
                env_notes_parts.append(f"Blowout risk (spread {spread_abs:.1f})")
        if is_b2b:
            env_notes_parts.append("Back-to-back (0 days rest)")
        if nba_pace != "Missing":
            env_notes_parts.append(f"Pace/Defense: {nba_pace}")
        env_missing = (sp_f is None and nba_pace == "Missing" and not is_b2b)

    env_adj_pct = st.slider(
        "Environment Adjustment (modest % shift, ±5% cap)",
        min_value=-5.0,
        max_value=5.0,
        value=0.0,
        step=0.5,
        key="in_env_adj",
    )

    # Step 5: Platform Break-Even Gate
    st.markdown("#### Step 5: Platform Break-Even Gate")
    platform = st.selectbox(
        "Where are you placing this pick?",
        ["Kalshi", "PrizePicks", "Underdog Fantasy"],
        key="in_platform",
    )

    platform_implied_pct: Optional[float] = None
    if platform == "Kalshi":
        ask_cents = st.number_input("Kalshi Ask Price (in cents, e.g. 52 for 52¢)", min_value=1, max_value=99, value=52, step=1, key="in_kalshi_ask")
        fee, be_prob = kalshi_break_even(ask_cents / 100.0)
        platform_implied_pct = be_prob * 100.0
        st.info(
            f"Kalshi fee (`0.07 × p × (1 - p)`): **{fee*100:.2f}%**  |  "
            f"Total Break-Even Hurdle: **{platform_implied_pct:.2f}%**"
        )
    elif platform == "PrizePicks":
        pp_mode = st.selectbox(
            "PrizePicks Slip Type",
            [
                "5-Pick Flex (~54.34%)",
                "6-Pick Flex (~54.21%)",
                "2-Pick Power (~57.74%)",
                "3-Pick Power (~58.48%)",
                "4-Pick Power (~56.23%)",
                "Custom Implied %",
            ],
            key="in_pp_mode",
        )
        if "Custom" in pp_mode:
            platform_implied_pct = st.number_input("Custom PrizePicks Implied %", min_value=40.0, max_value=80.0, value=54.34, step=0.05, key="in_pp_custom")
        else:
            platform_implied_pct = float(pp_mode.split("~")[1].split("%")[0])
        st.info(f"PrizePicks Break-Even Hurdle: **{platform_implied_pct:.2f}%**")
    else:
        ud_mode = st.selectbox(
            "Underdog Fantasy Payout Type",
            [
                "Standard (~54.95%)",
                "Custom / Discounted Multiplier",
            ],
            key="in_ud_mode",
        )
        if "Standard" in ud_mode:
            platform_implied_pct = 54.95
            st.info("Underdog Fantasy Standard Break-Even Hurdle: **54.95%**")
        else:
            cu1, cu2 = st.columns(2)
            with cu1:
                ud_legs = st.number_input("Number of Picks in Slip", min_value=2, max_value=8, value=3, step=1, key="in_ud_legs")
            with cu2:
                ud_mult = st.number_input("Total Payout Multiplier (e.g. 6.0x)", min_value=1.5, max_value=200.0, value=6.0, step=0.1, key="in_ud_mult")
            platform_implied_pct = ((1.0 / ud_mult) ** (1.0 / ud_legs)) * 100.0
            st.info(f"Underdog Implied Per-Leg Hurdle: **{platform_implied_pct:.2f}%**")

    if st.button("➕ Add Pick to Analysis Report", type="primary", use_container_width=True):
        leg_obj = {
            "sport": sport,
            "event_id": selected_event_id,
            "game": (game_label or "").strip() or f"{sport} Game",
            "player": player_name.strip() or "Unnamed Player",
            "prop": prop_type,
            "side": side,
            "platform": platform,
            "platform_line": _parse_float(platform_line_str),
            "anchor_line": _parse_float(anchor_line_str),
            "anchor_source": anchor_source,
            "anchor_tier": anchor_tier,
            "over_odds": _parse_float(over_odds_str),
            "under_odds": _parse_float(under_odds_str),
            "bk2_over_odds": _parse_float(bk2_over_odds_str),
            "bk2_under_odds": _parse_float(bk2_under_odds_str),
            "manual_base_prob_pct": _parse_float(manual_est_str),
            "role_floor_status": role_floor_status,
            "role_adj_pct": role_adj_pct,
            "env_adj_pct": env_adj_pct,
            "env_missing": env_missing,
            "env_notes": " • ".join(env_notes_parts),
            "wind_mph": wind_val,
            "spread_abs": spread_abs,
            "is_b2b": is_b2b,
            "platform_implied_pct": platform_implied_pct,
        }
        st.session_state["slate_legs"].append(leg_obj)
        st.success(f"Added **{leg_obj['player']} — {leg_obj['side']} {leg_obj['prop']}**! Open Tab **3. Analysis Report** to view the verdict.")

# ---------------------------------------------------------------------------
# TAB 2: Live Feeds & Free Player Game Logs
# ---------------------------------------------------------------------------
with tab_live:
    st.subheader("Live Odds, DFS Lines, Kalshi, Weather & Last 10 Games")
    st.caption("All live calls are cached so the app feels snappy and doesn't burn through your free API credits.")

    live_sport = st.radio("Choose Sport for Live Pulls", ["NFL", "NBA"], horizontal=True, key="live_sport")

    st.markdown("#### 1. The Odds API — Pinnacle, DraftKings & FanDuel")
    if st.button("Pull Live Games & Spreads/Totals", key="btn_odds_games"):
        with st.spinner("Checking The Odds API (auto-rotating backup keys if needed)..."):
            games, state, msg = fetch_odds_api_games(live_sport)
            st.session_state[f"odds_games_{live_sport}"] = games
            st.session_state[f"odds_msg_{live_sport}"] = (state, msg)

    if f"odds_msg_{live_sport}" in st.session_state:
        ost, omsg = st.session_state[f"odds_msg_{live_sport}"]
        st.markdown(status_badge_html(omsg, ost), unsafe_allow_html=True)

    games_list = st.session_state.get(f"odds_games_{live_sport}", [])
    if games_list:
        labels = [format_game_dropdown_label(g, live_sport) for g in games_list]
        chosen_idx = st.selectbox("Select a Game", range(len(labels)), format_func=lambda i: labels[i], key="live_game_idx")
        chosen_game = games_list[chosen_idx]
        env = extract_game_environment(chosen_game)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Home Spread", f"{env['home_spread']:+.1f}" if env["home_spread"] is not None else "Missing")
        m2.metric("Game Total", f"{env['total']:.1f}" if env["total"] is not None else "Missing")
        m3.metric("Home Implied", f"{env['home_implied_total']:.1f}" if env["home_implied_total"] is not None else "Missing")
        m4.metric("Away Implied", f"{env['away_implied_total']:.1f}" if env["away_implied_total"] is not None else "Missing")

        mk_dict = NFL_MARKETS if live_sport == "NFL" else NBA_MARKETS
        mk_label = st.selectbox("Select Prop Market to Pull", list(mk_dict.keys()), key="live_prop_mkt")
        if st.button("Pull Player Props for Selected Game", key="btn_pull_props"):
            with st.spinner("Pulling Pinnacle, DraftKings & FanDuel prop odds..."):
                ev_data, pst, pmsg = fetch_odds_api_event_props(live_sport, chosen_game.get("id", ""), mk_dict[mk_label])
                st.markdown(status_badge_html(pmsg, pst), unsafe_allow_html=True)
                prop_df = parse_prop_book_lines(ev_data, mk_dict[mk_label])
                if prop_df.empty:
                    st.info("Missing — no two-way player props returned for this market/game yet.")
                else:
                    st.dataframe(prop_df[["Book", "Player", "Line", "Over", "Under"]], use_container_width=True, hide_index=True)

    st.markdown("#### 2. SportsGameOdds — PrizePicks & Underdog Lines")
    sgo_filter = st.text_input("Optional player name filter", placeholder="e.g. Mahomes or Jokic", key="sgo_filter")
    if st.button("Pull Live PrizePicks & Underdog Lines", key="btn_sgo"):
        with st.spinner("Checking SportsGameOdds (auto-rotating backup keys if needed)..."):
            sgo_events, sst, smsg = fetch_sportsgameodds_dfs(live_sport)
            st.markdown(status_badge_html(smsg, sst), unsafe_allow_html=True)
            dfs_df = parse_sgo_dfs_lines(sgo_events, sgo_filter)
            if dfs_df.empty:
                st.info("Missing — no matching PrizePicks or Underdog lines found right now.")
            else:
                st.dataframe(dfs_df, use_container_width=True, hide_index=True)

    st.markdown("#### 3. Kalshi Public Markets (No Key Needed)")
    kalshi_q = st.text_input("Search Kalshi open markets", placeholder="e.g. NFL, NBA, yards, points", key="kalshi_q")
    if st.button("Check Kalshi Prices", key="btn_kalshi"):
        with st.spinner("Checking Kalshi public market prices..."):
            kdf, kst, kmsg = fetch_kalshi_markets(kalshi_q)
            st.markdown(status_badge_html(kmsg, kst), unsafe_allow_html=True)
            if not kdf.empty:
                st.dataframe(kdf, use_container_width=True, hide_index=True)

    st.markdown("#### 4. Free Player Game Logs — Last 10 Games (No Key Needed)")
    if live_sport == "NFL":
        if st.button("Load NFL Active Players & Stats", key="btn_load_nfl"):
            with st.spinner("Loading free NFL stats..."):
                ndf, nst, nmsg = fetch_nfl_player_stats_cached()
                st.session_state["nfl_stats_df"] = ndf
                st.session_state["nfl_stats_msg"] = (nst, nmsg)
        if "nfl_stats_msg" in st.session_state:
            st.markdown(status_badge_html(st.session_state["nfl_stats_msg"][1], st.session_state["nfl_stats_msg"][0]), unsafe_allow_html=True)
        ndf = st.session_state.get("nfl_stats_df", pd.DataFrame())
        if not ndf.empty:
            name_col = "player_display_name" if "player_display_name" in ndf.columns else "player_name"
            players = sorted({str(x) for x in ndf[name_col].dropna().unique()})
            chosen_nfl = st.selectbox("Pick an NFL Player", players, key="sel_nfl_player")
            last10, wstats = summarize_nfl_player_last_10(ndf, chosen_nfl)
            if not last10.empty:
                st.caption("Weighted averages (recent games count more heavily):")
                show_cols = [c for c in ["season", "week", "recent_team", "opponent_team", "attempts", "passing_yards", "passing_tds", "carries", "rushing_yards", "targets", "receptions", "receiving_yards", "target_share"] if c in last10.columns]
                st.dataframe(last10[show_cols], use_container_width=True, hide_index=True)
                st.json({k: (round(v, 2) if isinstance(v, float) else v) for k, v in wstats.items() if v is not None})
    else:
        if st.button("Load Active NBA Player List", key="btn_load_nba_list"):
            with st.spinner("Loading active NBA players..."):
                plist, pst, pmsg = fetch_nba_active_players()
                st.session_state["nba_players_list"] = plist
                st.session_state["nba_players_msg"] = (pst, pmsg)
        if "nba_players_msg" in st.session_state:
            st.markdown(status_badge_html(st.session_state["nba_players_msg"][1], st.session_state["nba_players_msg"][0]), unsafe_allow_html=True)
        nba_list = st.session_state.get("nba_players_list", [])
        nba_query = st.selectbox("Pick an NBA Player", nba_list, key="sel_nba_player") if nba_list else st.text_input("Type NBA Player Full Name", placeholder="e.g. Nikola Jokic", key="in_nba_manual_player")
        if st.button("Load Last 10 NBA Games (excludes <8 min exits)", key="btn_load_nba_10"):
            with st.spinner("Loading last 10 NBA games..."):
                gdf, gst, gmsg, excl = fetch_nba_last_10_games(nba_query)
                st.markdown(status_badge_html(gmsg, gst), unsafe_allow_html=True)
                if not gdf.empty:
                    keep = [c for c in ["GAME_DATE", "MATCHUP", "MIN", "PTS", "REB", "AST", "FG3M", "STL", "BLK"] if c in gdf.columns]
                    st.dataframe(gdf[keep], use_container_width=True, hide_index=True)
                    st.caption(
                        f"Weighted averages (newest games weighted heavier): "
                        f"PTS **{weighted_average(gdf['PTS'].tolist()):.1f}** | "
                        f"REB **{weighted_average(gdf['REB'].tolist()):.1f}** | "
                        f"AST **{weighted_average(gdf['AST'].tolist()):.1f}** | "
                        f"MIN **{weighted_average(gdf['MIN_NUM'].tolist()):.1f}**"
                    )

# ---------------------------------------------------------------------------
# TAB 3: Exact 4-Part Analysis Report + Copy/Download + One-Click Log
# ---------------------------------------------------------------------------
with tab_results:
    st.subheader("Analysis Report (4-Part Format)")
    legs = st.session_state["slate_legs"]

    if not legs:
        st.info("No picks added yet. Go to **1. Add & Check Pick** to analyze your first player prop.")
    else:
        col_top1, col_top2 = st.columns([3, 1])
        with col_top2:
            if st.button("🗑️ Clear All Picks", use_container_width=True):
                st.session_state["slate_legs"] = []
                st.rerun()

        results = [evaluate_leg(l) for l in legs]

        st.markdown("### 1) Summary Table")
        summary_rows = []
        for r in results:
            line_disp = f"{r['line']}" if r["line"] is not None else "Missing"
            est_disp = (
                f"{r['true_low_pct']:.1f}% – {r['true_high_pct']:.1f}%"
                if r["true_low_pct"] is not None and r["true_high_pct"] is not None
                else "Missing"
            )
            summary_rows.append(
                {
                    "Player/Prop": f"{r['player']} ({r['side']} {line_disp} {r['prop']})",
                    "Platform Implied %": f"{r['platform_implied_pct']:.2f}%" if r["platform_implied_pct"] is not None else "Missing",
                    "Estimated True % Range": est_disp,
                    "Edge %": f"{r['edge_pct']:+.2f}%" if r["edge_pct"] is not None else "Missing",
                    "Confidence": r["confidence"],
                    "Verdict": r["verdict"],
                }
            )
        summary_df = pd.DataFrame(summary_rows)
        st.dataframe(summary_df, use_container_width=True, hide_index=True)

        st.caption("Tap **Log Pick** on any play you actually place so you can track closing line value (CLV) later:")
        for idx, r in enumerate(results):
            c1, c2 = st.columns([4, 1.3])
            badge_state = "play" if r["verdict"] == "Play" else ("flip" if "Flip" in r["verdict"] else "pass")
            with c1:
                st.markdown(
                    f"**{r['player']}** — {r['side']} {r['line'] if r['line'] is not None else '?'} {r['prop']} "
                    f"({r['platform']}) {status_badge_html(r['verdict'], badge_state)}",
                    unsafe_allow_html=True,
                )
            with c2:
                if st.button("📝 Log Pick", key=f"log_btn_{idx}", use_container_width=True):
                    new_row = {
                        "Date": dt.date.today().isoformat(),
                        "Sport": r["sport"],
                        "Game": r["game"],
                        "Player": r["player"],
                        "Prop": r["prop"],
                        "Side": r["side"],
                        "Line": r["line"] if r["line"] is not None else "",
                        "Platform": r["platform"],
                        "Platform Implied %": r["platform_implied_pct"] if r["platform_implied_pct"] is not None else "",
                        "Est True Low %": r["true_low_pct"] if r["true_low_pct"] is not None else "",
                        "Est True High %": r["true_high_pct"] if r["true_high_pct"] is not None else "",
                        "Edge %": r["edge_pct"] if r["edge_pct"] is not None else "",
                        "Confidence": r["confidence"],
                        "Verdict": r["verdict"],
                        "Pinnacle Closing Odds (American)": "",
                        "Closing Fair %": "",
                        "CLV %": "",
                        "Outcome": "Pending",
                        "Notes": "",
                    }
                    st.session_state["bet_log"] = pd.concat(
                        [st.session_state["bet_log"], pd.DataFrame([new_row])],
                        ignore_index=True,
                    )
                    st.toast(f"Logged {r['player']} to Bet Log!")

        st.markdown("### 2) Same-Game Parlay Check")
        games_with_multi = sorted({r["game"] for r in results if sum(1 for x in results if x["game"] == r["game"]) >= 2})
        if not games_with_multi:
            st.write("No game has 2+ picks yet — every pick is currently evaluated as a standalone single.")
        else:
            for gname in games_with_multi:
                st.session_state["game_scripts"][gname] = st.text_input(
                    f"1-sentence game script for **{gname}**",
                    value=st.session_state["game_scripts"].get(gname, ""),
                    placeholder="e.g. Close, fast-paced game where both teams stay aggressive throwing the ball.",
                    key=f"script_{gname}",
                )
            sgp_checks = evaluate_sgp_correlation(results, st.session_state["game_scripts"])
            for chk in sgp_checks:
                if chk["warning"]:
                    st.error(
                        f"**Correlation Warning ({chk['game']}):** 2+ legs in this game **Hurt** each other. "
                        "Consider splitting them or dropping the weaker leg."
                    )
                st.markdown(f"**Game:** {chk['game']}  \n**Script:** {chk['script']}")
                st.dataframe(pd.DataFrame(chk["legs"]), use_container_width=True, hide_index=True)

        st.markdown("### 3) Missing Data Checklist")
        all_missing: List[str] = []
        for r in results:
            for m in r["missing_items"]:
                item = f"{r['player']} ({r['prop']}): {m}"
                if item not in all_missing:
                    all_missing.append(item)

        if not all_missing:
            st.success("All key inputs for these picks are filled in — nothing marked Missing.")
        else:
            for item in all_missing:
                st.markdown(f"- Missing: **{item}**")
            st.warning(
                "**3 Short Questions Before Making a Final Call:**\n"
                "1. What are the two-way Over/Under odds on Pinnacle (or DraftKings + FanDuel / Betwatch.io / OddsPortal) on this **exact** line?\n"
                "2. Are there any late injury, snap-count, or minutes-limit updates affecting this player's floor today?\n"
                "3. Is your platform offering a discounted payout multiplier or an exact whole-number line with push risk?"
            )

        st.markdown("### 4) Biggest Risk (1 sentence per pick)")
        for r in results:
            st.markdown(f"- **{r['player']} ({r['side']} {r['prop']}):** {r['biggest_risk']}")

        st.markdown("#### Download or Copy Summary")
        lines_out = [
            "NFL & NBA Player Prop Analyst (Version 1.0) — Summary Report",
            f"Generated: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}",
            "",
            "1) SUMMARY TABLE",
        ]
        for row in summary_rows:
            lines_out.append(
                f"- {row['Player/Prop']} | Platform: {row['Platform Implied %']} | "
                f"True Range: {row['Estimated True % Range']} | Edge: {row['Edge %']} | "
                f"Conf: {row['Confidence']} | Verdict: {row['Verdict']}"
            )
        lines_out.append("")
        lines_out.append("2) BIGGEST RISK")
        for r in results:
            lines_out.append(f"- {r['player']} ({r['side']} {r['prop']}): {r['biggest_risk']}")
        summary_text = "\n".join(lines_out)

        dl1, dl2 = st.columns(2)
        with dl1:
            st.download_button(
                "⬇️ Download Summary (.txt)",
                data=summary_text.encode("utf-8"),
                file_name=f"prop_report_{dt.date.today().isoformat()}.txt",
                mime="text/plain",
                use_container_width=True,
            )
        with dl2:
            st.download_button(
                "⬇️ Download Summary Table (.csv)",
                data=summary_df.to_csv(index=False).encode("utf-8"),
                file_name=f"prop_summary_{dt.date.today().isoformat()}.csv",
                mime="text/csv",
                use_container_width=True,
            )
        with st.expander("Copy-Ready Text Summary", expanded=False):
            st.code(summary_text, language=None)

# ---------------------------------------------------------------------------
# TAB 4: Post-Bet CLV & Calibration Log
# ---------------------------------------------------------------------------
with tab_log:
    st.subheader("Post-Bet CLV & Calibration Log")
    st.info(
        "**Important backup note:** Free Streamlit Community Cloud apps restart occasionally, which clears "
        "temporary memory. Always tap **Download Log (CSV)** after updating your picks, and use "
        "**Upload Saved Log (CSV)** next time (or keep your backup in a Google Sheet)."
    )

    u_col1, u_col2 = st.columns(2)
    with u_col1:
        uploaded = st.file_uploader("Upload Saved Log (CSV)", type=["csv"], key="upload_log_csv")
        if uploaded is not None:
            try:
                loaded_df = pd.read_csv(uploaded)
                for col in LOG_COLUMNS:
                    if col not in loaded_df.columns:
                        loaded_df[col] = ""
                st.session_state["bet_log"] = loaded_df[LOG_COLUMNS].copy()
                st.success(f"Loaded {len(loaded_df)} saved pick(s) from your CSV backup.")
            except Exception:
                st.error("Could not read that CSV file. Make sure it was downloaded from this app.")
    with u_col2:
        csv_bytes = st.session_state["bet_log"].to_csv(index=False).encode("utf-8")
        st.download_button(
            "⬇️ Download Log (CSV)",
            data=csv_bytes,
            file_name=f"prop_analyst_bet_log_{dt.date.today().isoformat()}.csv",
            mime="text/csv",
            use_container_width=True,
        )

    st.write("Update **Pinnacle Closing Odds (American)** and **Outcome** (`Win`, `Loss`, `Push`, `Pending`) right in the table below:")
    edited = st.data_editor(
        st.session_state["bet_log"],
        num_rows="dynamic",
        use_container_width=True,
        column_config={
            "Outcome": st.column_config.SelectboxColumn(
                "Outcome",
                options=["Pending", "Win", "Loss", "Push"],
                default="Pending",
            ),
            "Confidence": st.column_config.SelectboxColumn(
                "Confidence",
                options=["Low", "Med", "High"],
            ),
        },
        key="log_editor",
    )

    recalc = edited.copy()
    for i, row in recalc.iterrows():
        close_odds_val = row.get("Pinnacle Closing Odds (American)")
        plat_imp = row.get("Platform Implied %")
        try:
            co = float(str(close_odds_val).replace("+", "").strip())
            cp = american_to_implied_prob(co)
            if cp is not None:
                close_pct = round(cp * 100.0, 2)
                recalc.at[i, "Closing Fair %"] = close_pct
                if str(plat_imp).strip() != "":
                    recalc.at[i, "CLV %"] = round(close_pct - float(str(plat_imp).replace("%", "")), 2)
        except (TypeError, ValueError):
            pass

    st.session_state["bet_log"] = recalc

    st.markdown("#### Calibration by Confidence Tier (Low / Med / High)")
    if recalc.empty:
        st.caption("Log your first pick from Tab 3 (or upload a saved CSV) to see win rate and average CLV by confidence.")
    else:
        cal_rows = []
        for tier in ["High", "Med", "Low"]:
            sub = recalc[recalc["Confidence"] == tier]
            settled = sub[sub["Outcome"].isin(["Win", "Loss"])]
            wins = int((settled["Outcome"] == "Win").sum())
            losses = int((settled["Outcome"] == "Loss").sum())
            total_wl = wins + losses
            win_rate = f"{(wins / total_wl) * 100.0:.1f}%" if total_wl > 0 else "No settled picks"
            clv_nums = pd.to_numeric(sub["CLV %"], errors="coerce").dropna()
            avg_clv = f"{clv_nums.mean():+.2f}%" if not clv_nums.empty else "Missing"
            cal_rows.append(
                {
                    "Confidence": tier,
                    "Total Logged": len(sub),
                    "Record (W-L)": f"{wins}-{losses}",
                    "Win Rate": win_rate,
                    "Average CLV %": avg_clv,
                }
            )
        st.dataframe(pd.DataFrame(cal_rows), use_container_width=True, hide_index=True)
