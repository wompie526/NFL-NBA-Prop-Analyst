"""
NFL & NBA Player Prop Analyst — Version 3.3
Plain-English Prop Board + Mobile Bet Slip + Results & SGP Check + CLV Log
No coding jargon. Graceful fallback whenever a live feed is unavailable.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import io
import json
import math
import re
from typing import Any, Dict, List, Optional, Tuple
try:
    from zoneinfo import ZoneInfo
except Exception:
    ZoneInfo = None  # type: ignore

import numpy as np
import pandas as pd
import requests
import streamlit as st

# Optional free game-log libraries (fail gracefully if unavailable)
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
# PAGE CONFIG & GLOBAL CONSTANTS
# =============================================================================

st.set_page_config(
    page_title="Prop Analyst — v3.3",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

APP_VERSION = "3.3"

# Brand & visual palette (PropHQ-inspired dark obsidian + lime accent)
BG_MAIN = "#0b0f14"
BG_CARD = "#131922"
BG_ELEVATED = "#1a222d"
BORDER_COLOR = "#242f3d"
ACCENT_LIME = "#10b981"
ACCENT_AMBER = "#f59e0b"
ACCENT_SLATE = "#64748b"
ACCENT_RED = "#f87171"
TEXT_PRIMARY = "#f1f5f9"
TEXT_MUTED = "#94a3b8"

# PropHQ-style sport stat chips -> The Odds API market keys
NBA_STAT_CHIPS: List[Tuple[str, str]] = [
    ("All stats", "all"),
    ("Threes", "player_threes"),
    ("Rebounds", "player_rebounds"),
    ("PRA", "player_points_rebounds_assists"),
    ("Points", "player_points"),
    ("Assists", "player_assists"),
    ("Blocks", "player_blocks"),
    ("Steals", "player_steals"),
]

NFL_STAT_CHIPS: List[Tuple[str, str]] = [
    ("All stats", "all"),
    ("Pass Yds", "player_pass_yds"),
    ("Rush Yds", "player_rush_yds"),
    ("Rec Yds", "player_reception_yds"),
    ("Receptions", "player_receptions"),
    ("Pass Att", "player_pass_attempts"),
    ("Carries", "player_rush_attempts"),
    ("TDs", "player_anytime_td"),
]

MARKET_TO_LABEL: Dict[str, str] = {k: lbl for lbl, k in NBA_STAT_CHIPS + NFL_STAT_CHIPS if k != "all"}
LABEL_TO_MARKET: Dict[str, str] = {lbl: k for lbl, k in NBA_STAT_CHIPS + NFL_STAT_CHIPS if k != "all"}

BOOKMAKER_LABELS: Dict[str, str] = {
    "pinnacle": "Pinnacle",
    "draftkings": "DraftKings",
    "fanduel": "FanDuel",
    "betmgm": "BetMGM",
    "caesars": "Caesars",
    "williamhill_us": "Caesars",
    "espnbet": "ESPN BET",
    "betrivers": "BetRivers",
    "fanatics": "Fanatics",
    "prizepicks": "PrizePicks",
    "underdog": "Underdog",
}

SHARP_PRIORITY = ["pinnacle", "draftkings", "fanduel", "betmgm", "williamhill_us", "caesars", "espnbet"]
BOOK_WEIGHTS: Dict[str, float] = {
    "pinnacle": 4.0,
    "draftkings": 2.0,
    "fanduel": 2.0,
    "betmgm": 1.2,
    "caesars": 1.2,
    "williamhill_us": 1.2,
    "espnbet": 1.0,
    "betrivers": 1.0,
    "fanatics": 1.0,
}

SPORT_TO_ODDS_KEY = {
    "NBA": "basketball_nba",
    "NFL": "americanfootball_nfl",
}

SPORT_TO_ESPN = {
    "NBA": ("basketball", "nba"),
    "NFL": ("football", "nfl"),
}

# NFL volatility multipliers (SD / mean) & curve shape from framework v2.0+
NFL_VOLATILITY: Dict[str, Dict[str, Any]] = {
    "Pass Att": {"mult": 0.25, "skewed": False, "note": "Symmetric bell curve"},
    "Carries": {"mult": 0.39, "skewed": False, "note": "Symmetric bell curve"},
    "Pass Yds": {"mult": 0.30, "skewed": False, "note": "Symmetric bell curve"},
    "Rush Yds (All)": {"mult": 0.56, "skewed": True, "note": "Right-skewed (big runs pull average up)"},
    "Rush Yds (Workhorse 80+ ypg)": {"mult": 0.42, "skewed": True, "note": "Right-skewed, tighter range"},
    "Rush Yds (Committee <60 ypg)": {"mult": 0.63, "skewed": True, "note": "Right-skewed, wide boom/bust"},
    "Rec Yds": {"mult": 0.64, "skewed": True, "note": "Right-skewed (big catches pull average up)"},
    "Receptions": {"mult": 0.45, "skewed": False, "note": "Moderate low-count volatility"},
    "TDs": {"mult": 0.90, "skewed": True, "note": "Very volatile low-count stat · Starting default (not backtested yet)"},
}

# Team abbreviation lookup (common NBA & NFL full names -> abbr)
TEAM_ABBR: Dict[str, str] = {
    # NBA
    "Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN",
    "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI", "Cleveland Cavaliers": "CLE",
    "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET",
    "Golden State Warriors": "GSW", "Houston Rockets": "HOU", "Indiana Pacers": "IND",
    "LA Clippers": "LAC", "Los Angeles Clippers": "LAC", "Los Angeles Lakers": "LAL",
    "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL",
    "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP", "New York Knicks": "NYK",
    "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI",
    "Phoenix Suns": "PHX", "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC",
    "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA",
    "Washington Wizards": "WAS",
    # NFL
    "Arizona Cardinals": "ARI", "Atlanta Falcons": "ATL", "Baltimore Ravens": "BAL",
    "Buffalo Bills": "BUF", "Carolina Panthers": "CAR", "Chicago Bears": "CHI",
    "Cincinnati Bengals": "CIN", "Cleveland Browns": "CLE", "Dallas Cowboys": "DAL",
    "Denver Broncos": "DEN", "Detroit Lions": "DET", "Green Bay Packers": "GB",
    "Houston Texans": "HOU", "Indianapolis Colts": "IND", "Jacksonville Jaguars": "JAX",
    "Kansas City Chiefs": "KC", "Las Vegas Raiders": "LV", "Los Angeles Chargers": "LAC",
    "Los Angeles Rams": "LAR", "Miami Dolphins": "MIA", "Minnesota Vikings": "MIN",
    "New England Patriots": "NE", "New Orleans Saints": "NO", "New York Giants": "NYG",
    "New York Jets": "NYJ", "Philadelphia Eagles": "PHI", "Pittsburgh Steelers": "PIT",
    "San Francisco 49ers": "SF", "Seattle Seahawks": "SEA", "Tampa Bay Buccaneers": "TB",
    "Tennessee Titans": "TEN", "Washington Commanders": "WAS",
}

ABBR_TO_FULL: Dict[str, str] = {}
for _full, _ab in TEAM_ABBR.items():
    ABBR_TO_FULL.setdefault(_ab, _full)

# NFL stadium lookup for Open-Meteo wind checks (lat, lon, is_dome)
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
    "Jacksonville Jaguars": (30.3239, -81.6373, False),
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
    "San Francisco 49ers": (37.4033, -121.9694, False),
    "Seattle Seahawks": (47.5952, -122.3316, False),
    "Tampa Bay Buccaneers": (27.9759, -82.5033, False),
    "Tennessee Titans": (36.1665, -86.7713, False),
    "Washington Commanders": (38.9076, -76.8645, False),
}

DEFAULT_LOG_COLUMNS = [
    "Date", "Sport", "Matchup", "Player", "Stat", "Side", "Line",
    "Platform", "Hurdle %", "True % Low", "True % High", "Edge %",
    "Confidence", "Verdict", "Stake $", "Entry Odds", "Pinnacle Close Odds",
    "CLV %", "Result", "Notes",
]

CORRELATION_TEMPLATES: Dict[str, Dict[str, str]] = {
    "Custom": {
        "script": "",
        "hint": "Write your own 1-sentence story for how the game plays out.",
    },
    "NFL: Leading RB + Trailing QB/WR1": {
        "script": "Team A builds an early lead and leans on its running back while Team B throws heavily to catch up.",
        "hint": "RB rushes/yards Over + opposing QB attempts/yards Over + opposing WR1 receptions/yards Over usually move together.",
    },
    "NBA: PG Assists + Roll-Man Points/Rebounds": {
        "script": "The offense runs steady pick-and-roll action against drop coverage, creating easy looks inside.",
        "hint": "Starting PG assists Over pairs well with the starting center's points Over (and sometimes rebounds Over).",
    },
}

# Platform baseline break-even probabilities (exact audited math)
PLATFORM_HURDLES = {
    "Kalshi": 0.50,        # overridden by contract ask price + fee
    "PrizePicks": 0.5425,  # 5-Pick Flex (10x/2x/0.4x) multi-tier break-even
    "Underdog": 0.5493,    # 5-Pick Standard (20x) Power break-even
}

PAYOUT_PRESETS: Dict[str, Optional[float]] = {
    "Default (PP 5-Flex 54.25% · UD 5-Std 54.93%)": None,
    "PP 6-Pick Flex · 25x/2x/0.4x (54.21%)": 0.5421,
    "PP 5-Pick Flex · 10x/2x/0.4x (54.25%)": 0.5425,
    "PP 6-Pick Power · 37.5x (54.66%)": 0.5466,
    "PP 5-Pick Power / UD Std · 20x (54.93%)": 0.5493,
    "PP 3-Pick Power 6x / 4-Flex 6x/1.5x (55.03%)": 0.5503,
    "PP 4-Pick Power · 10x (56.23%)": 0.5623,
    "PP 2-Pick Power 3x / 3-Flex 3x/1x (57.74%)": 0.5774,
    "Custom % (confirm real multiplier)": -1.0,
}

VOLATILE_STATS = {"Threes", "Blocks", "Steals", "TDs"}


def is_volatile_half_line(stat_label: str, line: float) -> bool:
    """Flag low-count 0.5 lines (Threes, Blocks, Steals, TDs, or any 0.5 line) as volatile."""
    return line <= 0.55 or (stat_label in VOLATILE_STATS and line <= 0.55)


def is_steep_price_volatile(stat_label: str, line: float, hurdle_p: float) -> bool:
    """Flag 75%+ break-even hurdle on volatile discrete stats (one spike wipes out 3-4 wins)."""
    if hurdle_p < 0.75:
        return False
    return is_volatile_half_line(stat_label, line) or (stat_label in VOLATILE_STATS)


def compute_role_tier(sport: str, stat_label: str, loaded_logs: Optional[Dict[str, Any]]) -> Tuple[str, str]:
    """Compute player Role Tier from REAL loaded minutes/usage floor (never guesses when logs missing)."""
    if not isinstance(loaded_logs, dict):
        return "", ""
    if sport == "NBA":
        mpg = float(loaded_logs.get("l10_min") or loaded_logs.get("szn_min") or 0.0)
        if mpg <= 0.0:
            return "", ""
        if mpg >= 28.0:
            return "Core", f"{mpg:.1f} MPG — Core/Lead can lose late minutes in blowouts."
        if mpg >= 18.0:
            return "Rotation", f"{mpg:.1f} MPG — Rotation minutes can swing modestly by game script."
        return "Bench", f"{mpg:.1f} MPG — Bench/Role can gain garbage-time minutes in blowouts."
    # NFL volume-floor tiers (QB >=25 att, RB >=12 car, WR/TE >=5 rec)
    l10_m = float(loaded_logs.get("l10_mean") or 0.0)
    if stat_label == "Pass Att":
        return ("Lead", "Lead QB volume (≥25 att) — watch late blowout kneel-downs.") if l10_m >= 25.0 else ("Role", "Lower-volume/split QB role — game script drives spikes.")
    if stat_label == "Carries":
        return ("Lead", "Lead RB volume (≥12 car) — benefits from leads, can lose late blowout reps.") if l10_m >= 12.0 else ("Role", "Committee/Role RB — can gain garbage-time touches.")
    if stat_label == "Receptions":
        return ("Lead", "Lead target role (≥5 rec) — can dip late if team leads big.") if l10_m >= 5.0 else ("Role", "Role receiver — trailing scripts boost late targets.")
    return "", ""


# =============================================================================
# CUSTOM CSS — CLEAN DARK OBSIDIAN + LIME ACCENT (MOBILE-FIRST)
# =============================================================================

def inject_css() -> None:
    st.markdown(
        f"""<style>
/* App background & mobile spacing */
.stApp {{
background-color: {BG_MAIN};
color: {TEXT_PRIMARY};
font-family: -apple-system, BlinkMacSystemFont, "Inter", "Segoe UI", Roboto, sans-serif;
}}
.block-container {{
padding-top: 0.75rem !important;
padding-bottom: 3rem !important;
padding-left: 0.85rem !important;
padding-right: 0.85rem !important;
max-width: 820px !important;
margin: 0 auto !important;
}}
#MainMenu, footer, header {{
visibility: hidden;
height: 0;
}}
/* Typography */
h1, h2, h3, h4 {{
color: {TEXT_PRIMARY} !important;
letter-spacing: -0.02em;
}}
p, label, span, div {{
color: inherit;
}}
.brand-title {{
font-size: 1.55rem;
font-weight: 800;
letter-spacing: -0.03em;
color: {TEXT_PRIMARY};
margin: 0;
line-height: 1.1;
}}
.brand-sub {{
font-size: 0.72rem;
color: {TEXT_MUTED};
margin-left: 0.4rem;
font-weight: 500;
}}
/* Segmented toggle buttons (NFL | NBA & Nav tabs) */
div[data-testid="stRadio"] > div {{
gap: 0.25rem !important;
}}
.stButton > button {{
border-radius: 10px !important;
border: 1px solid {BORDER_COLOR} !important;
background-color: {BG_CARD} !important;
color: {TEXT_PRIMARY} !important;
font-weight: 600 !important;
font-size: 0.84rem !important;
padding: 0.4rem 0.75rem !important;
transition: all 0.15s ease !important;
white-space: nowrap !important;
}}
.stButton > button:hover {{
border-color: {ACCENT_LIME} !important;
color: {ACCENT_LIME} !important;
}}
.stButton > button[kind="primary"] {{
background-color: {ACCENT_LIME} !important;
color: #052e22 !important;
border-color: {ACCENT_LIME} !important;
font-weight: 800 !important;
}}
.stButton > button[kind="primary"]:hover {{
background-color: #34d399 !important;
color: #052e22 !important;
border-color: #34d399 !important;
}}
/* Freshness banner */
.fresh-banner {{
background: linear-gradient(90deg, rgba(217, 119, 6, 0.16), rgba(217, 119, 6, 0.08));
border: 1px solid rgba(245, 158, 11, 0.42);
border-left: 3px solid {ACCENT_AMBER};
border-radius: 10px;
padding: 0.55rem 0.8rem;
font-size: 0.8rem;
line-height: 1.3;
color: #fcd34d;
font-weight: 600;
}}
.fresh-banner-ok {{
background: rgba(16, 185, 129, 0.10);
border: 1px solid rgba(16, 185, 129, 0.35);
border-left: 3px solid {ACCENT_LIME};
border-radius: 10px;
padding: 0.55rem 0.8rem;
font-size: 0.8rem;
line-height: 1.3;
color: #6ee7b7;
font-weight: 600;
}}
/* PropHQ stacked horizontal scrollable pill bars */
div[data-testid="stPills"] > div {{
display: flex !important;
flex-wrap: nowrap !important;
overflow-x: auto !important;
gap: 0.4rem !important;
padding: 0.12rem 0 0.28rem 0 !important;
scrollbar-width: none !important;
-webkit-overflow-scrolling: touch !important;
}}
div[data-testid="stPills"] > div::-webkit-scrollbar {{
display: none !important;
}}
div[data-testid="stPills"] button {{
flex: 0 0 auto !important;
white-space: nowrap !important;
border-radius: 999px !important;
background-color: #131922 !important;
border: 1px solid {BORDER_COLOR} !important;
color: #cbd5e1 !important;
font-size: 0.8rem !important;
font-weight: 600 !important;
padding: 0.3rem 0.78rem !important;
min-height: 32px !important;
}}
:root {{
--primary-color: #10b981 !important;
}}
div[data-testid="stPills"] button[aria-pressed="true"],
div[data-testid="stPills"] button[kind="pillsActive"],
div[data-testid="stPills"] button[data-testid*="pillsActive"],
div[data-testid="stButtonGroup"] button[aria-pressed="true"],
div[data-testid="stButtonGroup"] button[kind="pillsActive"],
div[data-testid="stButtonGroup"] button[data-testid*="pillsActive"],
div[data-testid="stButtonGroup"] button[kind="segmented_controlActive"],
div[data-testid="stButtonGroup"] button[data-testid*="segmented_controlActive"],
div[data-testid="stSegmentedControl"] button[aria-pressed="true"],
div[data-testid="stSegmentedControl"] button[kind="segmented_controlActive"],
button[data-testid="stBaseButton-pillsActive"],
button[data-testid="stBaseButton-segmented_controlActive"],
button[data-baseweb="tag"][aria-checked="true"] {{
background-color: rgba(16, 185, 129, 0.14) !important;
border: 1.5px solid #10b981 !important;
border-color: #10b981 !important;
color: #34d399 !important;
box-shadow: none !important;
outline: none !important;
font-weight: 700 !important;
}}
div[data-testid="stPills"] button[aria-pressed="true"] *,
div[data-testid="stPills"] button[kind="pillsActive"] *,
div[data-testid="stButtonGroup"] button[aria-pressed="true"] *,
div[data-testid="stButtonGroup"] button[kind="pillsActive"] *,
div[data-testid="stButtonGroup"] button[kind="segmented_controlActive"] *,
div[data-testid="stSegmentedControl"] button[aria-pressed="true"] * {{
color: #34d399 !important;
}}
div[data-testid="stPills"] button:hover,
div[data-testid="stButtonGroup"] button:hover,
div[data-testid="stSegmentedControl"] button:hover {{
border-color: #10b981 !important;
color: #f1f5f9 !important;
}}
/* Top nav tab strip */
.nav-active button {{
border: none !important;
border-bottom: 2.5px solid {ACCENT_LIME} !important;
border-radius: 0 !important;
background: transparent !important;
color: {TEXT_PRIMARY} !important;
font-weight: 800 !important;
padding: 0.35rem 0.4rem !important;
}}
.nav-inactive button {{
border: none !important;
border-bottom: 2.5px solid transparent !important;
border-radius: 0 !important;
background: transparent !important;
color: {TEXT_MUTED} !important;
font-weight: 600 !important;
padding: 0.35rem 0.4rem !important;
}}
.nav-inactive button:hover {{
color: {TEXT_PRIMARY} !important;
border-color: transparent !important;
}}
/* Compact Prop Cards */
.prop-card {{
background-color: {BG_CARD};
border: 1px solid {BORDER_COLOR};
border-radius: 12px;
padding: 0.7rem 0.85rem;
margin-bottom: 0.18rem;
display: flex;
align-items: center;
justify-content: space-between;
gap: 0.75rem;
}}
.prop-left {{
min-width: 0;
flex: 1 1 auto;
}}
.prop-player {{
font-size: 0.96rem;
font-weight: 700;
color: {TEXT_PRIMARY};
line-height: 1.25;
white-space: nowrap;
overflow: hidden;
text-overflow: ellipsis;
}}
.prop-line {{
font-size: 0.8rem;
color: #cbd5e1;
font-weight: 500;
margin-top: 1px;
}}
.prop-meta {{
font-size: 0.73rem;
color: {TEXT_MUTED};
margin-top: 2px;
}}
.prop-right {{
text-align: right;
flex: 0 0 auto;
}}
.prop-prob {{
font-size: 1.15rem;
font-weight: 800;
color: {TEXT_PRIMARY};
line-height: 1.15;
font-variant-numeric: tabular-nums;
}}
.prop-ev-pos {{
font-size: 0.74rem;
font-weight: 700;
color: {ACCENT_LIME};
font-variant-numeric: tabular-nums;
}}
.prop-ev-neg {{
font-size: 0.74rem;
font-weight: 600;
color: {ACCENT_RED};
font-variant-numeric: tabular-nums;
}}
/* Count line */
.count-line {{
font-size: 0.8rem;
color: {TEXT_MUTED};
font-weight: 600;
margin: 0.35rem 0 0.5rem 0;
}}
.count-line span.pos {{
color: {ACCENT_LIME};
font-weight: 700;
}}
/* Detail drawer tables inside prop cards */
.detail-title {{
font-size: 0.78rem;
font-weight: 700;
color: {TEXT_MUTED};
margin: 0.45rem 0 0.3rem 0;
display: flex;
align-items: center;
justify-content: space-between;
}}
.agree-high {{
color: {ACCENT_LIME};
font-size: 0.72rem;
font-weight: 700;
}}
.agree-split {{
color: {ACCENT_AMBER};
font-size: 0.72rem;
font-weight: 700;
}}
table.prophq-tbl {{
width: 100%;
border-collapse: collapse;
font-size: 0.77rem;
margin-bottom: 0.45rem;
font-variant-numeric: tabular-nums;
}}
table.prophq-tbl th {{
text-align: left;
color: {TEXT_MUTED};
font-weight: 600;
padding: 0.3rem 0.35rem;
border-bottom: 1px solid {BORDER_COLOR};
}}
table.prophq-tbl th.num, table.prophq-tbl td.num {{
text-align: right;
}}
table.prophq-tbl td {{
padding: 0.35rem 0.35rem;
border-bottom: 1px solid rgba(36, 47, 61, 0.65);
color: #e2e8f0;
}}
table.prophq-tbl td.ev-pos {{
color: {ACCENT_LIME};
font-weight: 700;
text-align: right;
}}
table.prophq-tbl td.ev-neg {{
color: {ACCENT_RED};
text-align: right;
}}
/* Hero verdict card on Slip */
.hero-card {{
background-color: {BG_CARD};
border: 1px solid {BORDER_COLOR};
border-radius: 14px;
padding: 0.95rem 1.05rem;
margin: 0.5rem 0 0.75rem 0;
}}
.hero-top {{
display: flex;
justify-content: space-between;
align-items: center;
gap: 0.5rem;
margin-bottom: 0.75rem;
}}
.hero-badge {{
font-size: 0.85rem;
font-weight: 800;
padding: 0.25rem 0.75rem;
border-radius: 999px;
letter-spacing: 0.02em;
text-transform: uppercase;
}}
.badge-play {{
background: rgba(16, 185, 129, 0.16);
color: {ACCENT_LIME};
border: 1px solid {ACCENT_LIME};
}}
.badge-pass {{
background: rgba(100, 116, 139, 0.18);
color: #cbd5e1;
border: 1px solid {ACCENT_SLATE};
}}
.badge-flip {{
background: rgba(245, 158, 11, 0.16);
color: #fbbf24;
border: 1px solid {ACCENT_AMBER};
}}
.badge-missing {{
background: rgba(245, 158, 11, 0.12);
color: #fcd34d;
border: 1px dashed {ACCENT_AMBER};
}}
.mini-grid {{
display: grid;
grid-template-columns: repeat(3, 1fr);
gap: 0.5rem;
}}
.mini-cell {{
background: {BG_ELEVATED};
border: 1px solid {BORDER_COLOR};
border-radius: 10px;
padding: 0.45rem 0.6rem;
}}
.mini-label {{
font-size: 0.68rem;
color: {TEXT_MUTED};
font-weight: 600;
text-transform: uppercase;
letter-spacing: 0.03em;
}}
.mini-val {{
font-size: 0.96rem;
font-weight: 800;
color: {TEXT_PRIMARY};
margin-top: 1px;
font-variant-numeric: tabular-nums;
}}
/* Volatile 0.5 line caution badge */
.vol-badge {{
display: inline-block;
font-size: 0.67rem;
font-weight: 700;
padding: 0.1rem 0.45rem;
margin-left: 0.35rem;
border-radius: 999px;
background: rgba(245, 158, 11, 0.14);
border: 1px solid rgba(245, 158, 11, 0.55);
color: #fbbf24;
vertical-align: middle;
}}
.gap-badge {{
display: inline-block;
margin-left: 6px;
padding: 1px 6px;
border-radius: 6px;
font-size: 0.64rem;
font-weight: 700;
color: {ACCENT_AMBER};
background: rgba(245, 158, 11, 0.14);
border: 1px solid rgba(245, 158, 11, 0.45);
vertical-align: middle;
}}
.sim-wrap {{
background: {BG_ELEVATED};
border: 1px solid {BORDER_COLOR};
border-radius: 10px;
padding: 10px 12px 8px 12px;
margin: 8px 0 10px 0;
}}
.sim-bars {{
display: flex;
align-items: flex-end;
gap: 4px;
height: 92px;
padding-top: 8px;
border-bottom: 1px solid {BORDER_COLOR};
}}
.sim-bin {{
flex: 1;
display: flex;
flex-direction: column;
align-items: center;
justify-content: flex-end;
height: 100%;
min-width: 0;
}}
.sim-bar {{
width: 100%;
border-radius: 4px 4px 0 0;
min-height: 2px;
}}
.sim-bar-over {{ background: {ACCENT_LIME}; }}
.sim-bar-under {{ background: #475569; }}
.sim-bar-line {{
outline: 1.5px solid {ACCENT_AMBER};
outline-offset: -1px;
}}
.sim-x {{
display: flex;
justify-content: space-between;
font-size: 0.66rem;
color: {TEXT_MUTED};
margin-top: 4px;
}}
.l10-dots {{
display: flex;
flex-wrap: wrap;
gap: 6px;
margin-top: 8px;
align-items: center;
}}
.l10-dot {{
display: inline-block;
padding: 2px 6px;
border-radius: 999px;
font-size: 0.66rem;
font-weight: 700;
line-height: 1.2;
}}
.l10-over {{
background: rgba(16, 185, 129, 0.16);
border: 1px solid rgba(16, 185, 129, 0.55);
color: {ACCENT_LIME};
}}
.l10-under {{
background: rgba(100, 116, 139, 0.18);
border: 1px solid rgba(100, 116, 139, 0.45);
color: #cbd5e1;
}}
.disc-note {{
font-size: 0.74rem;
color: {TEXT_MUTED};
background: {BG_CARD};
border: 1px solid {BORDER_COLOR};
border-radius: 8px;
padding: 7px 10px;
margin: 6px 0 8px 0;
}}
.edge-meter-wrap {{
margin-top: 10px;
padding-top: 8px;
border-top: 1px solid {BORDER_COLOR};
}}
.edge-meter-head {{
display: flex;
justify-content: space-between;
font-size: 0.70rem;
color: {TEXT_MUTED};
margin-bottom: 4px;
}}
.edge-track {{
position: relative;
height: 10px;
border-radius: 999px;
background: #1e293b;
border: 1px solid {BORDER_COLOR};
overflow: visible;
}}
.edge-fill {{
position: absolute;
top: 0;
bottom: 0;
border-radius: 999px;
}}
.edge-hurdle {{
position: absolute;
top: -3px;
bottom: -3px;
width: 2.5px;
background: {ACCENT_AMBER};
border-radius: 2px;
}}
.edge-marker {{
position: absolute;
top: -3px;
width: 14px;
height: 14px;
border-radius: 999px;
transform: translateX(-50%);
border: 2px solid {BG_CARD};
}}
.l10-chart-wrap {{
background: {BG_ELEVATED};
border: 1px solid {BORDER_COLOR};
border-radius: 10px;
padding: 10px 10px 8px 10px;
margin: 8px 0 8px 0;
}}
.l10-chart-head {{
display: flex;
justify-content: space-between;
align-items: center;
font-size: 0.72rem;
color: {TEXT_MUTED};
margin-bottom: 6px;
}}
.l10-bars-box {{
position: relative;
display: flex;
align-items: flex-end;
gap: 5px;
height: 108px;
padding-top: 18px;
border-bottom: 1px solid {BORDER_COLOR};
}}
.l10-bar-col {{
flex: 1;
display: flex;
flex-direction: column;
align-items: center;
justify-content: flex-end;
height: 100%;
min-width: 0;
position: relative;
z-index: 2;
}}
.l10-bar-val {{
font-size: 0.62rem;
font-weight: 700;
color: {TEXT_PRIMARY};
margin-bottom: 2px;
line-height: 1;
}}
.l10-bar {{
width: 100%;
border-radius: 4px 4px 0 0;
min-height: 4px;
}}
.l10-line-dash {{
position: absolute;
left: 0;
right: 0;
border-top: 1.5px dashed {ACCENT_AMBER};
z-index: 3;
pointer-events: none;
}}
.l10-line-tag {{
position: absolute;
right: 2px;
top: -14px;
font-size: 0.60rem;
font-weight: 700;
color: {ACCENT_AMBER};
background: rgba(11, 15, 20, 0.85);
padding: 0 4px;
border-radius: 3px;
}}
.spark-wrap {{
display: flex;
align-items: center;
justify-content: space-between;
gap: 10px;
margin-top: 8px;
padding-top: 7px;
border-top: 1px solid {BORDER_COLOR};
}}
.trend-pill {{
font-size: 0.64rem;
font-weight: 800;
padding: 2px 7px;
border-radius: 999px;
white-space: nowrap;
}}
.dotbar-wrap {{
background: {BG_ELEVATED};
border: 1px solid {BORDER_COLOR};
border-radius: 10px;
padding: 8px 10px 10px 10px;
margin: 8px 0 10px 0;
}}
.dotbar-track {{
position: relative;
height: 28px;
margin: 6px 8px 4px 8px;
}}
.dotbar-rail {{
position: absolute;
left: 0;
right: 0;
top: 13px;
height: 2px;
background: #2c3a4c;
border-radius: 2px;
}}
.dotbar-fair {{
position: absolute;
top: 1px;
bottom: 1px;
width: 2px;
background: {ACCENT_LIME};
transform: translateX(-50%);
}}
.dotbar-dot {{
position: absolute;
top: 9px;
width: 10px;
height: 10px;
border-radius: 999px;
transform: translateX(-50%);
border: 1.5px solid {BG_CARD};
}}
.dotbar-legend {{
display: flex;
flex-wrap: wrap;
gap: 6px;
margin-top: 4px;
font-size: 0.64rem;
color: {TEXT_MUTED};
}}
.dotbar-chip {{
background: {BG_CARD};
border: 1px solid {BORDER_COLOR};
border-radius: 6px;
padding: 1px 5px;
color: {TEXT_PRIMARY};
}}
.k-chip-row {{
display: flex;
flex-wrap: wrap;
gap: 6px;
margin-top: 5px;
}}
.k-chip-yes {{
display: inline-block;
padding: 2px 9px;
border-radius: 999px;
font-size: 0.72rem;
font-weight: 800;
color: {ACCENT_LIME};
background: rgba(16, 185, 129, 0.12);
border: 1px solid rgba(16, 185, 129, 0.55);
}}
.k-chip-no {{
display: inline-block;
padding: 2px 9px;
border-radius: 999px;
font-size: 0.72rem;
font-weight: 800;
color: {ACCENT_RED};
background: rgba(248, 113, 113, 0.12);
border: 1px solid rgba(248, 113, 113, 0.50);
}}
.steep-badge {{display:inline-block;margin-left:6px;padding:1px 6px;border-radius:6px;font-size:0.64rem;font-weight:700;color:{ACCENT_AMBER};background:rgba(245,158,11,0.16);border:1px solid rgba(245,158,11,0.55);vertical-align:middle;}}
.role-badge {{display:inline-block;margin-left:6px;padding:1px 7px;border-radius:999px;font-size:0.64rem;font-weight:700;color:#cbd5e1;background:rgba(100,116,139,0.22);border:1px solid rgba(148,163,184,0.35);vertical-align:middle;}}
/* Feed badge pill */
.feed-pill {{
display: inline-block;
font-size: 0.72rem;
font-weight: 700;
padding: 0.2rem 0.55rem;
border-radius: 999px;
background: rgba(16, 185, 129, 0.14);
border: 1px solid rgba(16, 185, 129, 0.42);
color: {ACCENT_LIME};
}}
.feed-pill-warn {{
display: inline-block;
font-size: 0.72rem;
font-weight: 700;
padding: 0.2rem 0.55rem;
border-radius: 999px;
background: rgba(245, 158, 11, 0.12);
border: 1px solid rgba(245, 158, 11, 0.4);
color: #fbbf24;
}}
/* Expanders */
div[data-testid="stExpander"] {{
background-color: {BG_CARD};
border: 1px solid {BORDER_COLOR};
border-radius: 10px;
margin-bottom: 0.45rem;
}}
div[data-testid="stExpander"] summary {{
font-size: 0.84rem;
font-weight: 600;
color: #e2e8f0;
}}
/* Inputs */
input, textarea, select {{
background-color: {BG_CARD} !important;
color: {TEXT_PRIMARY} !important;
border-color: {BORDER_COLOR} !important;
}}
div[data-testid="stTextInput"] input {{
border-radius: 10px !important;
background-color: {BG_CARD} !important;
border: 1px solid {BORDER_COLOR} !important;
color: {TEXT_PRIMARY} !important;
}}
</style>""",
        unsafe_allow_html=True,
    )


def pills_selector(
    label: str,
    options: List[str],
    default: str,
    key: str,
) -> str:
    """Horizontal pill bar using native st.pills when available, safe fallback otherwise."""
    if not options:
        return default
    if default not in options:
        default = options[0]
    if hasattr(st, "pills"):
        val = st.pills(
            label,
            options=options,
            default=default,
            selection_mode="single",
            label_visibility="collapsed",
            key=key,
        )
        return val if val in options else default
    idx = options.index(default) if default in options else 0
    return st.radio(
        label,
        options=options,
        index=idx,
        horizontal=True,
        label_visibility="collapsed",
        key=key,
    )


# =============================================================================
# MATH HELPERS (PURE PYTHON STDLIB)
# =============================================================================

def american_to_implied(odds: Optional[float]) -> Optional[float]:
    if odds is None or odds == 0:
        return None
    if odds > 0:
        return 100.0 / (odds + 100.0)
    return (-odds) / ((-odds) + 100.0)


def american_to_decimal(odds: Optional[float]) -> Optional[float]:
    if odds is None or odds == 0:
        return None
    if odds > 0:
        return 1.0 + (odds / 100.0)
    return 1.0 + (100.0 / (-odds))


def prob_to_american(prob: Optional[float]) -> str:
    if prob is None or prob <= 0.0 or prob >= 1.0:
        return "—"
    if prob >= 0.5:
        val = -round((prob / (1.0 - prob)) * 100)
        return f"{val}"
    val = round(((1.0 - prob) / prob) * 100)
    return f"+{val}"


def run_prop_simulation(
    player: str,
    stat_label: str,
    sport: str,
    mean: float,
    sd: float,
    line: float,
    is_skewed: bool = False,
    n_sims: int = 10000,
) -> Dict[str, Any]:
    """Run a deterministic 10,000-game player prop simulation using the right curve shape.

    - Discrete count (Poisson / Negative Binomial) for low-count stats (Threes, Blocks, Steals, TDs, Receptions, low Assists/Rebounds).
    - Right-skewed lognormal for explosive yardage stats (Rush Yds, Rec Yds, or flagged skewed presets).
    - Symmetric normal (floored at 0) for higher-count volume stats (Points, PRA, Pass Yds, Pass Att, Carries).
    """
    m = max(0.05, float(mean))
    s = max(0.1, float(sd))
    seed_raw = f"{sport}|{normalize_name(player)}|{stat_label}|{m:.2f}|{s:.2f}|{is_skewed}"
    seed_int = int(hashlib.md5(seed_raw.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed_int)

    # Explicit v3.0 stat-specific distribution mapping
    discrete_stats = {"Threes", "Blocks", "Steals", "TDs", "Receptions", "Rebounds", "Assists"}
    normal_explicit = {"Points", "Pass Yds", "Pass Att", "Carries", "PRA"}
    use_discrete = (stat_label in discrete_stats) and not (stat_label in ("Rebounds", "Assists") and m > 12.0)
    use_lognormal = (not use_discrete) and (stat_label not in normal_explicit) and (is_skewed or stat_label in ("Rush Yds", "Rec Yds"))

    if use_discrete:
        var = s * s
        if var > m * 1.08:
            # Overdispersed discrete counts (Negative Binomial keeps exact integers)
            r_param = (m * m) / max(1e-6, var - m)
            p_param = r_param / (r_param + m)
            samples = rng.negative_binomial(n=max(0.25, r_param), p=min(0.999, max(0.001, p_param)), size=n_sims).astype(float)
            dist_kind = "negbin"
            dist_label = "Whole-number count curve (Negative Binomial)"
        else:
            samples = rng.poisson(lam=m, size=n_sims).astype(float)
            dist_kind = "poisson"
            dist_label = "Whole-number count curve (Poisson)"
    elif use_lognormal:
        sigma2 = math.log(1.0 + (s * s) / (m * m))
        sigma = math.sqrt(sigma2)
        mu = math.log(m) - 0.5 * sigma2
        samples = rng.lognormal(mean=mu, sigma=sigma, size=n_sims)
        dist_kind = "lognormal"
        dist_label = "Right-skewed curve (big games pull average up)"
    else:
        samples = np.clip(rng.normal(loc=m, scale=s, size=n_sims), 0.0, None)
        dist_kind = "normal"
        dist_label = "Symmetric bell curve (floored at 0)"

    over_pct = float(np.mean(samples > line)) if line >= 0 else 0.5
    under_pct = float(np.mean(samples < line)) if line >= 0 else 0.5
    push_pct = max(0.0, 1.0 - over_pct - under_pct)
    # No-push win probability for fair-odds display on whole-number lines
    denom = max(1e-6, over_pct + under_pct)
    nopush_over = over_pct / denom
    nopush_under = under_pct / denom

    median_v = float(np.median(samples))
    mean_sim = float(np.mean(samples))
    p10 = float(np.percentile(samples, 10))
    p90 = float(np.percentile(samples, 90))

    return {
        "samples": samples,
        "n_sims": int(n_sims),
        "dist_kind": dist_kind,
        "dist_label": dist_label,
        "over_pct": over_pct,
        "under_pct": under_pct,
        "push_pct": push_pct,
        "nopush_over": nopush_over,
        "nopush_under": nopush_under,
        "median": median_v,
        "mean_sim": mean_sim,
        "p10": p10,
        "p90": p90,
        "fair_over_odds": prob_to_american(nopush_over),
        "fair_under_odds": prob_to_american(nopush_under),
        "fair_line": median_v,
    }


def render_sim_range_chart_html(
    sim_res: Dict[str, Any],
    prop_line: float,
    last10_vals: Optional[List[float]] = None,
) -> str:
    """Build a lightweight HTML/CSS 10,000-run distribution chart with posted-line highlight & L10 dots."""
    samples = sim_res["samples"]
    is_discrete = sim_res["dist_kind"] in ("poisson", "negbin")
    hi_cap = max(float(np.percentile(samples, 98)), prop_line + 1.0)

    bars_html: List[str] = []
    if is_discrete:
        max_k = int(min(18, max(math.ceil(hi_cap), math.ceil(prop_line) + 2)))
        counts = [int(np.sum(samples == k)) for k in range(max_k)]
        # Fold tail into final bin
        tail_cnt = int(np.sum(samples >= max_k))
        counts.append(tail_cnt)
        mx = max(1, max(counts))
        labels = [str(k) for k in range(max_k)] + [f"{max_k}+"]
        for k, cnt in enumerate(counts):
            pct_h = max(3, int(round((cnt / mx) * 100)))
            is_over = (k > prop_line)
            cls = "sim-bar sim-bar-over" if is_over else "sim-bar sim-bar-under"
            # Mark the exact bucket bordering the posted line
            if k == int(math.ceil(prop_line)) and prop_line > 0:
                cls += " sim-bar-line"
            tip = f"{labels[k]}: {cnt/sim_res['n_sims']*100:.1f}%"
            bars_html.append(f'<div class="sim-bin" title="{html.escape(tip)}"><div class="{cls}" style="height:{pct_h}%;"></div></div>')
        x_left = "0"
        x_mid = f"Line {prop_line:g} (amber)"
        x_right = labels[-1]
    else:
        lo_v = max(0.0, float(np.percentile(samples, 1)))
        hi_v = max(lo_v + 1.0, hi_cap)
        n_bins = 16
        hist, edges = np.histogram(samples, bins=n_bins, range=(lo_v, hi_v))
        mx = max(1, int(hist.max()))
        for idx, cnt in enumerate(hist):
            mid = 0.5 * (float(edges[idx]) + float(edges[idx + 1]))
            pct_h = max(3, int(round((int(cnt) / mx) * 100)))
            cls = "sim-bar sim-bar-over" if mid >= prop_line else "sim-bar sim-bar-under"
            if float(edges[idx]) <= prop_line < float(edges[idx + 1]):
                cls += " sim-bar-line"
            tip = f"{edges[idx]:.0f}–{edges[idx+1]:.0f}: {int(cnt)/sim_res['n_sims']*100:.1f}%"
            bars_html.append(f'<div class="sim-bin" title="{html.escape(tip)}"><div class="{cls}" style="height:{pct_h}%;"></div></div>')
        x_left = f"{lo_v:.0f}"
        x_mid = f"Line {prop_line:g} (amber)"
        x_right = f"{hi_v:.0f}"

    dots_html = ""
    if last10_vals:
        chip_parts = ['<span style="font-size:0.68rem;color:#94a3b8;margin-right:2px;">Last 10:</span>']
        for v in last10_vals[:10]:
            d_cls = "l10-dot l10-over" if float(v) > prop_line else "l10-dot l10-under"
            chip_parts.append(f'<span class="{d_cls}">{float(v):g}</span>')
        dots_html = f'<div class="l10-dots">{"".join(chip_parts)}</div>'

    return (
        f'<div class="sim-wrap">'
        f'<div style="display:flex;justify-content:space-between;font-size:0.72rem;color:{TEXT_MUTED};margin-bottom:2px;">'
        f'<span>10,000-Game Range · {html.escape(sim_res["dist_label"])}</span>'
        f'<span><span style="color:{ACCENT_LIME};">■</span> Over &nbsp; <span style="color:#64748b;">■</span> Under</span>'
        f'</div>'
        f'<div class="sim-bars">{"".join(bars_html)}</div>'
        f'<div class="sim-x"><span>{html.escape(x_left)}</span><span style="color:{ACCENT_AMBER};font-weight:700;">{html.escape(x_mid)}</span><span>{html.escape(x_right)}</span></div>'
        f'{dots_html}'
        f'</div>'
    )

def _short_book_label(name: str) -> str:
    low = str(name or "").strip().lower()
    mapping = {
        "pinnacle": "Pin",
        "draftkings": "DK",
        "fanduel": "FD",
        "betmgm": "MGM",
        "caesars": "CZR",
        "williamhill_us": "CZR",
        "espnbet": "ESPN",
        "betrivers": "BR",
        "fanatics": "FAN",
        "kalshi": "Kal",
        "sportsgameodds": "SGO",
    }
    for k, v in mapping.items():
        if k in low:
            return v
    return str(name)[:4]


def render_edge_meter_html(true_low: float, hurdle_p: float) -> str:
    """Compact horizontal Edge Meter comparing Low-End True % against the vertical amber Hurdle % tick."""
    lo_bound = max(0.0, min(hurdle_p, true_low) - 0.12)
    hi_bound = min(1.0, max(hurdle_p, true_low) + 0.12)
    span = max(0.10, hi_bound - lo_bound)
    hurdle_x = max(2.0, min(98.0, ((hurdle_p - lo_bound) / span) * 100.0))
    marker_x = max(2.0, min(98.0, ((true_low - lo_bound) / span) * 100.0))
    diff_pp = (true_low - hurdle_p) * 100.0
    beats = diff_pp >= 0.0
    fill_left = min(hurdle_x, marker_x)
    fill_w = max(1.0, abs(marker_x - hurdle_x))
    fill_col = ACCENT_LIME if beats else ACCENT_RED
    status_txt = (
        f"Beats hurdle by {diff_pp:+.1f} pp"
        if beats
        else f"Short of hurdle by {abs(diff_pp):.1f} pp"
    )
    return (
        f'<div class="edge-meter-wrap">'
        f'<div class="edge-meter-head">'
        f'<span>Low-End True: <strong style="color:{TEXT_PRIMARY};">{true_low*100:.1f}%</strong></span>'
        f'<span style="color:{ACCENT_AMBER};">Hurdle: {hurdle_p*100:.1f}%</span>'
        f'<span style="color:{fill_col};font-weight:700;">{html.escape(status_txt)}</span>'
        f'</div>'
        f'<div class="edge-track">'
        f'<div class="edge-fill" style="left:{fill_left:.1f}%;width:{fill_w:.1f}%;background:{fill_col};opacity:0.45;"></div>'
        f'<div class="edge-hurdle" style="left:{hurdle_x:.1f}%;"></div>'
        f'<div class="edge-marker" style="left:{marker_x:.1f}%;background:{fill_col};"></div>'
        f'</div>'
        f'</div>'
    )


def render_l10_bars_and_sparkline_html(
    l10_vals: List[float],
    prop_line: float,
    vol_vals: Optional[List[float]] = None,
    vol_label: str = "Minutes",
) -> str:
    """Outlier-style Last 10 vertical bars + Propfinder-style glowing emerald SVG usage sparkline."""
    if not l10_vals:
        return ""
    vals = [float(v) for v in l10_vals[:10]]
    # Oldest -> newest left-to-right for natural chart reading
    vals_chron = list(reversed(vals))
    n = len(vals_chron)
    if n == 0:
        return ""

    max_v = max(max(vals_chron), prop_line if prop_line > 0 else 1.0, 1.0)
    scale_max = max_v * 1.15
    hits = sum(1 for v in vals_chron if v > prop_line)
    unders = sum(1 for v in vals_chron if v < prop_line)
    avg_v = sum(vals_chron) / n

    bars_html: List[str] = []
    for v in vals_chron:
        pct_h = max(4, int(round((max(0.0, v) / scale_max) * 84)))
        col = ACCENT_LIME if v > prop_line else "#334155"
        bars_html.append(
            f'<div class="l10-bar-col">'
            f'<div class="l10-bar-val">{v:g}</div>'
            f'<div class="l10-bar" style="height:{pct_h}%;background:{col};"></div>'
            f'</div>'
        )

    line_html = ""
    if prop_line > 0:
        line_bottom_pct = max(4.0, min(92.0, (prop_line / scale_max) * 84.0))
        line_html = (
            f'<div class="l10-line-dash" style="bottom:{line_bottom_pct:.1f}%;">'
            f'<span class="l10-line-tag">Line {prop_line:g}</span>'
            f'</div>'
        )

    # Sparkline series: real Minutes (NBA) if provided, else stat trend
    spark_series = [float(x) for x in (vol_vals[:10] if vol_vals else vals)]
    spark_chron = list(reversed(spark_series))
    spark_html = ""
    if len(spark_chron) >= 3:
        s_min = min(spark_chron)
        s_max = max(spark_chron)
        s_span = max(0.5, s_max - s_min)
        w, h = 150, 26
        pts = []
        for idx, sv in enumerate(spark_chron):
            x = 4.0 + (idx / max(1, len(spark_chron) - 1)) * (w - 8.0)
            y = (h - 4.0) - ((sv - s_min) / s_span) * (h - 8.0)
            pts.append(f"{x:.1f},{y:.1f}")
        last_pt = pts[-1].split(",")
        poly = " ".join(pts)

        # Recent 3-game avg vs earlier games avg
        recent3 = spark_chron[-3:]
        earlier = spark_chron[:-3] if len(spark_chron) > 3 else spark_chron
        r3_avg = sum(recent3) / len(recent3)
        ea_avg = sum(earlier) / len(earlier)
        pct_chg = ((r3_avg - ea_avg) / max(0.5, abs(ea_avg))) * 100.0
        if pct_chg >= 6.0:
            trend_lbl, t_col, t_bg = "Rising", ACCENT_LIME, "rgba(16,185,129,0.16)"
        elif pct_chg <= -6.0:
            trend_lbl, t_col, t_bg = "Dipping", ACCENT_RED, "rgba(248,113,113,0.16)"
        else:
            trend_lbl, t_col, t_bg = "Steady", "#cbd5e1", "rgba(100,116,139,0.20)"

        spark_html = (
            f'<div class="spark-wrap">'
            f'<div style="font-size:0.68rem;color:{TEXT_MUTED};white-space:nowrap;">'
            f'{html.escape(vol_label)} trend<br><strong style="color:{TEXT_PRIMARY};">{r3_avg:.1f}</strong> <span style="font-size:0.62rem;">(L3)</span>'
            f'</div>'
            f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="overflow:visible;flex-shrink:0;">'
            f'<polyline fill="none" stroke="{ACCENT_LIME}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" points="{poly}" />'
            f'<circle cx="{last_pt[0]}" cy="{last_pt[1]}" r="3" fill="{ACCENT_LIME}" />'
            f'</svg>'
            f'<span class="trend-pill" style="color:{t_col};background:{t_bg};border:1px solid {t_col};">{trend_lbl}</span>'
            f'</div>'
        )

    return (
        f'<div class="l10-chart-wrap">'
        f'<div class="l10-chart-head">'
        f'<span>Last {n} Games (oldest → newest)</span>'
        f'<span><strong style="color:{ACCENT_LIME};">{hits} Over</strong> / {unders} Under · Avg <strong style="color:{TEXT_PRIMARY};">{avg_v:.1f}</strong></span>'
        f'</div>'
        f'<div class="l10-bars-box">{line_html}{"".join(bars_html)}</div>'
        f'{spark_html}'
        f'</div>'
    )


def render_book_spread_dotbar_html(
    sources: List[Dict[str, Any]],
    fair_prob_over: float,
    agreement: str = "High agreement",
    kalshi_over_cents: Optional[float] = None,
) -> str:
    """PropsEdge-style horizontal probability dot-bar for real loaded books relative to vertical emerald Fair % line."""
    pts: List[Tuple[str, float, str]] = []
    for s in sources or []:
        oc = s.get("over_chance")
        if oc is None:
            continue
        lbl = _short_book_label(s.get("source", ""))
        col = "#38bdf8" if "pin" in lbl.lower() else "#cbd5e1"
        pts.append((lbl, float(oc) * 100.0, col))
    if kalshi_over_cents is not None and 1 <= float(kalshi_over_cents) <= 99:
        pts.append(("Kal", float(kalshi_over_cents), ACCENT_AMBER))

    if not pts:
        return ""
    fair_pct = float(fair_prob_over) * 100.0
    all_p = [p[1] for p in pts] + [fair_pct]
    lo_p = max(1.0, min(all_p) - 4.0)
    hi_p = min(99.0, max(all_p) + 4.0)
    span = max(8.0, hi_p - lo_p)

    fair_x = max(2.0, min(98.0, ((fair_pct - lo_p) / span) * 100.0))
    dots_html: List[str] = []
    chips_html: List[str] = []
    for lbl, pv, col in pts:
        dx = max(2.0, min(98.0, ((pv - lo_p) / span) * 100.0))
        tip = f"{lbl}: {pv:.1f}% Over"
        dots_html.append(f'<div class="dotbar-dot" style="left:{dx:.1f}%;background:{col};" title="{html.escape(tip)}"></div>')
        chips_html.append(f'<span class="dotbar-chip"><span style="color:{col};">●</span> {html.escape(lbl)} {pv:.1f}%</span>')

    ag_col = ACCENT_LIME if agreement == "High agreement" else (ACCENT_AMBER if "Wide gap" in agreement else "#cbd5e1")
    return (
        f'<div class="dotbar-wrap">'
        f'<div style="display:flex;justify-content:space-between;font-size:0.70rem;color:{TEXT_MUTED};">'
        f'<span>Book Over % spread vs. <strong style="color:{ACCENT_LIME};">Fair {fair_pct:.1f}%</strong></span>'
        f'<span style="color:{ag_col};font-weight:700;">{html.escape(agreement)}</span>'
        f'</div>'
        f'<div class="dotbar-track">'
        f'<div class="dotbar-rail"></div>'
        f'<div class="dotbar-fair" style="left:{fair_x:.1f}%;"></div>'
        f'{"".join(dots_html)}'
        f'</div>'
        f'<div style="display:flex;justify-content:space-between;font-size:0.62rem;color:{TEXT_MUTED};">'
        f'<span>{lo_p:.0f}%</span><span>{hi_p:.0f}%</span>'
        f'</div>'
        f'<div class="dotbar-legend">{"".join(chips_html)}</div>'
        f'</div>'
    )

def fmt_american(odds: Optional[float]) -> str:
    if odds is None:
        return "—"
    oi = int(round(odds))
    return f"+{oi}" if oi > 0 else f"{oi}"


def power_devig(p1_raw: float, p2_raw: float) -> Tuple[float, float]:
    """Vig-free two-way probabilities using the Power method (p1^k + p2^k = 1)."""
    if p1_raw <= 0 or p2_raw <= 0:
        return 0.5, 0.5
    total = p1_raw + p2_raw
    if abs(total - 1.0) < 1e-6:
        return p1_raw, p2_raw
    # Bisection for k in [0.1, 10.0]
    lo, hi = 0.05, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        val = (p1_raw ** mid) + (p2_raw ** mid)
        if val > 1.0:
            lo = mid
        else:
            hi = mid
    k = (lo + hi) / 2.0
    f1 = p1_raw ** k
    f2 = p2_raw ** k
    s = f1 + f2
    if s <= 0:
        return p1_raw / total, p2_raw / total
    return f1 / s, f2 / s


def kalshi_taker_fee(p: float) -> float:
    """Kalshi taker fee formula: 0.07 * p * (1 - p)."""
    p = max(0.0, min(1.0, p))
    return 0.07 * p * (1.0 - p)


def kalshi_breakeven(cents: float) -> float:
    """Effective break-even probability on Kalshi including taker fee."""
    p = max(0.01, min(0.99, cents / 100.0))
    return min(0.995, p + kalshi_taker_fee(p))


def kalshi_threshold_int(line: float) -> int:
    """Convert sportsbook half-point line (e.g. 1.5, 34.5) or whole number (2.0) to exact Kalshi integer N.

    Over 0.5 -> 1+, Over 1.5 -> 2+, Over 34.5 -> 35+, 2.0 -> 2+ (never 1.5+ or 2.0+).
    """
    val = float(line)
    if abs((val % 1.0) - 0.5) < 0.05:
        return int(math.ceil(val))
    return int(round(val))


def format_kalshi_line_plus(line: float) -> str:
    """Return clean whole-number Kalshi threshold string like '35+', '2+', '1+'."""
    return f"{kalshi_threshold_int(line)}+"


def format_kalshi_contract(side: str, line: float, stat_label: str = "") -> str:
    """Format side + threshold in Kalshi native style: 'Yes · 35+ Points' or 'No · 2+ Assists'."""
    yn = "Yes" if str(side).strip().lower() in ("over", "yes") else "No"
    plus = format_kalshi_line_plus(line)
    return f"{yn} · {plus} {stat_label}".strip()

def calc_ev_pct(true_prob: Optional[float], breakeven_prob: Optional[float]) -> Optional[float]:
    """Expected return % on stake: (true_prob / breakeven_prob - 1) * 100."""
    if true_prob is None or breakeven_prob is None or breakeven_prob <= 0:
        return None
    return ((true_prob / breakeven_prob) - 1.0) * 100.0


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def exp_decay_mean(vals: List[float], decay: float = 0.88) -> float:
    """Single clean exponential decay average (newest first in `vals`, zero double-counting)."""
    if not vals:
        return 0.0
    weights = [decay ** i for i in range(len(vals))]
    return sum(float(v) * w for v, w in zip(vals, weights)) / max(1e-9, sum(weights))


def spread_scaled_blowout_cut(spread_abs: float) -> Tuple[float, float]:
    """Return (estimated blowout probability, expected minutes cut) scaled smoothly from pre-game spread.

    Avoids flat -3 min step jumps; reminder shown in UI not to double-count sharp lines.
    """
    s = max(0.0, float(spread_abs))
    # Smooth logistic blowout probability (~5% at pick'em, ~18% at 7.5, ~34% at 12, ~50% at 15.5)
    p_blowout = 1.0 / (1.0 + math.exp(-(s - 15.5) / 4.2))
    # Expected minutes cut assuming ~6 min star benching when a blowout happens
    min_cut = round(p_blowout * 6.0, 2)
    return p_blowout, min_cut


def lognormal_params(mean: float, sd: float) -> Tuple[float, float]:
    """Convert arithmetic (mean, sd) into lognormal (mu, sigma)."""
    if mean <= 0 or sd <= 0:
        return 0.0, 0.0
    v = (sd / mean) ** 2
    sigma = math.sqrt(math.log(1.0 + v))
    mu = math.log(mean) - 0.5 * sigma * sigma
    return mu, sigma


def prob_over_line(mean: float, sd: float, line: float, skewed: bool = False) -> float:
    if sd <= 0:
        return 1.0 if mean > line else 0.0
    if skewed and mean > 0:
        if line <= 0:
            return 0.995
        mu, sigma = lognormal_params(mean, sd)
        if sigma <= 0:
            return 1.0 if mean > line else 0.0
        z = (math.log(line) - mu) / sigma
        return max(0.005, min(0.995, 1.0 - norm_cdf(z)))
    z = (line - mean) / sd
    return max(0.005, min(0.995, 1.0 - norm_cdf(z)))


def lognormal_median(mean: float, sd: float) -> float:
    if mean <= 0 or sd <= 0:
        return max(0.0, mean)
    mu, _ = lognormal_params(mean, sd)
    return math.exp(mu)


def calc_clv_pct(entry_odds: Optional[float], close_odds: Optional[float]) -> Optional[float]:
    """Simple Closing Line Value % comparing entry implied vs closing implied."""
    pe = american_to_implied(entry_odds)
    pc = american_to_implied(close_odds)
    if pe is None or pc is None or pe <= 0:
        return None
    return ((pc - pe) / pe) * 100.0


def normalize_name(name: str) -> str:
    """Clean player name for matching across APIs."""
    s = re.sub(r"[^a-z0-9 ]", "", (name or "").lower())
    for suffix in (" jr", " sr", " iii", " ii", " iv", " v"):
        if s.endswith(suffix):
            s = s[: -len(suffix)]
    return " ".join(s.split())


def short_team(team_name: str) -> str:
    if not team_name:
        return "—"
    if team_name in TEAM_ABBR:
        return TEAM_ABBR[team_name]
    parts = team_name.strip().split()
    return parts[-1][:3].upper() if parts else team_name[:3].upper()


def now_pacific_str() -> str:
    """Return current local Pacific time formatted like 'Dec 29, 3:46 PM PT'."""
    utc_now = dt.datetime.now(dt.timezone.utc)
    if ZoneInfo is not None:
        try:
            pt = utc_now.astimezone(ZoneInfo("America/Los_Angeles"))
            return pt.strftime("%b %d, %I:%M %p").replace(" 0", " ") + " PT"
        except Exception:
            pass
    # Fallback fixed UTC-8 (PST)
    pt = utc_now - dt.timedelta(hours=8)
    return pt.strftime("%b %d, %I:%M %p").replace(" 0", " ") + " PT"


def to_pacific_date_iso(iso_ts: str) -> str:
    """Convert an ISO UTC timestamp (from ESPN/Odds API) to Pacific Time YYYY-MM-DD."""
    if not iso_ts:
        return ""
    try:
        parsed = dt.datetime.fromisoformat(str(iso_ts).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        if ZoneInfo is not None:
            try:
                return parsed.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
            except Exception:
                pass
        return (parsed - dt.timedelta(hours=8)).date().isoformat()
    except Exception:
        return str(iso_ts)[:10]


def today_pacific_iso() -> str:
    """Return today's local date in Pacific Time (America/Los_Angeles) as YYYY-MM-DD."""
    utc_now = dt.datetime.now(dt.timezone.utc)
    if ZoneInfo is not None:
        try:
            return utc_now.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
        except Exception:
            pass
    return (utc_now - dt.timedelta(hours=8)).date().isoformat()


def normalize_grade_name(name: str) -> str:
    """Normalize player names for grading by stripping suffixes (Jr/Sr/II/III/IV), periods, and apostrophes."""
    s = str(name or "").lower()
    s = s.replace("'", "").replace("\u2019", "").replace(".", "")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t not in ("jr", "sr", "ii", "iii", "iv", "v")]
    return " ".join(tokens).strip()


def filter_and_sort_logs_strict(
    entries: List[Dict[str, Any]],
    cutoff_date_iso: str,
    sport: str = "NBA",
) -> List[Dict[str, Any]]:
    """Strictly keep games with game_date < cutoff_date (Pacific Time), drop <8 min NBA exits, and sort oldest-to-newest."""
    kept: List[Dict[str, Any]] = []
    for e in entries or []:
        gd = str(e.get("date", "") or "").strip()[:10]
        if cutoff_date_iso and gd and gd >= cutoff_date_iso:
            continue
        if sport == "NBA" and e.get("min") is not None:
            try:
                if float(e["min"]) < 8.0:
                    continue
            except Exception:
                continue
        kept.append(e)
    kept.sort(key=lambda x: str(x.get("date", "") or ""))
    return kept


def run_future_leak_check(l10_vals: List[float], stat_label: str = "Points", decay: float = 0.88) -> Tuple[bool, float, str]:
    """Verify strict cutoff blocks future games by injecting a fake monster game after the cutoff."""
    if not l10_vals:
        return True, 0.0, "No games loaded to test."
    base_entries: List[Dict[str, Any]] = []
    today_d = dt.date.fromisoformat(today_pacific_iso())
    vals_chron = list(reversed([float(v) for v in l10_vals[:10]]))
    for idx, v in enumerate(vals_chron):
        gd = (today_d - dt.timedelta(days=(len(vals_chron) - idx) + 1)).isoformat()
        base_entries.append({"date": gd, "stat": v, "min": 30.0})
    cutoff = today_d.isoformat()
    monster_val = 12.0 if stat_label == "Threes" else 50.0
    poisoned = list(base_entries) + [{"date": cutoff, "stat": monster_val, "min": 36.0}]

    clean_rows = filter_and_sort_logs_strict(base_entries, cutoff)
    check_rows = filter_and_sort_logs_strict(poisoned, cutoff)
    clean_avg = exp_decay_mean([r["stat"] for r in reversed(clean_rows)], decay)
    check_avg = exp_decay_mean([r["stat"] for r in reversed(check_rows)], decay)
    diff = abs(clean_avg - check_avg)
    passed = diff < 1e-9
    msg = (
        f"PASS ({diff:.4f} change) — Injected fake +{monster_val:g} {stat_label} game on {cutoff} was strictly excluded."
        if passed
        else f"FAIL ({diff:.4f} change) — Future game leaked into projection."
    )
    return passed, diff, msg


def is_spike_shooter(l10_vals: List[float], stat_label: str) -> Tuple[bool, float]:
    """Detect boom-or-bust spike profiles on volatile discrete stats (one game >= 40% of recent total)."""
    if stat_label not in ("Threes", "Blocks", "Steals") or not l10_vals:
        return False, 0.0
    vals = [max(0.0, float(v)) for v in l10_vals[:10]]
    tot = sum(vals)
    if tot <= 0.0 or len(vals) < 3:
        return False, 0.0
    share = max(vals) / tot
    return (share >= 0.40), share


def grade_single_pick(
    side: str,
    line_raw: Any,
    platform: str,
    actual_val: Optional[float],
    game_status: str,
    player_minutes: Optional[float],
) -> Tuple[str, str]:
    """Grade one prop strictly: FINAL/FINAL/OT only, DNP/Void on missing or 0 min, Kalshi < N / >= N."""
    st_up = str(game_status or "").upper()
    if "FINAL" not in st_up:
        return "Pending", f"Game not final ({game_status or 'Scheduled'})"
    if actual_val is None or (player_minutes is not None and float(player_minutes) <= 0.0):
        return "DNP/Void", "Missing box score or 0 minutes"

    val = float(actual_val)
    line_s = str(line_raw or "").strip()
    is_kalshi = (str(platform or "").strip().lower() == "kalshi") or line_s.endswith("+")
    side_low = str(side or "").strip().lower()

    if is_kalshi:
        m_num = re.search(r"(\d+(?:\.\d+)?)", line_s)
        if not m_num:
            return "Needs Check", f"Unparsed Kalshi line '{line_s}'"
        n_raw = float(m_num.group(1))
        n_thresh = int(math.ceil(n_raw)) if abs((n_raw % 1.0) - 0.5) < 0.05 else int(round(n_raw))
        if side_low in ("yes", "over"):
            return ("Win" if val >= n_thresh else "Loss"), f"{val:g} vs Yes {n_thresh}+"
        if side_low in ("no", "under"):
            return ("Win" if val < n_thresh else "Loss"), f"{val:g} vs No {n_thresh}+"
        return "Needs Check", f"Unrecognized side '{side}'"

    try:
        line_f = float(line_s.replace("+", ""))
    except Exception:
        return "Needs Check", f"Unparsed line '{line_s}'"
    if abs(val - line_f) < 1e-6:
        return "Push", f"{val:g} == {line_f:g}"
    if side_low in ("over", "yes"):
        return ("Win" if val > line_f else "Loss"), f"{val:g} vs Over {line_f:g}"
    if side_low in ("under", "no"):
        return ("Win" if val < line_f else "Loss"), f"{val:g} vs Under {line_f:g}"
    return "Needs Check", f"Unrecognized side '{side}'"


def parse_snapshot_line(line_txt: str) -> Optional[Dict[str, Any]]:
    """Parse a Copy Pre-Game Snapshot line into a pick dict for read-only ESPN grading."""
    parts = [p.strip() for p in str(line_txt or "").split("|")]
    if len(parts) < 5:
        return None
    date_s = parts[0][:10]
    player_part = re.sub(r"\s*\[[^\]]+\]\s*$", "", parts[2]).strip()
    prop_part = parts[3]
    platform_part = parts[4].split()[0] if parts[4] else ""
    m_k = re.match(r"^(Yes|No)\s*[·•-]?\s*(\d+)\+\s*(.+)$", prop_part, flags=re.I)
    m_std = re.match(r"^(Over|Under)\s+(\d+(?:\.\d+)?)\s*(.+)$", prop_part, flags=re.I)
    if m_k:
        side_v, line_v, stat_v = m_k.group(1).title(), f"{m_k.group(2)}+", m_k.group(3).strip()
        platform_part = platform_part or "Kalshi"
    elif m_std:
        side_v, line_v, stat_v = m_std.group(1).title(), m_std.group(2), m_std.group(3).strip()
    else:
        return None
    sport_v = "NFL" if stat_v in ("Pass Yds", "Rush Yds", "Rec Yds", "Receptions", "Pass Att", "Carries", "TDs") else "NBA"
    return {"Date": date_s, "Sport": sport_v, "Player": player_part, "Stat": stat_v, "Side": side_v, "Line": line_v, "Platform": platform_part}


@st.cache_data(ttl=300, show_spinner=False)
def fetch_espn_box_scores_for_date(sport: str, date_iso: str) -> Dict[str, Any]:
    """Fetch read-only ESPN scoreboard + box scores for a Pacific-Time date (YYYY-MM-DD)."""
    es_s, es_l = SPORT_TO_ESPN.get(sport, ("basketball", "nba"))
    yyyymmdd = date_iso.replace("-", "")
    url = f"https://site.api.espn.com/apis/site/v2/sports/{es_s}/{es_l}/scoreboard"
    out_players: Dict[str, Dict[str, Any]] = {}
    try:
        r = requests.get(url, params={"dates": yyyymmdd}, timeout=8)
        if r.status_code != 200:
            return out_players
        events = (r.json() or {}).get("events") or []
    except Exception:
        return out_players

    for ev in events:
        ev_id = str(ev.get("id", "") or "")
        ev_date_pt = to_pacific_date_iso(str(ev.get("date", "") or ""))
        if ev_date_pt and ev_date_pt != date_iso:
            continue
        status_desc = str(((ev.get("status") or {}).get("type") or {}).get("shortDetail", "") or ((ev.get("status") or {}).get("type") or {}).get("description", "") or "")
        if "FINAL" not in status_desc.upper():
            out_players[f"__event_{ev_id}__"] = {"status": status_desc, "date_pt": ev_date_pt}
            continue
        try:
            sr = requests.get(f"https://site.api.espn.com/apis/site/v2/sports/{es_s}/{es_l}/summary", params={"event": ev_id}, timeout=8)
            if sr.status_code != 200:
                continue
            box = (sr.json() or {}).get("boxscore") or {}
            for team_blk in (box.get("players") or []):
                for stat_grp in (team_blk.get("statistics") or []):
                    labels = [str(x).upper() for x in (stat_grp.get("labels") or stat_grp.get("names") or [])]
                    grp_name = str(stat_grp.get("name", "") or "").lower()
                    for ath_row in (stat_grp.get("athletes") or []):
                        ath = ath_row.get("athlete") or {}
                        anorm = normalize_grade_name(str(ath.get("displayName", "") or ""))
                        if not anorm:
                            continue
                        vals = ath_row.get("stats") or []
                        rec = out_players.setdefault(anorm, {"status": status_desc, "date_pt": ev_date_pt, "min": None, "stats": {}})
                        rec["status"] = status_desc
                        if sport == "NBA":
                            rec["min"] = 0.0 if ath_row.get("didNotPlay") else None
                            for lbl, raw_v in zip(labels, vals):
                                sv = str(raw_v or "")
                                if lbl == "MIN":
                                    if ":" in sv:
                                        try:
                                            mm, ss = sv.split(":", 1)
                                            rec["min"] = float(mm) + float(ss) / 60.0
                                        except Exception:
                                            rec["min"] = 0.0
                                    else:
                                        try:
                                            rec["min"] = float(sv)
                                        except Exception:
                                            rec["min"] = 0.0
                                elif lbl == "PTS":
                                    rec["stats"]["Points"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif lbl == "REB":
                                    rec["stats"]["Rebounds"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif lbl == "AST":
                                    rec["stats"]["Assists"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif lbl == "STL":
                                    rec["stats"]["Steals"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif lbl == "BLK":
                                    rec["stats"]["Blocks"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif lbl in ("3PT", "3PM"):
                                    made = sv.split("-", 1)[0]
                                    rec["stats"]["Threes"] = float(made) if made.replace(".", "", 1).isdigit() else 0.0
                            if all(k in rec["stats"] for k in ("Points", "Rebounds", "Assists")):
                                rec["stats"]["PRA"] = rec["stats"]["Points"] + rec["stats"]["Rebounds"] + rec["stats"]["Assists"]
                        else:
                            for lbl, raw_v in zip(labels, vals):
                                sv = str(raw_v or "")
                                if "passing" in grp_name and lbl == "C/ATT" and "/" in sv:
                                    rec["stats"]["Pass Att"] = float(sv.split("/", 1)[1])
                                elif "passing" in grp_name and lbl == "YDS":
                                    rec["stats"]["Pass Yds"] = float(sv) if sv.lstrip("-").replace(".", "", 1).isdigit() else 0.0
                                elif "rushing" in grp_name and lbl == "CAR":
                                    rec["stats"]["Carries"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif "rushing" in grp_name and lbl == "YDS":
                                    rec["stats"]["Rush Yds"] = float(sv) if sv.lstrip("-").replace(".", "", 1).isdigit() else 0.0
                                elif "receiving" in grp_name and lbl == "REC":
                                    rec["stats"]["Receptions"] = float(sv) if sv.replace(".", "", 1).isdigit() else 0.0
                                elif "receiving" in grp_name and lbl == "YDS":
                                    rec["stats"]["Rec Yds"] = float(sv) if sv.lstrip("-").replace(".", "", 1).isdigit() else 0.0
                                elif lbl == "TD":
                                    rec["stats"]["TDs"] = rec["stats"].get("TDs", 0.0) + (float(sv) if sv.replace(".", "", 1).isdigit() else 0.0)
        except Exception:
            continue
    return out_players


def format_matchup_pill(away: str, home: str, commence_iso: str) -> str:
    aw = short_team(away)
    hm = short_team(home)
    time_txt = ""
    if commence_iso:
        try:
            parsed = dt.datetime.fromisoformat(commence_iso.replace("Z", "+00:00"))
            # Show local Pacific time friendly format
            pt = parsed - dt.timedelta(hours=8)
            day_str = pt.strftime("%a")
            hr = pt.strftime("%I:%M %p").lstrip("0")
            time_txt = f" · {day_str} {hr}"
        except Exception:
            pass
    return f"{aw} @ {hm}{time_txt}"


# =============================================================================
# SECRET KEY HELPERS (ROTATING KEYS FOR ODDS API & SPORTSGAMEODDS)
# =============================================================================

def _get_secret(key: str) -> str:
    try:
        val = st.secrets.get(key, "")
        if not val:
            return ""
        s = str(val).strip().strip('"').strip("'").replace("\n", "").replace("\r", "").strip()
        return s
    except Exception:
        return ""


def get_odds_api_keys() -> List[str]:
    keys = []
    for k in ("ODDS_API_KEY_1", "ODDS_API_KEY_2", "ODDS_API_KEY_3", "ODDS_API_KEY"):
        v = _get_secret(k)
        if v and v not in keys:
            keys.append(v)
    return keys


def get_sgo_keys() -> List[str]:
    keys = []
    for k in ("SPORTSGAMEODDS_KEY_1", "SPORTSGAMEODDS_KEY_2", "SPORTSGAMEODDS_KEY"):
        v = _get_secret(k)
        if v and v not in keys:
            keys.append(v)
    return keys


def odds_api_get(url: str, params: Dict[str, Any]) -> Tuple[Optional[Any], str]:
    """Call The Odds API rotating through ODDS_API_KEY_1..3 on 401/429 with clear error details."""
    keys = get_odds_api_keys()
    if not keys:
        return None, "No key configured"
    errors: List[str] = []
    for idx, api_key in enumerate(keys, start=1):
        p = dict(params)
        p["apiKey"] = api_key
        try:
            r = requests.get(url, params=p, timeout=12)
            if r.status_code == 200:
                rem = r.headers.get("x-requests-remaining", "")
                rem_txt = f" · {rem} left" if rem else ""
                return r.json(), f"Loaded (Key {idx}{rem_txt})"
            err_detail = ""
            try:
                body = r.json() if r.headers.get("content-type", "").lower().startswith("application/json") else {}
                ecode = str(body.get("error_code", "") or "").strip()
                msg = str(body.get("message", "") or "").strip()
                if msg and api_key:
                    msg = msg.replace(api_key, "[redacted]")
                if ecode == "OUT_OF_USAGE_CREDITS":
                    err_detail = "monthly quota reached (OUT_OF_USAGE_CREDITS)"
                elif ecode == "INVALID_KEY":
                    err_detail = "invalid key (INVALID_KEY)"
                elif ecode or msg:
                    short_msg = (msg[:80] + "...") if len(msg) > 80 else msg
                    err_detail = f"{ecode}: {short_msg}".strip(": ")
            except Exception:
                err_detail = ""

            if not err_detail:
                if r.status_code == 429:
                    err_detail = "rate/quota limit"
                elif r.status_code == 401:
                    err_detail = "unauthorized / quota reached"
                else:
                    err_detail = f"HTTP {r.status_code}"

            if r.status_code in (401, 429):
                errors.append(f"Key {idx}: HTTP {r.status_code} — {err_detail}")
                continue
            errors.append(f"Key {idx}: HTTP {r.status_code} — {err_detail}")
        except requests.Timeout:
            errors.append(f"Key {idx}: timeout")
        except Exception as exc:
            errors.append(f"Key {idx}: {type(exc).__name__}")
    return None, "Error — " + " · ".join(errors)


def sgo_api_get(url: str, params: Dict[str, Any]) -> Tuple[Optional[Any], str]:
    """Call SportsGameOdds v2 rotating through SPORTSGAMEODDS_KEY_1..2 with sanitized errors."""
    keys = get_sgo_keys()
    if not keys:
        return None, "No key configured"
    errors: List[str] = []
    for idx, api_key in enumerate(keys, start=1):
        p = dict(params)
        headers = {"x-api-key": api_key}
        try:
            r = requests.get(url, params=p, headers=headers, timeout=15)
            if r.status_code == 200:
                return r.json(), f"Loaded (Key {idx})"
            err_msg = ""
            try:
                body = r.json() if r.headers.get("content-type", "").lower().startswith("application/json") else {}
                raw_err = str(body.get("error") or body.get("message") or "").strip()
                if raw_err and api_key:
                    raw_err = raw_err.replace(api_key, "[redacted]")
                err_msg = (raw_err[:80] + "...") if len(raw_err) > 80 else raw_err
            except Exception:
                err_msg = ""
            if r.status_code in (401, 429):
                lbl = err_msg or ("quota limit" if r.status_code == 429 else "unauthorized")
                errors.append(f"Key {idx}: HTTP {r.status_code} — {lbl}")
                continue
            errors.append(f"Key {idx}: HTTP {r.status_code}" + (f" — {err_msg}" if err_msg else ""))
        except requests.Timeout:
            errors.append(f"Key {idx}: timeout")
        except Exception as exc:
            errors.append(f"Key {idx}: {type(exc).__name__}")
    return None, "Error — " + " · ".join(errors)


# =============================================================================
# LIVE DATA PULLERS (CACHED, GRACEFUL FALLBACK, ZERO FAKE NUMBERS)
# =============================================================================

@st.cache_data(ttl=900, show_spinner=False)
def fetch_upcoming_games(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch upcoming matchups, spreads, and totals from The Odds API."""
    odds_sport = SPORT_TO_ODDS_KEY.get(sport, "basketball_nba")
    url = f"https://api.the-odds-api.com/v4/sports/{odds_sport}/odds"
    data, status = odds_api_get(
        url,
        {
            "regions": "us",
            "markets": "spreads,totals",
            "oddsFormat": "american",
        },
    )
    if not isinstance(data, list):
        espn_games = _fetch_espn_scoreboard_games(sport)
        if espn_games:
            return espn_games, f"ESPN schedule backup (Odds API: {status})"
        return [], status

    games: List[Dict[str, Any]] = []
    for ev in data[:16]:
        home = ev.get("home_team", "")
        away = ev.get("away_team", "")
        eid = ev.get("id", "")
        commence = ev.get("commence_time", "")
        spread_home: Optional[float] = None
        total_line: Optional[float] = None

        # Prefer Pinnacle -> DraftKings -> FanDuel -> first book
        books = ev.get("bookmakers", []) or []
        books_sorted = sorted(
            books,
            key=lambda b: SHARP_PRIORITY.index(b.get("key", ""))
            if b.get("key", "") in SHARP_PRIORITY
            else 99,
        )
        for bk in books_sorted:
            for mk in bk.get("markets", []) or []:
                mkey = mk.get("key")
                if mkey == "spreads" and spread_home is None:
                    for out in mk.get("outcomes", []) or []:
                        if out.get("name") == home and out.get("point") is not None:
                            spread_home = float(out["point"])
                elif mkey == "totals" and total_line is None:
                    for out in mk.get("outcomes", []) or []:
                        if out.get("point") is not None:
                            total_line = float(out["point"])
                            break

        games.append(
            {
                "event_id": eid,
                "sport": sport,
                "home": home,
                "away": away,
                "home_abbr": short_team(home),
                "away_abbr": short_team(away),
                "label": f"{away} @ {home}",
                "pill": format_matchup_pill(away, home, commence),
                "commence": commence,
                "spread_home": spread_home,
                "total": total_line,
            }
        )
    if not games:
        espn_games = _fetch_espn_scoreboard_games(sport)
        if espn_games:
            return espn_games, f"ESPN schedule backup (Odds API: {status})"
    return games, status


def _fetch_espn_scoreboard_games(sport: str) -> List[Dict[str, Any]]:
    """Free ESPN scoreboard fallback so upcoming game pills still appear if Odds API hits quota."""
    path_sport, league = SPORT_TO_ESPN.get(sport, ("basketball", "nba"))
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path_sport}/{league}/scoreboard"
    try:
        r = requests.get(url, timeout=8)
        if r.status_code != 200:
            return []
        events = r.json().get("events", []) or []
    except Exception:
        return []
    out: List[Dict[str, Any]] = []
    for ev in events[:16]:
        comps = ev.get("competitions", []) or []
        if not comps:
            continue
        comp = comps[0]
        competitors = comp.get("competitors", []) or []
        home_tm, away_tm = "", ""
        for c in competitors:
            tname = str((c.get("team") or {}).get("displayName", "") or "")
            if c.get("homeAway") == "home":
                home_tm = tname
            elif c.get("homeAway") == "away":
                away_tm = tname
        if not home_tm or not away_tm:
            continue
        commence = str(ev.get("date", "") or "")
        out.append(
            {
                "event_id": f"espn_{ev.get('id', '')}",
                "sport": sport,
                "home": home_tm,
                "away": away_tm,
                "home_abbr": short_team(home_tm),
                "away_abbr": short_team(away_tm),
                "label": f"{away_tm} @ {home_tm}",
                "pill": format_matchup_pill(away_tm, home_tm, commence),
                "commence": commence,
                "spread_home": None,
                "total": None,
            }
        )
    return out


@st.cache_data(ttl=900, show_spinner=False)
def fetch_event_props(sport: str, event_id: str, markets: Tuple[str, ...]) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch player prop markets for one game from The Odds API."""
    if not event_id or not markets or str(event_id).startswith("espn_"):
        return [], "Odds API unavailable for this event"
    odds_sport = SPORT_TO_ODDS_KEY.get(sport, "basketball_nba")
    url = f"https://api.the-odds-api.com/v4/sports/{odds_sport}/events/{event_id}/odds"
    data, status = odds_api_get(
        url,
        {
            "regions": "us,eu",
            "markets": ",".join(markets),
            "oddsFormat": "american",
            "bookmakers": "pinnacle,draftkings,fanduel,betmgm,williamhill_us,caesars,espnbet",
        },
    )
    if not isinstance(data, dict):
        return [], status

    bookmakers = data.get("bookmakers", []) or []
    return bookmakers, status


def _parse_sgo_odds_str(val: Any) -> Optional[float]:
    """Parse SportsGameOdds string/numeric American odds (e.g. '-145', '+115') to float."""
    if val is None:
        return None
    s = str(val).strip().replace("+", "")
    if not s:
        return None
    try:
        num = float(s)
        return num if num != 0 else None
    except Exception:
        return None


def _sgo_stat_to_market(stat_id: str, sport: str) -> Optional[Tuple[str, str]]:
    """Map SportsGameOdds statID -> (odds_api_market_key, display_label)."""
    sid = (stat_id or "").strip().lower()
    if sport == "NBA":
        mapping = {
            "points": ("player_points", "Points"),
            "rebounds": ("player_rebounds", "Rebounds"),
            "assists": ("player_assists", "Assists"),
            "threepointersmade": ("player_threes", "Threes"),
            "three_pointers_made": ("player_threes", "Threes"),
            "3pm": ("player_threes", "Threes"),
            "blocks": ("player_blocks", "Blocks"),
            "steals": ("player_steals", "Steals"),
            "points+rebounds+assists": ("player_points_rebounds_assists", "PRA"),
            "pts+reb+ast": ("player_points_rebounds_assists", "PRA"),
        }
    else:
        mapping = {
            "passing_yards": ("player_pass_yds", "Pass Yds"),
            "passingyards": ("player_pass_yds", "Pass Yds"),
            "rushing_yards": ("player_rush_yds", "Rush Yds"),
            "rushingyards": ("player_rush_yds", "Rush Yds"),
            "receiving_yards": ("player_reception_yds", "Rec Yds"),
            "receivingyards": ("player_reception_yds", "Rec Yds"),
            "receptions": ("player_receptions", "Receptions"),
            "passing_attempts": ("player_pass_attempts", "Pass Att"),
            "passingattempts": ("player_pass_attempts", "Pass Att"),
            "rushing_attempts": ("player_rush_attempts", "Carries"),
            "rushingattempts": ("player_rush_attempts", "Carries"),
            "touchdowns": ("player_anytime_td", "TDs"),
        }
    return mapping.get(sid)


def _sgo_player_display(players_map: Dict[str, Any], entity_id: str) -> str:
    """Resolve readable player name from event.players[entity_id] or clean fallback."""
    pinfo = players_map.get(entity_id) if isinstance(players_map, dict) else None
    if isinstance(pinfo, dict):
        nm = pinfo.get("name") or (f"{pinfo.get('firstName','')} {pinfo.get('lastName','')}".strip())
        if nm:
            return str(nm).strip()
    # Fallback: LEBRON_JAMES_1_NBA -> Lebron James
    cleaned = re.sub(r"_\d+_[A-Z]+$", "", str(entity_id or ""))
    return " ".join(w.capitalize() for w in cleaned.split("_") if w)


@st.cache_data(ttl=900, show_spinner=False)
def fetch_sgo_dfs_lines(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch upcoming NBA/NFL player prop lines & two-way book odds from SportsGameOdds v2."""
    league = "NBA" if sport == "NBA" else "NFL"
    url = "https://api.sportsgameodds.com/v2/events"
    data, status = sgo_api_get(
        url,
        {
            "leagueID": league,
            "oddsAvailable": "true",
            "includeAltLines": "false",
            "limit": "10",
        },
    )
    if not isinstance(data, dict):
        return [], status

    events = data.get("data", []) or []
    rows: List[Dict[str, Any]] = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        eid = str(ev.get("eventID", "") or "")
        teams = ev.get("teams", {}) or {}
        home_info = teams.get("home", {}) or {}
        away_info = teams.get("away", {}) or {}
        home_names = home_info.get("names", {}) or {}
        away_names = away_info.get("names", {}) or {}
        home_abbr = str(home_names.get("short") or home_info.get("teamID") or "").upper()
        away_abbr = str(away_names.get("short") or away_info.get("teamID") or "").upper()
        game_short = f"{away_abbr} @ {home_abbr}" if (away_abbr and home_abbr) else league
        players_map = ev.get("players", {}) or {}
        odds_map = ev.get("odds", {}) or {}

        for oid, odata in odds_map.items():
            if not isinstance(odata, dict):
                continue
            stat_id = str(odata.get("statID", "") or "")
            entity_id = str(odata.get("statEntityID", "") or "")
            period_id = str(odata.get("periodID", "") or "").lower()
            bet_type = str(odata.get("betTypeID", "") or "").lower()
            side_id = str(odata.get("sideID", "") or "").lower()

            # Fallback parse from oddID format: {statID}-{entityID}-{periodID}-{betTypeID}-{sideID}
            if (not stat_id or not entity_id or not side_id) and "-" in str(oid):
                parts = str(oid).split("-")
                if len(parts) >= 5:
                    stat_id = stat_id or parts[0]
                    entity_id = entity_id or parts[1]
                    period_id = period_id or parts[2].lower()
                    bet_type = bet_type or parts[3].lower()
                    side_id = side_id or parts[4].lower()

            # Strictly keep full-game player Over/Under markets
            if period_id not in ("game", ""):
                continue
            if bet_type not in ("ou", ""):
                continue
            if side_id not in ("over", "under"):
                continue
            if entity_id.lower() in ("", "all", "home", "away"):
                continue

            mapped = _sgo_stat_to_market(stat_id, sport)
            if not mapped:
                continue
            mkey, stat_label = mapped

            player_name = _sgo_player_display(players_map, entity_id)
            if not player_name or len(player_name) < 3:
                continue

            by_book = odata.get("byBookmaker", {}) or {}
            pp = by_book.get("prizepicks")
            ud = by_book.get("underdog")
            base_line = odata.get("bookOverUnder")
            base_line_f: Optional[float] = None
            if base_line is not None:
                try:
                    base_line_f = float(base_line)
                except Exception:
                    base_line_f = None

            book_odds: Dict[str, Tuple[Optional[float], Optional[float]]] = {}
            for bkey, bval in by_book.items():
                if not isinstance(bval, dict):
                    continue
                if bval.get("available") is False:
                    continue
                b_odds = _parse_sgo_odds_str(bval.get("odds"))
                b_line: Optional[float] = None
                if bval.get("overUnder") is not None:
                    try:
                        b_line = float(bval.get("overUnder"))
                    except Exception:
                        b_line = None
                if b_line is None:
                    b_line = base_line_f
                if b_odds is not None and b_line is not None:
                    book_odds[str(bkey).lower()] = (b_line, b_odds)

            if base_line_f is None and book_odds:
                base_line_f = next(iter(book_odds.values()))[0]
            if base_line_f is None:
                continue

            rows.append(
                {
                    "event_id": eid,
                    "game_short": game_short,
                    "home_abbr": home_abbr,
                    "away_abbr": away_abbr,
                    "player": player_name,
                    "player_norm": normalize_name(player_name),
                    "stat": stat_id,
                    "market_key": mkey,
                    "stat_label": stat_label,
                    "side": side_id,
                    "line": base_line_f,
                    "has_pp": bool(pp and pp.get("available", True) is not False),
                    "has_ud": bool(ud and ud.get("available", True) is not False),
                    "pp_odds": _parse_sgo_odds_str(pp.get("odds")) if isinstance(pp, dict) else None,
                    "ud_odds": _parse_sgo_odds_str(ud.get("odds")) if isinstance(ud, dict) else None,
                    "book_odds": book_odds,
                }
            )

    return rows, f"{status} · {len(events)} events, {len(rows)} lines"


def _kalshi_ask_to_cents(raw_cents: Any, raw_dollars: Any) -> Optional[float]:
    """Parse Kalshi ask price cleanly into cents (supports int cents or dollar strings)."""
    if raw_cents is not None:
        try:
            v = float(raw_cents)
            if 0 < v < 100:
                return v
        except Exception:
            pass
    if raw_dollars is not None:
        try:
            v = float(raw_dollars)
            if 0 < v < 1:
                return round(v * 100.0, 2)
        except Exception:
            pass
    return None


@st.cache_data(ttl=600, show_spinner=False)
def fetch_kalshi_markets(sport: str) -> Tuple[List[Dict[str, Any]], str]:
    """Fetch single-leg Kalshi player prop markets, dropping KXMVE combos, empty asks, and zero-volume rows."""
    series_list = (
        ["KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT", "KXNBABLK", "KXNBASTL", "KXNBAPRA"]
        if sport == "NBA"
        else ["KXNFLPASSYDS", "KXNFLRUSHYDS", "KXNFLRECYDS", "KXNFLREC", "KXNFLPASSATT", "KXNFLTD"]
    )
    url = "https://api.elections.kalshi.com/trade-api/v2/markets"
    raw_all: List[Dict[str, Any]] = []
    any_ok = False

    # Query player-prop series directly first so open politics/combo rows don't crowd out the 200-row limit
    for stkr in series_list:
        try:
            r = requests.get(
                url,
                params={"status": "open", "series_ticker": stkr, "limit": 200},
                timeout=8,
            )
            if r.status_code == 200:
                any_ok = True
                raw_all.extend(r.json().get("markets", []) or [])
        except Exception:
            continue

    # Fallback general query only if series queries returned nothing
    if not raw_all:
        try:
            r = requests.get(url, params={"status": "open", "limit": 200}, timeout=8)
            if r.status_code == 200:
                any_ok = True
                raw_all.extend(r.json().get("markets", []) or [])
        except Exception:
            if not any_ok:
                return [], "Missing"

    prefix = "KXNBA" if sport == "NBA" else "KXNFL"
    cleaned: List[Dict[str, Any]] = []
    seen_tickers = set()
    for m in raw_all:
        ticker = str(m.get("ticker", "") or "").upper()
        if not ticker or ticker in seen_tickers or "KXMVE" in ticker:
            continue
        title = str(m.get("title", "") or "")
        subtitle = str(m.get("subtitle", "") or m.get("yes_sub_title", "") or "")
        combined = f"{title} {subtitle}".strip()
        if prefix not in ticker and sport not in ticker and sport.lower() not in combined.lower():
            continue
        yes_ask = _kalshi_ask_to_cents(m.get("yes_ask"), m.get("yes_ask_dollars"))
        no_ask = _kalshi_ask_to_cents(m.get("no_ask"), m.get("no_ask_dollars"))
        if yes_ask is None and no_ask is None:
            continue
        volume = m.get("volume")
        if volume is not None:
            try:
                if float(volume) <= 0:
                    continue
            except Exception:
                continue
        floor_strike = None
        if m.get("floor_strike") is not None:
            try:
                floor_strike = float(m["floor_strike"])
            except Exception:
                floor_strike = None
        # Also parse trailing integer from ticker like KXNBA3PT-26DEC03CLECHI-CLEDMITCHELL45-3
        ticker_strike = None
        t_parts = ticker.split("-")
        if len(t_parts) >= 4:
            try:
                ticker_strike = float(t_parts[-1])
            except Exception:
                ticker_strike = None
        # Parse "N+" ONLY when anchored directly before a stat word (avoids dates/IDs/random digits)
        title_plus_num = None
        m_plus = re.search(
            r"\b(\d+(?:\.\d+)?)\s*\+\s*(?:points?|pts|rebounds?|rebs?|assists?|asts?|threes?|3-?pointers?|3pt|blocks?|blks?|steals?|stls?|pra|yards?|yds|receptions?|catches?|attempts?|carries?|tds?|touchdowns?)\b",
            combined,
            flags=re.I,
        )
        if m_plus:
            try:
                title_plus_num = float(m_plus.group(1))
            except Exception:
                title_plus_num = None
        title_over_num = None
        m_ov = re.search(r"(?:over|under|o/u)\s*(\d+(?:\.\d+)?)", combined, flags=re.I)
        if m_ov:
            try:
                title_over_num = float(m_ov.group(1))
            except Exception:
                title_over_num = None
        # Extract player name portion before ":" when Kalshi formats "Player Name: 2+ assists"
        title_player_raw = title.split(":", 1)[0].strip() if ":" in title else ""
        title_player_norm = normalize_name(title_player_raw) if title_player_raw else ""

        seen_tickers.add(ticker)
        cleaned.append(
            {
                "ticker": ticker,
                "event_ticker": str(m.get("event_ticker", "") or "").upper(),
                "series_ticker": str(m.get("series_ticker", "") or ticker.split("-")[0]).upper(),
                "title": combined,
                "title_raw": title,
                "title_norm": normalize_name(combined),
                "title_player_norm": title_player_norm,
                "floor_strike": floor_strike,
                "ticker_strike": ticker_strike,
                "title_plus_num": title_plus_num,
                "title_over_num": title_over_num,
                "strike_type": str(m.get("strike_type", "") or "").lower(),
                "yes_ask": yes_ask,
                "no_ask": no_ask,
                "volume": volume,
            }
        )
    return cleaned, "Ready" if any_ok else "Missing"


def match_kalshi_price(
    kalshi_markets: List[Dict[str, Any]],
    player: str,
    line: float,
    side: str,
    stat_label: str = "",
    sharp_prob: Optional[float] = None,
) -> Optional[float]:
    """Strictly match a sportsbook/DFS line to an exact Kalshi player prop threshold & side.

    Equivalence rules (integer stats):
      - Over X.5  <-> YES (yes_ask) on (X+1)+
      - Under X.5 <-> NO  (no_ask)  on (X+1)+  (NEVER yes_ask for Under)

    Guardrail:
      - Rejects any auto-match whose ask differs from `sharp_prob` by > 20 percentage points
        to prevent bogus triple-digit EV from wrong thresholds or mismatched legs.
    """
    pnorm = normalize_name(player)
    if not pnorm or not kalshi_markets:
        return None
    side_low = side.strip().lower()
    if side_low not in ("over", "under"):
        return None

    is_half = abs((line % 1.0) - 0.5) < 0.05
    plus_target = float(math.ceil(line)) if is_half else float(round(line))
    p_word_re = re.compile(rf"\b{re.escape(pnorm)}\b")

    series_map = {
        "Points": ("kxnbapts",),
        "Rebounds": ("kxnbareb",),
        "Assists": ("kxnbaast",),
        "Threes": ("kxnba3pt",),
        "Blocks": ("kxnbablk",),
        "Steals": ("kxnbastl",),
        "PRA": ("kxnbapra",),
        "Pass Yds": ("kxnflpassyds",),
        "Rush Yds": ("kxnflrushyds",),
        "Rec Yds": ("kxnflrecyds",),
        "Receptions": ("kxnflrec",),
        "Pass Att": ("kxnflpassatt",),
        "Carries": ("kxnflrushyds",),
        "TDs": ("kxnfltd",),
    }
    stat_kw_map = {
        "Points": ("point", "pts"),
        "Rebounds": ("rebound", "reb"),
        "Assists": ("assist", "ast"),
        "Threes": ("three", "3pt", "3 point", "3-point"),
        "Blocks": ("block", "blk"),
        "Steals": ("steal", "stl"),
        "PRA": ("pra", "points rebounds"),
        "Pass Yds": ("pass", "passing"),
        "Rush Yds": ("rush", "rushing"),
        "Rec Yds": ("receiving",),
        "Receptions": ("reception", "catch"),
        "Pass Att": ("pass attempt", "passing attempt"),
        "TDs": ("touchdown", " td "),
    }
    pfx_tuple = series_map.get(stat_label, ())
    kws = stat_kw_map.get(stat_label, ())
    if not pfx_tuple and not kws:
        return None

    for m in kalshi_markets:
        tnorm = m.get("title_norm", "")
        t_player = m.get("title_player_norm", "")
        tkr_low = m.get("ticker", "").lower()

        # 1) Exact stat series prefix OR exact stat keyword check
        stat_ok = False
        if pfx_tuple and any(tkr_low.startswith(px) for px in pfx_tuple):
            stat_ok = True
        elif kws and any(k in tnorm for k in kws):
            stat_ok = True
        if not stat_ok:
            continue

        # 2) Exact normalized player name match (never loose partial last-name matching)
        if t_player:
            if t_player != pnorm:
                continue
        elif not p_word_re.search(tnorm):
            continue

        # 3) Unambiguous numeric threshold check (strict priority order, NO loose substring checks)
        fs = m.get("floor_strike")
        ts = m.get("ticker_strike")
        tp = m.get("title_plus_num")
        to = m.get("title_over_num")

        threshold_ok = False
        if fs is not None:
            # Kalshi floor_strike is typically the integer threshold (e.g. 2 for "2+" = Over 1.5)
            # or occasionally the exact half-point (1.5). Match strictly.
            if abs(fs - plus_target) <= 0.01 or (is_half and abs(fs - line) <= 0.01):
                threshold_ok = True
        elif ts is not None:
            if abs(ts - plus_target) <= 0.01:
                threshold_ok = True
        elif tp is not None:
            if abs(tp - plus_target) <= 0.01:
                threshold_ok = True
        elif to is not None:
            if abs(to - line) <= 0.01:
                threshold_ok = True

        if not threshold_ok:
            continue

        # 4) Strict side mapping: Over X.5 -> yes_ask; Under X.5 -> no_ask (NEVER yes_ask for Under)
        ask_val: Optional[float] = None
        if side_low == "over":
            raw_ask = m.get("yes_ask")
            if raw_ask is not None and 0 < float(raw_ask) < 100:
                ask_val = float(raw_ask)
        else:
            raw_ask = m.get("no_ask")
            if raw_ask is not None and 0 < float(raw_ask) < 100:
                ask_val = float(raw_ask)

        if ask_val is None:
            continue

        # 5) Sanity guardrail: reject asks diverging > 20 percentage points from sharp fair probability
        if sharp_prob is not None and abs((ask_val / 100.0) - sharp_prob) > 0.20:
            continue

        return ask_val

    return None


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_stadium_wind(home_team: str) -> Tuple[Optional[float], bool, str]:
    """Fetch live NFL outdoor stadium wind from Open-Meteo (no key needed)."""
    info = NFL_STADIUMS.get(home_team)
    if not info:
        return None, False, "Missing"
    lat, lon, is_dome = info
    if is_dome:
        return 0.0, True, "Dome (0 mph)"
    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "wind_speed_10m",
                "wind_speed_unit": "mph",
            },
            timeout=8,
        )
        if r.status_code == 200:
            ws = r.json().get("current", {}).get("wind_speed_10m")
            if ws is not None:
                return float(ws), False, f"Loaded ({float(ws):.1f} mph)"
    except Exception:
        pass
    return None, False, "Missing"


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_sleeper_nfl_players() -> Tuple[Dict[str, List[str]], str]:
    """Cached daily Sleeper NFL skill-position players grouped by team abbreviation."""
    try:
        r = requests.get("https://api.sleeper.app/v1/players/nfl", timeout=15)
        if r.status_code != 200:
            return {}, f"Error {r.status_code}"
        raw = r.json() or {}
    except Exception:
        return {}, "Missing"

    by_team: Dict[str, List[str]] = {}
    for _, p in raw.items():
        if not isinstance(p, dict):
            continue
        pos = str(p.get("position", "") or "").upper()
        team = str(p.get("team", "") or "").upper()
        if not team or pos not in ("QB", "RB", "WR", "TE"):
            continue
        status = str(p.get("status", "") or "").lower()
        if status and status not in ("active", "injured reserve", "ir", ""):
            continue
        full = str(p.get("full_name") or f"{p.get('first_name','')} {p.get('last_name','')}".strip())
        if full:
            by_team.setdefault(team, []).append(full)

    for tm in by_team:
        by_team[tm] = sorted(set(by_team[tm]))
    return by_team, "Loaded" if by_team else "Missing"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_espn_teams(sport: str) -> Tuple[Dict[str, str], str]:
    """Map team abbreviation -> ESPN team ID."""
    path_sport, league = SPORT_TO_ESPN.get(sport, ("basketball", "nba"))
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path_sport}/{league}/teams"
    try:
        r = requests.get(url, params={"limit": 50}, timeout=10)
        if r.status_code != 200:
            return {}, f"Error {r.status_code}"
        items = r.json().get("sports", [{}])[0].get("leagues", [{}])[0].get("teams", [])
    except Exception:
        return {}, "Missing"

    mapping: Dict[str, str] = {}
    for item in items:
        tm = item.get("team", {})
        abbr = str(tm.get("abbreviation", "") or "").upper()
        tid = str(tm.get("id", "") or "")
        if abbr and tid:
            mapping[abbr] = tid
    return mapping, "Loaded" if mapping else "Missing"


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_espn_roster_map(sport: str, team_abbr: str) -> Dict[str, str]:
    """Fetch active roster mapped as {full_name: espn_athlete_id} from ESPN public API."""
    teams_map, _ = fetch_espn_teams(sport)
    tid = teams_map.get(team_abbr.upper())
    if not tid:
        # Handle slight ESPN abbr differences (e.g. WAS/WSH, NO/NO, UTA/UTAH)
        alt_map = {"WAS": "WSH", "NOP": "NO", "UTA": "UTAH", "GSW": "GS", "SAS": "SA", "NYK": "NY"}
        tid = teams_map.get(alt_map.get(team_abbr.upper(), ""), "")
    if not tid:
        return {}
    path_sport, league = SPORT_TO_ESPN.get(sport, ("basketball", "nba"))
    url = f"https://site.api.espn.com/apis/site/v2/sports/{path_sport}/{league}/teams/{tid}/roster"
    try:
        r = requests.get(url, timeout=10)
        if r.status_code != 200:
            return {}
        athletes = r.json().get("athletes", []) or []
        roster: Dict[str, str] = {}
        for entry in athletes:
            if isinstance(entry, dict) and "items" in entry:
                for sub in entry.get("items", []) or []:
                    fn = sub.get("fullName") or sub.get("displayName")
                    aid = sub.get("id")
                    if fn:
                        roster[str(fn)] = str(aid) if aid is not None else ""
            elif isinstance(entry, dict):
                fn = entry.get("fullName") or entry.get("displayName")
                aid = entry.get("id")
                if fn:
                    roster[str(fn)] = str(aid) if aid is not None else ""
        return roster
    except Exception:
        return {}


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_espn_roster(sport: str, team_abbr: str) -> List[str]:
    """Fetch active roster names for one team from ESPN public API."""
    return sorted(set(fetch_espn_roster_map(sport, team_abbr).keys()))


@st.cache_data(ttl=3600, show_spinner=False)
def search_espn_nba_athlete_id(player_name: str) -> str:
    """Resolve an NBA player's ESPN athlete_id via ESPN public search."""
    if not player_name:
        return ""
    pnorm = normalize_name(player_name)
    try:
        r = requests.get(
            "https://site.web.api.espn.com/apis/common/v3/search",
            params={"query": player_name, "limit": 8, "type": "player"},
            timeout=8,
        )
        if r.status_code != 200:
            return ""
        items = r.json().get("items", []) or []
        for it in items:
            league = str(it.get("league", "") or "").lower()
            sport = str(it.get("sport", "") or "").lower()
            if sport and sport != "basketball":
                continue
            if league and league != "nba":
                continue
            dn = str(it.get("displayName") or it.get("name") or "")
            if normalize_name(dn) == pnorm and it.get("id"):
                return str(it["id"])
        for it in items:
            if str(it.get("sport", "") or "").lower() in ("", "basketball") and it.get("id"):
                return str(it["id"])
    except Exception:
        pass
    return ""


def _parse_made_att(val: Any) -> Tuple[float, float]:
    """Parse ESPN made-attempted strings like '2-5' into (made, attempted)."""
    if val is None:
        return 0.0, 0.0
    s = str(val).strip()
    if "-" in s:
        parts = s.split("-", 1)
        try:
            return float(parts[0]), float(parts[1])
        except Exception:
            return 0.0, 0.0
    try:
        return float(s), 0.0
    except Exception:
        return 0.0, 0.0


def _stat_from_espn_row(row_map: Dict[str, Any], stat_label: str) -> Optional[float]:
    def _num(k: str) -> float:
        try:
            return float(str(row_map.get(k, "0")).strip())
        except Exception:
            return 0.0

    if stat_label == "Points":
        return _num("PTS")
    if stat_label == "Rebounds":
        return _num("REB")
    if stat_label == "Assists":
        return _num("AST")
    if stat_label == "Blocks":
        return _num("BLK")
    if stat_label == "Steals":
        return _num("STL")
    if stat_label == "Threes":
        fg3m, _ = _parse_made_att(row_map.get("3PT"))
        return fg3m
    if stat_label == "PRA":
        return _num("PTS") + _num("REB") + _num("AST")
    return None


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_espn_nba_gamelog(athlete_id: str, stat_label: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Primary NBA game-log source: ESPN public athlete gamelog API (Streamlit Cloud friendly)."""
    if not athlete_id:
        return None, "Could not match player ID on ESPN"
    url = f"https://site.web.api.espn.com/apis/common/v3/sports/basketball/nba/athletes/{athlete_id}/gamelog"
    try:
        r = requests.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        if r.status_code != 200:
            return None, f"ESPN returned status {r.status_code}"
        data = r.json() or {}
    except Exception:
        return None, "ESPN gamelog timed out"

    labels = [str(x).upper() for x in (data.get("labels") or [])]
    if not labels:
        return None, "ESPN returned no stat columns yet"

    rows: List[Dict[str, Any]] = []
    # Collect regular-season events first (skip preseason type 1)
    season_types = data.get("seasonTypes") or []
    for stype in season_types:
        st_name = str(stype.get("displayName", "") or "").lower()
        if "preseason" in st_name:
            continue
        for cat in stype.get("categories") or []:
            for ev in cat.get("events") or []:
                stats_arr = ev.get("stats") or []
                if len(stats_arr) != len(labels):
                    continue
                rmap = {labels[i]: stats_arr[i] for i in range(len(labels))}
                min_raw = str(rmap.get("MIN", "0") or "0")
                try:
                    min_val = float(min_raw.split(":")[0]) if ":" in min_raw else float(min_raw)
                except Exception:
                    min_val = 0.0
                # Exclude injury-shortened exits (< 8 min)
                if min_val < 8.0:
                    continue
                stat_val = _stat_from_espn_row(rmap, stat_label)
                if stat_val is None:
                    continue
                _, fga = _parse_made_att(rmap.get("FG"))
                fg3m, fg3a = _parse_made_att(rmap.get("3PT"))
                rows.append(
                    {
                        "min": min_val,
                        "stat": stat_val,
                        "fga": fga,
                        "fg3m": fg3m,
                        "fg3a": fg3a,
                    }
                )

    if not rows:
        return None, "No qualifying NBA games (≥8 min) found on ESPN"

    last10 = rows[:10]
    def _mean(vals: List[float]) -> float:
        return sum(vals) / len(vals) if vals else 0.0

    def _sd(vals: List[float]) -> float:
        if len(vals) < 2:
            return 0.0
        m = _mean(vals)
        return math.sqrt(sum((v - m) ** 2 for v in vals) / (len(vals) - 1))

    s10_vals = [x["stat"] for x in last10]
    szn_vals = [x["stat"] for x in rows]
    min10_vals = [x["min"] for x in last10]
    minszn_vals = [x["min"] for x in rows]
    fga10_rate = sum(x["fga"] for x in last10) / max(1.0, sum(min10_vals))
    fgaszn_rate = sum(x["fga"] for x in rows) / max(1.0, sum(minszn_vals))

    return (
        {
            "l10_mean": _mean(s10_vals),
            "l10_sd": _sd(s10_vals),
            "l10_vals": [float(v) for v in s10_vals],
            "l10_min_vals": [float(v) for v in min10_vals],
            "szn_mean": _mean(szn_vals),
            "l10_min": _mean(min10_vals),
            "szn_min": _mean(minszn_vals),
            "vol_l10": fga10_rate,
            "vol_szn": fgaszn_rate,
            "games_l10": len(last10),
            "games_szn": len(rows),
            "source": "ESPN",
        },
        f"Loaded {len(last10)} recent games ({len(rows)} season games) from ESPN",
    )


def get_matchup_players(sport: str, away_team: str, home_team: str) -> List[str]:
    """Strictly filter players to the two teams playing in the selected matchup."""
    aw_ab = short_team(away_team)
    hm_ab = short_team(home_team)
    players: List[str] = []
    if sport == "NFL":
        sleeper_map, _ = fetch_sleeper_nfl_players()
        players.extend(sleeper_map.get(aw_ab, []))
        players.extend(sleeper_map.get(hm_ab, []))
        if not players:
            players.extend(fetch_espn_roster("NFL", aw_ab))
            players.extend(fetch_espn_roster("NFL", hm_ab))
    else:
        players.extend(fetch_espn_roster("NBA", aw_ab))
        players.extend(fetch_espn_roster("NBA", hm_ab))
    return sorted(set(players))


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_nba_last10_avg(
    player_name: str,
    stat_label: str,
    away_team: str = "",
    home_team: str = "",
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Fetch NBA game logs (ESPN primary, short-timeout nba_api fallback). Excludes exits < 8 min."""
    if not player_name:
        return None, "Pick a player first"

    # 1) Primary: ESPN public gamelog API (fast & works reliably on Streamlit Cloud)
    pnorm = normalize_name(player_name)
    athlete_id = ""
    for tm in (away_team, home_team):
        if not tm:
            continue
        rmap = fetch_espn_roster_map("NBA", short_team(tm))
        for rname, rid in rmap.items():
            if normalize_name(rname) == pnorm and rid:
                athlete_id = rid
                break
        if athlete_id:
            break
    if not athlete_id:
        athlete_id = search_espn_nba_athlete_id(player_name)

    espn_info, espn_msg = fetch_espn_nba_gamelog(athlete_id, stat_label)
    if espn_info:
        return espn_info, espn_msg

    # 2) Secondary fallback: nba_api with short 4-second timeout
    if HAS_NBA_API:
        try:
            matches = nba_static_players.find_players_by_full_name(player_name)
            if matches:
                pid = matches[0]["id"]
                gl = playergamelog.PlayerGameLog(player_id=pid, timeout=4)
                df = gl.get_data_frames()[0]
                if not df.empty:
                    df["MIN_NUM"] = pd.to_numeric(df["MIN"], errors="coerce").fillna(0)
                    df = df[df["MIN_NUM"] >= 8.0]
                    if not df.empty:
                        last10 = df.head(10)
                        col_map = {
                            "Points": "PTS", "Rebounds": "REB", "Assists": "AST",
                            "Threes": "FG3M", "Blocks": "BLK", "Steals": "STL",
                        }
                        if stat_label == "PRA":
                            s10 = (last10["PTS"] + last10["REB"] + last10["AST"]).astype(float)
                            szn = (df["PTS"] + df["REB"] + df["AST"]).astype(float)
                        else:
                            col = col_map.get(stat_label)
                            if not col or col not in df.columns:
                                return None, f"Stat {stat_label} not available in fallback logs"
                            s10 = last10[col].astype(float)
                            szn = df[col].astype(float)
                        fga10 = pd.to_numeric(last10["FGA"], errors="coerce").fillna(0).sum() if "FGA" in last10.columns else 0.0
                        fgaszn = pd.to_numeric(df["FGA"], errors="coerce").fillna(0).sum() if "FGA" in df.columns else 0.0
                        return (
                            {
                                "l10_mean": float(s10.mean()),
                                "l10_sd": float(s10.std()) if len(s10) > 1 else 0.0,
                                "l10_vals": [float(v) for v in s10.tolist()],
                                "l10_min_vals": [float(v) for v in last10["MIN_NUM"].tolist()],
                                "szn_mean": float(szn.mean()),
                                "l10_min": float(last10["MIN_NUM"].mean()),
                                "szn_min": float(df["MIN_NUM"].mean()),
                                "vol_l10": float(fga10 / max(1.0, last10["MIN_NUM"].sum())),
                                "vol_szn": float(fgaszn / max(1.0, df["MIN_NUM"].sum())),
                                "games_l10": int(len(last10)),
                                "games_szn": int(len(df)),
                                "source": "NBA Stats",
                            },
                            f"Loaded {len(last10)} recent games ({len(df)} season games) from backup NBA Stats feed",
                        )
        except Exception:
            pass

    return None, f"{espn_msg} (backup NBA Stats feed also unavailable)"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_nfl_last10_avg(player_name: str, stat_label: str) -> Tuple[Optional[Dict[str, Any]], str]:
    """Optional free NFL game logs via nflreadpy (graceful fallback if unavailable)."""
    if not HAS_NFLREADPY or not player_name:
        return None, "NFL game logs not available right now"
    try:
        season = dt.date.today().year
        if dt.date.today().month <= 2:
            season -= 1
        df = nflreadpy.load_player_stats(seasons=[season])
        if df is None:
            return None, "No NFL stats returned yet"
        if hasattr(df, "to_pandas"):
            df = df.to_pandas()
        if df.empty:
            return None, "No NFL games found for this season"

        pnorm = normalize_name(player_name)
        name_col = "player_display_name" if "player_display_name" in df.columns else ("player_name" if "player_name" in df.columns else None)
        if not name_col:
            return None, "Could not match NFL player name column"

        sub = df[df[name_col].astype(str).map(normalize_name) == pnorm].copy()
        if sub.empty:
            return None, f"No {season} NFL game logs found for {player_name}"

        if "week" in sub.columns:
            sub = sub.sort_values("week", ascending=False)

        col_map = {
            "Pass Yds": "passing_yards",
            "Rush Yds": "rushing_yards",
            "Rec Yds": "receiving_yards",
            "Receptions": "receptions",
            "Pass Att": "attempts",
            "Carries": "carries",
        }
        if stat_label == "TDs":
            td_cols = [c for c in ("rushing_tds", "receiving_tds", "passing_tds") if c in sub.columns]
            if not td_cols:
                return None, "TD stat column unavailable"
            series_all = sub[td_cols].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1).astype(float)
        else:
            col = col_map.get(stat_label)
            if not col or col not in sub.columns:
                return None, f"{stat_label} not available in NFL logs"
            series_all = pd.to_numeric(sub[col], errors="coerce").fillna(0).astype(float)

        s10 = series_all.head(10)
        return (
            {
                "l10_mean": float(s10.mean()),
                "l10_sd": float(s10.std()) if len(s10) > 1 else 0.0,
                "l10_vals": [float(v) for v in s10.tolist()],
                "szn_mean": float(series_all.mean()),
                "l10_min": 0.0,
                "szn_min": 0.0,
                "vol_l10": 0.0,
                "vol_szn": 0.0,
                "games_l10": int(len(s10)),
                "games_szn": int(len(series_all)),
                "source": "nflreadpy",
            },
            f"Loaded {len(s10)} recent games ({len(series_all)} season games) from nflreadpy",
        )
    except Exception:
        return None, "Could not load NFL logs right now"


def _auto_load_player_logs_into_state(
    sport: str,
    active_key: str,
    player_name: str,
    stat_label: str,
    prop_line: float,
    away_team: str = "",
    home_team: str = "",
    force: bool = False,
) -> Tuple[Optional[Dict[str, Any]], str]:
    """Fetch & store game logs once per sport+player+stat key, pre-filling Step 2 & Step 4."""
    if not player_name:
        return None, ""
    player_stat_key = f"{active_key}_{normalize_name(player_name)}_{stat_label}"
    attempt_flag = f"logs_auto_attempted_{player_stat_key}"
    loaded_logs_key = f"nba_logs_{player_stat_key}"
    msg_key = f"nba_logs_msg_{player_stat_key}"

    if not force and st.session_state.get(attempt_flag):
        return st.session_state.get(loaded_logs_key), st.session_state.get(msg_key, "")

    st.session_state[attempt_flag] = True
    if sport == "NBA":
        info, msg = fetch_nba_last10_avg(player_name, stat_label, away_team, home_team)
    else:
        info, msg = fetch_nfl_last10_avg(player_name, stat_label)

    st.session_state[msg_key] = msg
    if info:
        st.session_state[loaded_logs_key] = info
        if sport == "NBA":
            st.session_state[f"co_m10_{player_stat_key}"] = round(float(info["l10_min"]), 1)
            st.session_state[f"co_mszn_{player_stat_key}"] = round(float(info["szn_min"]), 1)
            st.session_state[f"co_v10_{player_stat_key}"] = round(float(info.get("vol_l10", 0.0)), 2)
            st.session_state[f"co_vszn_{player_stat_key}"] = round(float(info.get("vol_szn", 0.0)), 2)
        blended_mean = round(0.5 * float(info["l10_mean"]) + 0.5 * float(info["szn_mean"]), 2)
        st.session_state[f"s4_mean_{player_stat_key}_{prop_line}"] = blended_mean
        if float(info.get("l10_sd", 0.0)) > 0:
            st.session_state[f"s4_sd_{player_stat_key}"] = round(max(0.5, float(info["l10_sd"])), 1)
        return info, msg

    st.session_state.pop(loaded_logs_key, None)
    return None, msg


# =============================================================================
# BOARD PROP SCANNER (AGGREGATES LIVE ODDS API + KALSHI + DFS LINES)
# =============================================================================

@st.cache_data(ttl=900, show_spinner=False)
def build_board_props(
    sport: str,
    games: Tuple[Tuple[str, str, str, str, str], ...],
    selected_game_id: str,
    stat_market_key: str,
) -> Tuple[List[Dict[str, Any]], str, str]:
    """
    Scan live two-way player props from The Odds API, strip vig with Power Devig,
    compare against Kalshi / PrizePicks / Underdog hurdles, and return ranked rows.
    """
    if not games:
        return [], "Missing", dt.datetime.now().strftime("%b %d, %I:%M %p")

    target_games = [g for g in games if g[0] == selected_game_id] if selected_game_id != "all" else list(games[:4])
    if not target_games:
        target_games = list(games[:4])

    if stat_market_key != "all":
        markets = (stat_market_key,)
    else:
        if sport == "NBA":
            markets = (
                "player_threes", "player_rebounds", "player_points_rebounds_assists",
                "player_points", "player_assists",
            )
        else:
            markets = (
                "player_pass_yds", "player_rush_yds", "player_reception_yds",
                "player_receptions",
            )

    kalshi_markets, _ = fetch_kalshi_markets(sport)
    sgo_lines, _ = fetch_sgo_dfs_lines(sport)
    sgo_by_player: Dict[str, List[Dict[str, Any]]] = {}
    for row in sgo_lines:
        sgo_by_player.setdefault(row["player_norm"], []).append(row)

    # Group outcomes by (event_id, game_tag, player, market_key, line)
    grouped: Dict[Tuple[str, str, str, str, float], Dict[str, Dict[str, Optional[float]]]] = {}
    any_status = "Missing"

    for eid, home, away, game_label, game_pill in target_games:
        bookmakers, st_code = fetch_event_props(sport, eid, markets)
        if st_code.startswith("Loaded"):
            any_status = st_code
        elif any_status == "Missing":
            any_status = st_code

        game_short = f"{short_team(away)} @ {short_team(home)}"
        for bk in bookmakers:
            bkey = str(bk.get("key", "")).lower()
            for mk in bk.get("markets", []) or []:
                mkey = str(mk.get("key", ""))
                for out in mk.get("outcomes", []) or []:
                    side = str(out.get("name", "")).strip().lower()
                    if side not in ("over", "under"):
                        continue
                    player = str(out.get("description", "") or "").strip()
                    point = out.get("point")
                    price = out.get("price")
                    if not player or point is None or price is None:
                        continue
                    try:
                        line_f = float(point)
                        odds_f = float(price)
                    except Exception:
                        continue
                    gkey = (eid, game_short, player, mkey, line_f)
                    grouped.setdefault(gkey, {})
                    grouped[gkey].setdefault(bkey, {"over": None, "under": None})
                    grouped[gkey][bkey][side] = odds_f

    cards: List[Dict[str, Any]] = []
    for (eid, game_short, player, mkey, line_f), books_dict in grouped.items():
        # Build per-book two-way devigged Over %
        source_rows: List[Dict[str, Any]] = []
        over_probs: List[float] = []
        pinnacle_over_p: Optional[float] = None
        best_over_odds: Optional[float] = None
        best_under_odds: Optional[float] = None
        sharp_over_odds: Optional[float] = None
        sharp_under_odds: Optional[float] = None

        sorted_bks = sorted(
            books_dict.keys(),
            key=lambda k: SHARP_PRIORITY.index(k) if k in SHARP_PRIORITY else 99,
        )
        for bkey in sorted_bks:
            ov = books_dict[bkey].get("over")
            un = books_dict[bkey].get("under")
            if ov is not None and (best_over_odds is None or ov > best_over_odds):
                best_over_odds = ov
            if un is not None and (best_under_odds is None or un > best_under_odds):
                best_under_odds = un

            if ov is not None and un is not None:
                p_ov_raw = american_to_implied(ov)
                p_un_raw = american_to_implied(un)
                if p_ov_raw and p_un_raw:
                    f_ov, _ = power_devig(p_ov_raw, p_un_raw)
                    over_probs.append(f_ov)
                    if bkey == "pinnacle":
                        pinnacle_over_p = f_ov
                        sharp_over_odds, sharp_under_odds = ov, un
                    elif sharp_over_odds is None:
                        sharp_over_odds, sharp_under_odds = ov, un
                    source_rows.append(
                        {
                            "source": BOOKMAKER_LABELS.get(bkey, bkey.title()),
                            "key": bkey,
                            "over": ov,
                            "under": un,
                            "over_chance": f_ov,
                        }
                    )

        if not over_probs:
            continue

        # Weighted sharp consensus (Pinnacle weighted highest, then DK/FD > softer books)
        w_sum = sum(BOOK_WEIGHTS.get(r["key"], 1.0) for r in source_rows)
        weighted_over = sum(r["over_chance"] * BOOK_WEIGHTS.get(r["key"], 1.0) for r in source_rows) / max(1e-6, w_sum)
        if pinnacle_over_p is not None:
            true_over = weighted_over if len(source_rows) >= 2 else pinnacle_over_p
            anchor_tier = "Tier 1 (Pinnacle weighted)" if len(source_rows) >= 2 else "Tier 1 (Pinnacle)"
        else:
            true_over = weighted_over
            anchor_tier = f"Tier 2 ({len(over_probs)} books weighted)" if len(over_probs) >= 2 else "Tier 2 (1 book)"

        true_under = 1.0 - true_over
        spread_pp = (max(over_probs) - min(over_probs)) * 100.0 if len(over_probs) > 1 else 0.0
        if spread_pp > 5.5:
            agreement = f"Wide gap ({spread_pp:.1f} pp)"
        elif spread_pp > 3.5:
            agreement = f"Split line ({spread_pp:.1f} pp)"
        else:
            agreement = "High agreement"

        # Recommended stronger side for card headline
        if true_under >= true_over:
            best_side = "Under"
            true_prob = true_under
            opp_prob = true_over
        else:
            best_side = "Over"
            true_prob = true_over
            opp_prob = true_under

        # Platform prices & EV comparisons (Kalshi, Underdog, PrizePicks)
        stat_label = MARKET_TO_LABEL.get(mkey, mkey.replace("player_", "").replace("_", " ").title())
        k_under_c = match_kalshi_price(kalshi_markets, player, line_f, "Under", stat_label, sharp_prob=true_under)
        k_over_c = match_kalshi_price(kalshi_markets, player, line_f, "Over", stat_label, sharp_prob=true_over)

        # Fallback estimate for display comparison only when Kalshi live match is absent:
        # We clearly mark Kalshi as live vs "No match" — never invent fake Kalshi prices!
        pnorm = normalize_name(player)
        dfs_hits = sgo_by_player.get(pnorm, [])
        has_pp = any(d["has_pp"] and abs(d["line"] - line_f) <= 0.5 for d in dfs_hits)
        has_ud = any(d["has_ud"] and abs(d["line"] - line_f) <= 0.5 for d in dfs_hits)

        app_rows: List[Dict[str, Any]] = []

        def _add_app_row(app_name: str, side_lbl: str, price_txt: str, needs_p: float, true_p: float, is_live: bool = True) -> None:
            ev_v = calc_ev_pct(true_p, needs_p)
            app_rows.append(
                {
                    "app": app_name,
                    "side": side_lbl,
                    "label": f"{app_name} {side_lbl}",
                    "price": price_txt,
                    "needs": needs_p,
                    "true": true_p,
                    "ev": ev_v if ev_v is not None else -99.0,
                    "is_live": is_live,
                }
            )

        # Under rows
        if k_under_c is not None:
            _add_app_row("Kalshi", "Under", f"{int(round(k_under_c))}¢", kalshi_breakeven(k_under_c), true_under, True)
        _add_app_row("Underdog", "Under", "5-Std (54.93%)" if not has_ud else "Live", PLATFORM_HURDLES["Underdog"], true_under, has_ud)
        _add_app_row("PrizePicks", "Under", "5-Flex (54.25%)" if not has_pp else "Live", PLATFORM_HURDLES["PrizePicks"], true_under, has_pp)

        # Over rows
        if k_over_c is not None:
            _add_app_row("Kalshi", "Over", f"{int(round(k_over_c))}¢", kalshi_breakeven(k_over_c), true_over, True)
        _add_app_row("Underdog", "Over", "5-Std (54.93%)" if not has_ud else "Live", PLATFORM_HURDLES["Underdog"], true_over, has_ud)
        _add_app_row("PrizePicks", "Over", "5-Flex (54.25%)" if not has_pp else "Live", PLATFORM_HURDLES["PrizePicks"], true_over, has_pp)

        # Also include best sportsbook reference odds on the card headline if no Kalshi match
        side_rows = [r for r in app_rows if r["side"] == best_side]
        best_app_row = max(side_rows, key=lambda r: r["ev"]) if side_rows else None
        best_ev = best_app_row["ev"] if best_app_row else 0.0
        best_app_tag = (
            f"{best_app_row['app']} {best_app_row['price']}"
            if best_app_row and best_app_row["app"] == "Kalshi"
            else f"{best_app_row['app']}"
            if best_app_row
            else "Sportsbooks"
        )
        if best_side == "Under" and sharp_under_odds is not None and not (best_app_row and best_app_row["app"] == "Kalshi"):
            best_app_tag = f"{best_app_tag} · Ref {fmt_american(sharp_under_odds)}"
        elif best_side == "Over" and sharp_over_odds is not None and not (best_app_row and best_app_row["app"] == "Kalshi"):
            best_app_tag = f"{best_app_tag} · Ref {fmt_american(sharp_over_odds)}"

        cards.append(
            {
                "event_id": eid,
                "sport": sport,
                "game_short": game_short,
                "player": player,
                "stat_key": mkey,
                "stat_label": stat_label,
                "line": line_f,
                "side": best_side,
                "true_prob": true_prob,
                "true_over": true_over,
                "true_under": true_under,
                "opp_prob": opp_prob,
                "best_ev": best_ev,
                "best_app": best_app_row["app"] if best_app_row else "PrizePicks",
                "best_app_tag": best_app_tag,
                "kalshi_cents": k_under_c if best_side == "Under" else k_over_c,
                "sharp_over_odds": sharp_over_odds,
                "sharp_under_odds": sharp_under_odds,
                "anchor_tier": anchor_tier,
                "agreement": agreement,
                "spread_pp": spread_pp,
                "sources": source_rows,
                "app_rows": app_rows,
                "has_kalshi": (k_under_c is not None or k_over_c is not None),
                "has_pp": has_pp,
                "has_ud": has_ud,
            }
        )

    # Backup #1: SportsGameOdds two-way Over/Under book odds (Power Devigged)
    if not cards and sgo_lines:
        cards = _build_sgo_backup_cards(
            sgo_lines=sgo_lines,
            kalshi_markets=kalshi_markets,
            sport=sport,
            target_games=target_games,
            selected_game_id=selected_game_id,
            stat_market_key=stat_market_key,
        )
        if cards:
            any_status = f"SportsGameOdds backup ({len(cards)} props)"

    # Backup #2: Standalone Kalshi single-leg player props labeled Tier 3 (No sharp anchor)
    if not cards and kalshi_markets:
        cards = _build_kalshi_standalone_cards(kalshi_markets, sport, target_games, stat_market_key)
        if cards:
            any_status = f"Kalshi standalone ({len(cards)} Tier 3 props; Odds API: {any_status})"

    pulled_at = now_pacific_str()
    return cards, any_status, pulled_at


def _build_sgo_backup_cards(
    sgo_lines: List[Dict[str, Any]],
    kalshi_markets: List[Dict[str, Any]],
    sport: str,
    target_games: List[Tuple[str, str, str, str, str]],
    selected_game_id: str,
    stat_market_key: str,
) -> List[Dict[str, Any]]:
    """Build Power-Devigged Board prop cards from SportsGameOdds v2 when The Odds API returns 0 props."""
    # Optional matchup filter when a specific game pill is selected
    allowed_pairs = set()
    for _, g_home, g_away, _, _ in target_games:
        allowed_pairs.add((short_team(g_away), short_team(g_home)))

    # Group by (game_short, player, market_key, line) -> {book: {"over": odds, "under": odds}}
    grouped: Dict[Tuple[str, str, str, str, float], Dict[str, Any]] = {}
    for row in sgo_lines:
        mkey = row.get("market_key", "")
        if stat_market_key != "all" and mkey != stat_market_key:
            continue
        aw_ab = row.get("away_abbr", "")
        hm_ab = row.get("home_abbr", "")
        if selected_game_id != "all" and allowed_pairs and (aw_ab, hm_ab) not in allowed_pairs:
            # Handle slight abbr variations (e.g., WSH/WAS, NO/NOP, GS/GSW)
            norm_map = {"WSH": "WAS", "NO": "NOP", "GS": "GSW", "SA": "SAS", "NY": "NYK", "UTAH": "UTA"}
            aw_n = norm_map.get(aw_ab, aw_ab)
            hm_n = norm_map.get(hm_ab, hm_ab)
            if (aw_n, hm_n) not in allowed_pairs:
                continue

        gshort = row.get("game_short", sport)
        player = row.get("player", "")
        stat_label = row.get("stat_label", "")
        side = row.get("side", "")
        line_f = float(row.get("line", 0.0))
        gkey = (gshort, player, mkey, stat_label, line_f)
        bucket = grouped.setdefault(
            gkey,
            {
                "event_id": row.get("event_id", f"sgo_{normalize_name(player)}"),
                "books": {},
                "has_pp": False,
                "has_ud": False,
            },
        )
        if row.get("has_pp"):
            bucket["has_pp"] = True
        if row.get("has_ud"):
            bucket["has_ud"] = True
        for bkey, (b_line, b_odds) in (row.get("book_odds") or {}).items():
            if abs(b_line - line_f) <= 0.05:
                bucket["books"].setdefault(bkey, {"over": None, "under": None})
                bucket["books"][bkey][side] = b_odds

    cards: List[Dict[str, Any]] = []
    for (gshort, player, mkey, stat_label, line_f), info in grouped.items():
        books_dict = info["books"]
        source_rows: List[Dict[str, Any]] = []
        over_probs: List[float] = []
        pinnacle_over_p: Optional[float] = None
        sharp_over_odds: Optional[float] = None
        sharp_under_odds: Optional[float] = None

        sorted_bks = sorted(
            books_dict.keys(),
            key=lambda k: SHARP_PRIORITY.index(k) if k in SHARP_PRIORITY else 99,
        )
        for bkey in sorted_bks:
            ov = books_dict[bkey].get("over")
            un = books_dict[bkey].get("under")
            if ov is not None and un is not None:
                p_ov_raw = american_to_implied(ov)
                p_un_raw = american_to_implied(un)
                if p_ov_raw and p_un_raw:
                    f_ov, _ = power_devig(p_ov_raw, p_un_raw)
                    over_probs.append(f_ov)
                    if bkey == "pinnacle":
                        pinnacle_over_p = f_ov
                        sharp_over_odds, sharp_under_odds = ov, un
                    elif sharp_over_odds is None:
                        sharp_over_odds, sharp_under_odds = ov, un
                    source_rows.append(
                        {
                            "source": BOOKMAKER_LABELS.get(bkey, bkey.title()),
                            "key": bkey,
                            "over": ov,
                            "under": un,
                            "over_chance": f_ov,
                        }
                    )
        if not over_probs:
            continue

        w_sum = sum(BOOK_WEIGHTS.get(r["key"], 1.0) for r in source_rows)
        weighted_over = sum(r["over_chance"] * BOOK_WEIGHTS.get(r["key"], 1.0) for r in source_rows) / max(1e-6, w_sum)
        if pinnacle_over_p is not None:
            true_over = weighted_over if len(source_rows) >= 2 else pinnacle_over_p
            anchor_tier = "Tier 1 (Pinnacle weighted · SGO)" if len(source_rows) >= 2 else "Tier 1 (Pinnacle · SGO)"
        else:
            true_over = weighted_over
            anchor_tier = f"Tier 2 ({len(over_probs)} books weighted · SGO)" if len(over_probs) >= 2 else "Tier 2 (1 book · SGO)"

        true_under = 1.0 - true_over
        spread_pp = (max(over_probs) - min(over_probs)) * 100.0 if len(over_probs) > 1 else 0.0
        if spread_pp > 5.5:
            agreement = f"Wide gap ({spread_pp:.1f} pp)"
        elif spread_pp > 3.5:
            agreement = f"Split line ({spread_pp:.1f} pp)"
        else:
            agreement = "High agreement"
        best_side = "Under" if true_under >= true_over else "Over"
        true_prob = true_under if best_side == "Under" else true_over
        opp_prob = 1.0 - true_prob

        k_under_c = match_kalshi_price(kalshi_markets, player, line_f, "Under", stat_label, sharp_prob=true_under)
        k_over_c = match_kalshi_price(kalshi_markets, player, line_f, "Over", stat_label, sharp_prob=true_over)
        has_pp = bool(info["has_pp"])
        has_ud = bool(info["has_ud"])

        app_rows: List[Dict[str, Any]] = []

        def _add_r(app_name: str, side_lbl: str, price_txt: str, needs_p: float, true_p: float, is_live: bool = True) -> None:
            ev_v = calc_ev_pct(true_p, needs_p)
            app_rows.append(
                {
                    "app": app_name,
                    "side": side_lbl,
                    "label": f"{app_name} {side_lbl}",
                    "price": price_txt,
                    "needs": needs_p,
                    "true": true_p,
                    "ev": ev_v if ev_v is not None else -99.0,
                    "is_live": is_live,
                }
            )

        if k_under_c is not None:
            _add_r("Kalshi", "Under", f"{int(round(k_under_c))}¢", kalshi_breakeven(k_under_c), true_under, True)
        _add_r("Underdog", "Under", "Live" if has_ud else "5-Std (54.93%)", PLATFORM_HURDLES["Underdog"], true_under, has_ud)
        _add_r("PrizePicks", "Under", "Live" if has_pp else "5-Flex (54.25%)", PLATFORM_HURDLES["PrizePicks"], true_under, has_pp)
        if k_over_c is not None:
            _add_r("Kalshi", "Over", f"{int(round(k_over_c))}¢", kalshi_breakeven(k_over_c), true_over, True)
        _add_r("Underdog", "Over", "Live" if has_ud else "5-Std (54.93%)", PLATFORM_HURDLES["Underdog"], true_over, has_ud)
        _add_r("PrizePicks", "Over", "Live" if has_pp else "5-Flex (54.25%)", PLATFORM_HURDLES["PrizePicks"], true_over, has_pp)

        side_rows = [r for r in app_rows if r["side"] == best_side]
        best_app_row = max(side_rows, key=lambda r: r["ev"]) if side_rows else None
        best_ev = best_app_row["ev"] if best_app_row else 0.0
        best_app_tag = (
            f"{best_app_row['app']} {best_app_row['price']}"
            if best_app_row and best_app_row["app"] == "Kalshi"
            else f"{best_app_row['app']} · SportsGameOdds"
            if best_app_row
            else "SportsGameOdds"
        )

        # Match ESPN/Odds API event ID if teams line up so Slip auto-loads cleanly
        matched_eid = info["event_id"]
        for g_eid, g_home, g_away, _, _ in target_games:
            if gshort == f"{short_team(g_away)} @ {short_team(g_home)}":
                matched_eid = g_eid
                break

        cards.append(
            {
                "event_id": matched_eid,
                "sport": sport,
                "game_short": gshort,
                "player": player,
                "stat_key": mkey,
                "stat_label": stat_label,
                "line": line_f,
                "side": best_side,
                "true_prob": true_prob,
                "true_over": true_over,
                "true_under": true_under,
                "opp_prob": opp_prob,
                "best_ev": best_ev,
                "best_app": best_app_row["app"] if best_app_row else "PrizePicks",
                "best_app_tag": best_app_tag,
                "kalshi_cents": k_under_c if best_side == "Under" else k_over_c,
                "sharp_over_odds": sharp_over_odds,
                "sharp_under_odds": sharp_under_odds,
                "anchor_tier": anchor_tier,
                "agreement": agreement,
                "spread_pp": spread_pp,
                "sources": source_rows,
                "app_rows": app_rows,
                "has_kalshi": (k_under_c is not None or k_over_c is not None),
                "has_pp": has_pp,
                "has_ud": has_ud,
            }
        )
    return cards


def _build_kalshi_standalone_cards(
    kalshi_markets: List[Dict[str, Any]],
    sport: str,
    target_games: List[Tuple[str, str, str, str, str]],
    stat_market_key: str,
) -> List[Dict[str, Any]]:
    """Build honest Tier 3 (No sharp anchor) cards from live single-leg Kalshi prop markets."""
    prefix_to_stat = (
        {
            "KXNBAPTS": ("player_points", "Points"),
            "KXNBAREB": ("player_rebounds", "Rebounds"),
            "KXNBAAST": ("player_assists", "Assists"),
            "KXNBA3PT": ("player_threes", "Threes"),
            "KXNBABLK": ("player_blocks", "Blocks"),
            "KXNBASTL": ("player_steals", "Steals"),
            "KXNBAPRA": ("player_points_rebounds_assists", "PRA"),
        }
        if sport == "NBA"
        else {
            "KXNFLPASSYDS": ("player_pass_yds", "Pass Yds"),
            "KXNFLRUSHYDS": ("player_rush_yds", "Rush Yds"),
            "KXNFLRECYDS": ("player_reception_yds", "Rec Yds"),
            "KXNFLREC": ("player_receptions", "Receptions"),
            "KXNFLPASSATT": ("player_pass_attempts", "Pass Att"),
            "KXNFLTD": ("player_anytime_td", "TDs"),
        }
    )

    out: List[Dict[str, Any]] = []
    for m in kalshi_markets:
        tkr = str(m.get("ticker", "") or "").upper()
        matched_stat: Optional[Tuple[str, str]] = None
        for pfx, sinfo in prefix_to_stat.items():
            if tkr.startswith(pfx):
                matched_stat = sinfo
                break
        if not matched_stat:
            continue
        mkey, stat_lbl = matched_stat
        if stat_market_key != "all" and mkey != stat_market_key:
            continue

        title = str(m.get("title", "") or "").strip()
        # Extract player name & line from patterns like "LeBron James: 24.5+ points" or "Player Over 1.5 threes"
        line_match = re.search(r"(\d+(?:\.\d+)?)\+?", title)
        if not line_match:
            continue
        try:
            line_val = float(line_match.group(1))
        except Exception:
            continue
        if ":" in title:
            player_guess = title.split(":", 1)[0].strip()
        else:
            player_guess = re.sub(r"(over|under|to score|to record|to make|more than|at least).*$", "", title, flags=re.I).strip()
        player_guess = re.sub(r"\s+", " ", player_guess).strip(" -·:")
        if len(player_guess) < 3 or len(player_guess) > 40:
            continue

        yes_ask = m.get("yes_ask")
        no_ask = m.get("no_ask")
        if yes_ask is None and no_ask is None:
            continue
        if yes_ask is not None:
            side = "Over"
            ask_c = float(yes_ask)
        else:
            side = "Under"
            ask_c = float(no_ask)  # type: ignore[arg-type]

        needs_p = kalshi_breakeven(ask_c)
        # Match game tag if teams appear in title, else show generic sport tag
        game_short = sport
        eid = f"kalshi_{tkr}"
        for g_eid, g_home, g_away, _, _ in target_games:
            aw_ab = short_team(g_away)
            hm_ab = short_team(g_home)
            if aw_ab in tkr or hm_ab in tkr:
                game_short = f"{aw_ab} @ {hm_ab}"
                eid = g_eid
                break

        app_rows = [
            {
                "app": "Kalshi",
                "side": side,
                "label": f"Kalshi {side}",
                "price": f"{int(round(ask_c))}¢",
                "needs": needs_p,
                "true": needs_p,
                "ev": 0.0,
                "is_live": True,
            }
        ]
        out.append(
            {
                "event_id": eid,
                "sport": sport,
                "game_short": game_short,
                "player": player_guess,
                "stat_key": mkey,
                "stat_label": stat_lbl,
                "line": line_val,
                "side": side,
                "true_prob": needs_p,
                "true_over": needs_p if side == "Over" else (1.0 - needs_p),
                "true_under": (1.0 - needs_p) if side == "Over" else needs_p,
                "opp_prob": 1.0 - needs_p,
                "best_ev": -0.01,
                "best_app": "Kalshi",
                "best_app_tag": f"Kalshi {int(round(ask_c))}¢ · Tier 3 (No sharp anchor)",
                "kalshi_cents": ask_c,
                "sharp_over_odds": None,
                "sharp_under_odds": None,
                "anchor_tier": "Tier 3 (No sharp anchor)",
                "agreement": "No sharp books",
                "sources": [],
                "app_rows": app_rows,
                "has_kalshi": True,
                "has_pp": False,
                "has_ud": False,
            }
        )
        if len(out) >= 45:
            break
    return out


# =============================================================================
# SESSION STATE INITIALIZATION
# =============================================================================

def init_state() -> None:
    defaults: Dict[str, Any] = {
        "sport": "NBA",
        "active_tab": "Board",
        "board_game_pill": "All games",
        "board_platform": "All apps",
        "board_stat": "All stats",
        "board_sort": "True probability",
        "board_search": "",
        "odds_pulled_at": None,
        "prefill_pick": None,
        "results_picks": [],
        "bet_log": pd.DataFrame(columns=DEFAULT_LOG_COLUMNS),
        # Bankroll defaults tailored to user
        "bankroll_total": 20.0,
        "stake_standard": 0.50,
        "stake_strong": 1.00,
        "daily_cap": 2.50,
        "sizing_mode": "Tiered Dollars ($0.50 / $1.00)",
        "last_matchup_key": "",
        "last_sport": "NBA",
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


# =============================================================================
# TOP HEADER & FEED STATUS BADGE
# =============================================================================

def render_top_header(games_status: str, kalshi_status: str, sgo_status: str, espn_status: str) -> None:
    col_brand, col_badge, col_sport = st.columns([4.6, 2.2, 2.6], vertical_alignment="center")
    with col_brand:
        st.markdown(
            f'<div class="brand-title">Prop Analyst<span class="brand-sub">v{APP_VERSION}</span></div>',
            unsafe_allow_html=True,
        )

    # Count active live feeds out of 6
    odds_ok = bool(get_odds_api_keys()) and games_status.startswith("Loaded")
    sgo_ok = bool(get_sgo_keys()) and not sgo_status.startswith(("Error", "Missing", "Key Limit"))
    kalshi_ok = kalshi_status in ("Ready", "Loaded")
    espn_ok = espn_status == "Loaded"
    meteo_ok = True  # public, no key
    sleeper_ok = True  # public, no key
    live_count = sum([odds_ok, sgo_ok, kalshi_ok, meteo_ok, espn_ok, sleeper_ok])

    with col_badge:
        pill_cls = "feed-pill" if live_count >= 5 else "feed-pill-warn"
        st.markdown(
            f'<div style="text-align:right;"><span class="{pill_cls}">{live_count}/6 Live</span></div>',
            unsafe_allow_html=True,
        )

    with col_sport:
        sc1, sc2 = st.columns(2, gap="small")
        cur_sport = st.session_state["sport"]
        with sc1:
            if st.button("NFL", type="primary" if cur_sport == "NFL" else "secondary", use_container_width=True, key="hdr_nfl"):
                if cur_sport != "NFL":
                    st.session_state["sport"] = "NFL"
                    st.session_state["board_game_pill"] = "All games"
                    st.session_state["board_stat"] = "All stats"
                    st.rerun()
        with sc2:
            if st.button("NBA", type="primary" if cur_sport == "NBA" else "secondary", use_container_width=True, key="hdr_nba"):
                if cur_sport != "NBA":
                    st.session_state["sport"] = "NBA"
                    st.session_state["board_game_pill"] = "All games"
                    st.session_state["board_stat"] = "All stats"
                    st.rerun()

    with st.expander("Live data feed status", expanded=False):
        c1, c2, c3 = st.columns(3)
        c1.write(f"**The Odds API:** {games_status if odds_ok else 'Missing key'} ({len(get_odds_api_keys())}/3 keys)")
        c1.write(f"**SportsGameOdds:** {sgo_status if sgo_ok else 'Missing key'} ({len(get_sgo_keys())}/2 keys)")
        c2.write(f"**Kalshi Public:** {kalshi_status}")
        c2.write("**Open-Meteo Weather:** Ready (public)")
        c3.write(f"**ESPN Rosters/Status:** {espn_status}")
        c3.write(f"**Sleeper NFL:** Ready (daily cache) · Logs: {'NFL' if HAS_NFLREADPY else '—'}/{'NBA' if HAS_NBA_API else '—'}")


def render_nav_tabs() -> None:
    tabs = ["Board", "Slip", "Results", "Log"]
    cols = st.columns(4, gap="small")
    active = st.session_state["active_tab"]
    for i, tname in enumerate(tabs):
        with cols[i]:
            wrap = "nav-active" if active == tname else "nav-inactive"
            st.markdown(f'<div class="{wrap}">', unsafe_allow_html=True)
            badge = f" ({len(st.session_state['results_picks'])})" if tname == "Results" and st.session_state["results_picks"] else ""
            if st.button(f"{tname}{badge}", use_container_width=True, key=f"nav_{tname}"):
                st.session_state["active_tab"] = tname
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)


# =============================================================================
# TAB 1: BOARD (PROPHQ-STYLE LIVE RANKED PROP SCANNER)
# =============================================================================

def render_board_tab(games: List[Dict[str, Any]], games_status: str, kalshi_status: str = "Ready", sgo_status: str = "Ready", kalshi_count: int = 0, sgo_count: int = 0) -> None:
    sport = st.session_state["sport"]
    game_tuple = tuple(
        (g["event_id"], g["home"], g["away"], g["label"], g["pill"]) for g in games
    )

    # Freshness banner + lime Refresh odds button
    pulled_str = st.session_state.get("odds_pulled_at")
    fb_col1, fb_col2 = st.columns([3.2, 1.3], vertical_alignment="center")
    with fb_col1:
        if pulled_str:
            if not pulled_str.endswith("PT"):
                pulled_str = now_pacific_str()
                st.session_state["odds_pulled_at"] = pulled_str
            st.markdown(
                f'<div class="fresh-banner">Odds pulled {html.escape(pulled_str)} · refresh before betting</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="fresh-banner">Ready to pull live sharp odds · tap Refresh odds before betting</div>',
                unsafe_allow_html=True,
            )
    with fb_col2:
        if st.button("Refresh odds", type="primary", use_container_width=True, key="btn_refresh_odds"):
            fetch_upcoming_games.clear()
            fetch_event_props.clear()
            fetch_kalshi_markets.clear()
            fetch_sgo_dfs_lines.clear()
            build_board_props.clear()
            st.session_state["odds_pulled_at"] = now_pacific_str()
            st.rerun()

    # Row 1 — Games pill bar
    game_pills = ["All games"] + [g["pill"] for g in games]
    if st.session_state["board_game_pill"] not in game_pills:
        st.session_state["board_game_pill"] = "All games"
    sel_game_pill = pills_selector("Games", game_pills, st.session_state["board_game_pill"], key=f"pill_games_{sport}")
    st.session_state["board_game_pill"] = sel_game_pill

    sel_game_id = "all"
    for g in games:
        if g["pill"] == sel_game_pill:
            sel_game_id = g["event_id"]
            break

    # Row 2 — Platform pill bar
    plat_opts = ["All apps", "Kalshi", "PrizePicks", "Underdog"]
    sel_plat = pills_selector("Platform", plat_opts, st.session_state["board_platform"], key="pill_platform")
    st.session_state["board_platform"] = sel_plat

    # Row 3 — Stat pill bar
    stat_pairs = NBA_STAT_CHIPS if sport == "NBA" else NFL_STAT_CHIPS
    stat_labels = [lbl for lbl, _ in stat_pairs]
    if st.session_state["board_stat"] not in stat_labels:
        st.session_state["board_stat"] = "All stats"
    sel_stat_lbl = pills_selector("Stat", stat_labels, st.session_state["board_stat"], key=f"pill_stats_{sport}")
    st.session_state["board_stat"] = sel_stat_lbl
    sel_stat_key = dict(stat_pairs).get(sel_stat_lbl, "all")

    # Row 4 — Sort / Filter pill bar
    sort_opts = ["True probability", "Best EV", "+EV only"]
    sel_sort = pills_selector("Sort", sort_opts, st.session_state["board_sort"], key="pill_sort")
    st.session_state["board_sort"] = sel_sort

    # Search box + compact Payout / Multiplier Override
    sb_col, pm_col = st.columns([2.2, 1.8], vertical_alignment="center")
    with sb_col:
        search_q = st.text_input(
            "Search players",
            value=st.session_state["board_search"],
            placeholder="Search players",
            label_visibility="collapsed",
            key="board_search_input",
        )
        st.session_state["board_search"] = search_q
    with pm_col:
        payout_choice = st.selectbox(
            "Payout / multiplier",
            options=list(PAYOUT_PRESETS.keys()),
            index=0,
            label_visibility="collapsed",
            key="board_payout_preset",
        )
    custom_override_p: Optional[float] = None
    if payout_choice == "Custom %":
        custom_override_p = st.number_input(
            "Custom hurdle % (PrizePicks / Underdog)",
            min_value=40.0,
            max_value=75.0,
            value=54.25,
            step=0.1,
            key="board_custom_hurdle_pct",
        ) / 100.0
    else:
        custom_override_p = PAYOUT_PRESETS.get(payout_choice)

    # Load live board props (no fake fallback props!)
    cards, board_status, pulled_at = build_board_props(sport, game_tuple, sel_game_id, sel_stat_key)
    if pulled_at and not st.session_state.get("odds_pulled_at"):
        st.session_state["odds_pulled_at"] = pulled_at

    # Filter by platform (+ live payout/multiplier override recalculation)
    filtered: List[Dict[str, Any]] = []
    short_preset = payout_choice.split(" (")[0] if payout_choice != "Default (PP 5-Flex 54.25% · UD 5-Std 54.93%)" else ""
    for orig_c in cards:
        c = dict(orig_c)
        if custom_override_p is not None and not str(c.get("anchor_tier", "")).startswith("Tier 3"):
            new_rows = []
            for r in c["app_rows"]:
                nr = dict(r)
                if nr["app"] in ("PrizePicks", "Underdog"):
                    nr["needs"] = custom_override_p
                    ev_new = calc_ev_pct(nr["true"], custom_override_p)
                    nr["ev"] = ev_new if ev_new is not None else -99.0
                    if short_preset:
                        nr["price"] = f"{short_preset} ({custom_override_p*100:.2f}%)"
                new_rows.append(nr)
            c["app_rows"] = new_rows
            side_rows = [r for r in new_rows if r["side"] == c["side"]]
            if side_rows:
                best_r = max(side_rows, key=lambda x: x["ev"])
                c["best_ev"] = best_r["ev"]
                c["best_app"] = best_r["app"]
                if best_r["app"] == "Kalshi":
                    c["best_app_tag"] = f"Kalshi {best_r['price']}"
                else:
                    c["best_app_tag"] = f"{best_r['app']} · {short_preset or f'{custom_override_p*100:.2f}%'}"

        if sel_plat == "Kalshi" and not c["has_kalshi"]:
            continue
        if sel_plat == "PrizePicks":
            pp_rows = [r for r in c["app_rows"] if r["app"] == "PrizePicks" and r["side"] == c["side"]]
            if pp_rows:
                c["best_ev"] = pp_rows[0]["ev"]
                c["best_app"] = "PrizePicks"
                c["best_app_tag"] = f"PrizePicks · {short_preset or '5-Flex'}"
        elif sel_plat == "Underdog":
            ud_rows = [r for r in c["app_rows"] if r["app"] == "Underdog" and r["side"] == c["side"]]
            if ud_rows:
                c["best_ev"] = ud_rows[0]["ev"]
                c["best_app"] = "Underdog"
                c["best_app_tag"] = f"Underdog · {short_preset or 'Std'}"
        elif sel_plat == "Kalshi":
            k_rows = [r for r in c["app_rows"] if r["app"] == "Kalshi" and r["side"] == c["side"]]
            if k_rows:
                c["best_ev"] = k_rows[0]["ev"]
                c["best_app"] = "Kalshi"
                c["best_app_tag"] = f"Kalshi {k_rows[0]['price']}"

        if search_q.strip():
            if search_q.strip().lower() not in c["player"].lower():
                continue
        if sel_sort == "+EV only" and c["best_ev"] <= 0:
            continue
        filtered.append(c)

    # Sort
    if sel_sort in ("Best EV", "+EV only"):
        filtered.sort(key=lambda x: (x["best_ev"], x["true_prob"]), reverse=True)
    else:
        filtered.sort(key=lambda x: (x["true_prob"], x["best_ev"]), reverse=True)

    pos_ev_count = sum(1 for x in filtered if x["best_ev"] > 0)
    ev_cls = "pos" if pos_ev_count > 0 else ""
    st.markdown(
        f'<div class="count-line">{len(filtered)} props · <span class="{ev_cls}">{pos_ev_count} +EV</span></div>',
        unsafe_allow_html=True,
    )
    kalshi_matched_cnt = sum(1 for c in cards if c.get("has_kalshi"))
    k_all_cached, _ = fetch_kalshi_markets(sport)
    k_prop_prefixes = (
        ("KXNBAPTS", "KXNBAREB", "KXNBAAST", "KXNBA3PT", "KXNBABLK", "KXNBASTL", "KXNBAPRA")
        if sport == "NBA"
        else ("KXNFLPASSYDS", "KXNFLRUSHYDS", "KXNFLRECYDS", "KXNFLREC", "KXNFLPASSATT", "KXNFLTD")
    )
    k_prop_markets = [m for m in k_all_cached if str(m.get("ticker", "")).startswith(k_prop_prefixes)]
    with st.expander(f"Feed check · {len(games)} games · {len(cards)} props · Kalshi {kalshi_matched_cnt}/{len(k_prop_markets)} matched", expanded=(len(cards) == 0)):
        st.write(f"- **The Odds API:** {games_status} ({len(games)} games, {len(cards)} props · {len(get_odds_api_keys())}/3 keys found)")
        st.write(
            f"- **Kalshi:** {kalshi_status} ({kalshi_count} single-leg markets · "
            f"**{len(k_prop_markets)}** {sport} player props · **{kalshi_matched_cnt}** matched a Board card)"
        )
        if kalshi_matched_cnt == 0 and k_prop_markets:
            samples = [f"`{m['ticker']}` — {m.get('title_raw', m['title'])}" for m in k_prop_markets[:2]]
            st.caption("Sample Kalshi player-prop markets: " + " | ".join(samples))
        elif kalshi_matched_cnt == 0 and k_all_cached:
            samples = [f"`{m['ticker']}` — {m.get('title_raw', m['title'])}" for m in k_all_cached[:2]]
            st.caption("Sample Kalshi markets (none matched prop prefixes): " + " | ".join(samples))
        st.write(f"- **SportsGameOdds:** {sgo_status} ({sgo_count} lines · {len(get_sgo_keys())}/2 keys found)")

    if not filtered:
        total_other_apps = len(cards)
        game_short_lbl = sel_game_pill.split(" · ")[0] if sel_game_pill != "All games" else "this slate"
        if sel_plat != "All apps" and total_other_apps > 0:
            empty_head = f"0 live {sel_plat} props for {game_short_lbl} right now"
            empty_sub = f"Switch to All apps to see {total_other_apps} live props."
        elif games:
            empty_head = "No live props matched this filter right now"
            empty_sub = "Tap Refresh odds above, switch to All apps / All stats, or add a prop manually on the Slip tab."
        elif get_odds_api_keys():
            empty_head = "The Odds API didn't return live games right now"
            empty_sub = f"{games_status}. Check Feed check above, tap Refresh live odds, or add a prop manually on the Slip tab."
        else:
            empty_head = "No live props loaded yet"
            empty_sub = "Connect your Odds API key in Streamlit Secrets or add a prop manually on the Slip tab."

        st.markdown(
            f"""<div style="background:{BG_CARD};border:1px dashed {BORDER_COLOR};border-radius:12px;padding:1.25rem;text-align:center;"><div style="font-size:0.95rem;font-weight:700;color:{TEXT_PRIMARY};margin-bottom:0.35rem;">{html.escape(empty_head)}</div><div style="font-size:0.82rem;color:{TEXT_MUTED};margin-bottom:0.5rem;">{html.escape(empty_sub)}</div></div>""",
            unsafe_allow_html=True,
        )
        eb1, eb2 = st.columns(2)
        with eb1:
            if st.button("Refresh live odds", use_container_width=True, key="empty_refresh"):
                build_board_props.clear()
                fetch_upcoming_games.clear()
                st.rerun()
        with eb2:
            if st.button("Add pick manually on Slip", type="primary", use_container_width=True, key="empty_to_slip"):
                st.session_state["active_tab"] = "Slip"
                st.rerun()
        return

    # Render compact ranked prop cards (cap at 45 to keep mobile snappy)
    for idx, c in enumerate(filtered[:45]):
        ev_val = c["best_ev"]
        ev_str = f"{ev_val:+.1f}% EV"
        ev_style = "prop-ev-pos" if ev_val > 0 else "prop-ev-neg"
        line_clean = f"{c['line']:.1f}".rstrip("0").rstrip(".") if c["line"] == int(c["line"]) else f"{c['line']:.1f}"
        is_kalshi_view = (sel_plat == "Kalshi")
        k_plus_str = format_kalshi_line_plus(float(c["line"]))
        if is_kalshi_view:
            headline_txt = format_kalshi_contract(c["side"], float(c["line"]), c["stat_label"])
            k_yes_p = None
            k_no_p = None
            for _r in c.get("app_rows", []):
                if _r.get("app") == "Kalshi":
                    _pt = str(_r.get("price", ""))
                    if _pt.endswith("¢"):
                        try:
                            _pv = int(round(float(_pt.replace("¢", ""))))
                            if _r.get("side") == "Over":
                                k_yes_p = _pv
                            elif _r.get("side") == "Under":
                                k_no_p = _pv
                        except Exception:
                            pass
            k_yes_lbl = f"Yes · {k_plus_str} ({k_yes_p}%)" if k_yes_p is not None else f"Yes · {k_plus_str} (--)"
            k_no_lbl = f"No · {k_plus_str} ({k_no_p}%)" if k_no_p is not None else f"No · {k_plus_str} (--)"
            kalshi_pills_html = (
                f'<div class="k-chip-row">'
                f'<span class="k-chip-yes">{html.escape(k_yes_lbl)}</span>'
                f'<span class="k-chip-no">{html.escape(k_no_lbl)}</span>'
                f'</div>'
            )
            meta_txt = f"{c['game_short']} · eq. Over/Under {line_clean} {c['stat_label']}"
        else:
            headline_txt = f"{c['side']} {line_clean} {c['stat_label']}"
            kalshi_pills_html = ""
            meta_txt = f"{c['game_short']} · {c['best_app_tag']}"

        row_l, row_r = st.columns([5.6, 0.95], vertical_alignment="center")
        with row_l:
            vol_b = '<span class="vol-badge">Volatile 0.5 line</span>' if is_volatile_half_line(c['stat_label'], float(c['line'])) else ''
            gap_b = '<span class="gap-badge">Wide gap — double-check news</span>' if float(c.get('spread_pp', 0.0)) > 5.5 else ''
            _best_h = (kalshi_breakeven(float(c['kalshi_cents'])) if (c.get('best_app') == 'Kalshi' and c.get('kalshi_cents')) else PLATFORM_HURDLES.get(c.get('best_app', ''), 0.54))
            steep_b = '<span class="steep-badge">Steep price (75%+ hurdle)</span>' if is_steep_price_volatile(c['stat_label'], float(c['line']), _best_h) else ''
            card_html = (
                f'<div class="prop-card">'
                f'<div class="prop-left">'
                f'<div class="prop-player">{html.escape(c["player"])}</div>'
                f'<div class="prop-line">{html.escape(headline_txt)}{vol_b}{gap_b}{steep_b}</div>'
                f'{kalshi_pills_html}'
                f'<div class="prop-meta">{html.escape(meta_txt)}</div>'
                f'</div>'
                f'<div class="prop-right">'
                f'<div class="prop-prob">{c["true_prob"]*100:.1f}%</div>'
                f'<div class="{ev_style}">{html.escape(ev_str)}</div>'
                f'</div>'
                f'</div>'
            )
            st.markdown(card_html, unsafe_allow_html=True)
        with row_r:
            btn_key = f"add_{idx}_{c['event_id']}_{normalize_name(c['player'])}_{c['stat_key']}_{c['line']}"
            if st.button("＋", use_container_width=True, key=btn_key, help="Send this prop straight to Slip"):
                gm_obj = next((g for g in games if g["event_id"] == c["event_id"]), None)
                pick_payload = {
                    "sport": c["sport"],
                    "event_id": c["event_id"],
                    "away_team": gm_obj["away"] if gm_obj else "",
                    "home_team": gm_obj["home"] if gm_obj else "",
                    "player": c["player"],
                    "stat_label": c["stat_label"],
                    "side": c["side"],
                    "line": float(c["line"]),
                    "platform": c["best_app"] if c["best_app"] in ("Kalshi", "PrizePicks", "Underdog") else "Kalshi",
                    "kalshi_cents": int(round(c["kalshi_cents"])) if c.get("kalshi_cents") else 52,
                    "sharp_over_odds": int(round(c["sharp_over_odds"])) if c.get("sharp_over_odds") is not None else None,
                    "sharp_under_odds": int(round(c["sharp_under_odds"])) if c.get("sharp_under_odds") is not None else None,
                    "true_over": float(c["true_over"]) if c.get("true_over") is not None else None,
                    "true_under": float(c["true_under"]) if c.get("true_under") is not None else None,
                    "anchor_tier": c["anchor_tier"],
                    "spread_pp": float(c.get("spread_pp", 0.0)),
                    "agreement": c.get("agreement", "High agreement"),
                    "sources": c.get("sources", []),
                    "auto_load_logs": True,
                }
                st.session_state["prefill_pick"] = dict(pick_payload)
                st.session_state["active_board_pick"] = dict(pick_payload)
                st.session_state["active_tab"] = "Slip"
                st.rerun()

        # Expandable detail drawer inside each card
        with st.expander("View prices & books", expanded=False):
            if is_volatile_half_line(c["stat_label"], float(c["line"])):
                st.warning("Volatile 0.5 line — confirm the real multiplier inside PrizePicks or Underdog before betting.")
            if float(c.get("spread_pp", 0.0)) > 5.5:
                st.warning(f"Wide gap — double-check news ({c['spread_pp']:.1f} pp spread between books). Check injuries and starting lineups before betting.")
            # App prices table
            hdr_line_note = f"{k_plus_str} (eq. O/U {line_clean})" if is_kalshi_view else line_clean
            app_html = [
                f'<div class="detail-title"><span>App prices at {html.escape(hdr_line_note)}</span></div>',
                '<table class="prophq-tbl"><thead><tr><th>App</th><th class="num">Price</th><th class="num">Needs</th><th class="num">True</th><th class="num">EV</th></tr></thead><tbody>',
            ]
            for r in c["app_rows"]:
                ev_cls_td = "ev-pos" if r["ev"] > 0 else "ev-neg"
                disp_app_lbl = (
                    f"Kalshi {format_kalshi_contract(r['side'], float(c['line']))}"
                    if r.get("app") == "Kalshi"
                    else r["label"]
                )
                app_html.append(
                    f"<tr>"
                    f"<td>{html.escape(disp_app_lbl)}</td>"
                    f'<td class="num">{html.escape(str(r["price"]))}</td>'
                    f'<td class="num">{r["needs"]*100:.1f}%</td>'
                    f'<td class="num">{r["true"]*100:.1f}%</td>'
                    f'<td class="{ev_cls_td}">{r["ev"]:+.1f}%</td>'
                    f"</tr>"
                )
            app_html.append("</tbody></table>")

            # Sources comparison table + PropsEdge-style Book-Price Spread Dot Bar
            kalshi_ov_c = None
            for _r in c.get("app_rows", []):
                if _r.get("app") == "Kalshi" and _r.get("side") == "Over" and str(_r.get("price", "")).endswith("¢"):
                    try:
                        kalshi_ov_c = float(str(_r["price"]).replace("¢", ""))
                    except Exception:
                        kalshi_ov_c = None
            dotbar_html = render_book_spread_dotbar_html(
                c.get("sources", []),
                float(c.get("true_over", 0.5)),
                c.get("agreement", "High agreement"),
                kalshi_over_cents=kalshi_ov_c,
            )
            if dotbar_html:
                app_html.append(dotbar_html)
            ag_cls = "agree-high" if c["agreement"] == "High agreement" else "agree-split"
            app_html.append(
                f'<div class="detail-title"><span>Sources</span><span class="{ag_cls}">{html.escape(c["agreement"])}</span></div>'
            )
            app_html.append(
                '<table class="prophq-tbl"><thead><tr><th>Source</th><th class="num">Over</th><th class="num">Under</th><th class="num">Over chance</th></tr></thead><tbody>'
            )
            for s in c["sources"]:
                app_html.append(
                    f"<tr>"
                    f"<td>{html.escape(s['source'])}</td>"
                    f'<td class="num">{html.escape(fmt_american(s["over"]))}</td>'
                    f'<td class="num">{html.escape(fmt_american(s["under"]))}</td>'
                    f'<td class="num">{s["over_chance"]*100:.1f}%</td>'
                    f"</tr>"
                )
            app_html.append("</tbody></table>")
            st.markdown("".join(app_html), unsafe_allow_html=True)

    st.markdown(
        '<div class="disc-note"><strong>Discipline check:</strong> Straight single props are usually softer than correlated multi-leg combos. For a $20 bankroll, stick to flat tiny stakes ($0.50–$1.00).</div>',
        unsafe_allow_html=True,
    )
    with st.expander("How the numbers work", expanded=False):
        st.write(
            "- **True %** removes the sportsbook fee (vig) from two-way Over/Under odds using the Power method. "
            "When Pinnacle has the exact line, we trust it first; otherwise we average available books.\n"
            "- **Needs %** is the win rate you need to break even after fees "
            "(Kalshi taker fee is `0.07 × C × P × (1 − P)`, often rounded up to the next cent on 1-contract retail orders; resting maker fees are `0` or `0.0175 × C × P × (1 − P)` on listed series. PrizePicks 5-Pick Flex uses multi-tier payout math = **54.25%**; Underdog 5-Pick Std = **54.93%**; Power = `1/payout^(1/n)`).\n"
            "- **EV %** shows your expected return on each dollar risked: positive (`+EV`) means the true chance beats the price."
        )


# =============================================================================
# TAB 2: SLIP (FULL v2.3 ANALYSIS WORKBENCH + AUTO-RESET FIX)
# =============================================================================

def render_slip_tab(games: List[Dict[str, Any]]) -> None:
    sport = st.session_state["sport"]
    # One-shot jump flag from Board '+' (clears stale widget selections ONCE on arrival)
    just_jumped = st.session_state.pop("prefill_pick", None)
    if just_jumped:
        st.session_state["active_board_pick"] = dict(just_jumped)
        # Clear stale matchup/player/stat/side/plat widget keys so the newly tapped pick displays immediately
        ev_k = f"{sport}_{just_jumped.get('event_id', '')}"
        p_norm_j = normalize_name(just_jumped.get("player", ""))
        for stale_k in (
            f"slip_matchup_{sport}",
            f"slip_player_opt_{ev_k}",
            f"slip_stat_{ev_k}",
            f"slip_side_{ev_k}_{p_norm_j}",
            f"slip_plat_{ev_k}",
            f"slip_kcents_{ev_k}",
        ):
            st.session_state.pop(stale_k, None)
    # Persistent pick context across reruns so Line, Side, and Sharp Odds never reset to 0.00 / MISSING DATA
    prefill = st.session_state.get("active_board_pick")
    if prefill and prefill.get("sport") != sport:
        prefill = None

    # Matchup dropdown (live from The Odds API + manual fallback)
    matchup_options = [g["label"] for g in games] + ["Enter matchup manually"]
    default_matchup_idx = 0
    if prefill and prefill.get("event_id"):
        for idx, g in enumerate(games):
            if g["event_id"] == prefill["event_id"]:
                default_matchup_idx = idx
                break

    col_m, col_pl, col_st = st.columns([2.2, 1.8, 1.4])
    with col_m:
        sel_matchup_label = st.selectbox(
            "Matchup",
            options=matchup_options,
            index=default_matchup_idx,
            key=f"slip_matchup_{sport}",
        )

    sel_game = next((g for g in games if g["label"] == sel_matchup_label), None)
    active_event_id = sel_game["event_id"] if sel_game else f"manual_{sport}"
    active_key = f"{sport}_{active_event_id}"

    # v2.8 Bug Fix: robustly initialize Step 3 game environment on matchup change OR missing keys
    def_home = (sel_game["home"] if (sel_game and sel_game.get("home")) else "") or (
        prefill.get("home_team", "") if (prefill and prefill.get("event_id") == active_event_id) else ""
    )
    def_spread = (
        float(sel_game["spread_home"])
        if (sel_game and sel_game.get("spread_home") is not None)
        else 0.0
    )
    def_total = (
        float(sel_game["total"])
        if (sel_game and sel_game.get("total") is not None)
        else 0.0
    )
    if st.session_state.get("last_matchup_key") != active_key:
        st.session_state["last_matchup_key"] = active_key
        st.session_state[f"home_team_{active_key}"] = def_home
        st.session_state[f"spread_{active_key}"] = def_spread
        st.session_state[f"total_{active_key}"] = def_total
        st.session_state[f"b2b_{active_key}"] = False
    else:
        if not st.session_state.get(f"home_team_{active_key}") and def_home:
            st.session_state[f"home_team_{active_key}"] = def_home
        if f"spread_{active_key}" not in st.session_state or st.session_state.get(f"spread_{active_key}") is None:
            st.session_state[f"spread_{active_key}"] = def_spread
        if f"total_{active_key}" not in st.session_state or st.session_state.get(f"total_{active_key}") is None:
            st.session_state[f"total_{active_key}"] = def_total

    # Live player dropdown filtered strictly to the two teams in this matchup
    roster_players: List[str] = []
    if sel_game:
        roster_players = get_matchup_players(sport, sel_game["away"], sel_game["home"])
    player_options = roster_players + ["Type player name manually"]
    if prefill and prefill.get("player") and prefill["player"] not in player_options:
        player_options.insert(0, prefill["player"])

    default_p_idx = 0
    if prefill and prefill.get("player") in player_options:
        default_p_idx = player_options.index(prefill["player"])

    with col_pl:
        picked_player_opt = st.selectbox(
            "Player",
            options=player_options,
            index=default_p_idx,
            key=f"slip_player_opt_{active_key}",
        )
        if picked_player_opt == "Type player name manually":
            player_name = st.text_input("Type player name", value=prefill.get("player", "") if prefill else "", key=f"slip_player_manual_{active_key}")
        else:
            player_name = picked_player_opt

    stat_choices = [lbl for lbl, _ in (NBA_STAT_CHIPS if sport == "NBA" else NFL_STAT_CHIPS) if lbl != "All stats"]
    default_stat_idx = 0
    if prefill and prefill.get("stat_label") in stat_choices:
        default_stat_idx = stat_choices.index(prefill["stat_label"])

    with col_st:
        stat_label = st.selectbox("Stat", options=stat_choices, index=default_stat_idx, key=f"slip_stat_{active_key}")

    # Auto-snap player's REAL posted line from The Odds API when Matchup + Player + Stat selected
    matched_note = ""
    matched_line: Optional[float] = None
    matched_over_odds: Optional[float] = None
    matched_under_odds: Optional[float] = None
    matched_source = "Missing"

    if prefill and prefill.get("player") == player_name and prefill.get("stat_label") == stat_label:
        matched_line = float(prefill["line"])
        matched_over_odds = prefill.get("sharp_over_odds")
        matched_under_odds = prefill.get("sharp_under_odds")
        matched_source = prefill.get("anchor_tier", "Board match")
        matched_note = f"Loaded from Board: **{matched_line:g}** ({matched_source})"
    elif sel_game and player_name and stat_label in LABEL_TO_MARKET:
        mkey = LABEL_TO_MARKET[stat_label]
        bks, _ = fetch_event_props(sport, sel_game["event_id"], (mkey,))
        pnorm = normalize_name(player_name)
        sorted_bks = sorted(
            bks,
            key=lambda b: SHARP_PRIORITY.index(b.get("key", "")) if b.get("key", "") in SHARP_PRIORITY else 99,
        )
        for bk in sorted_bks:
            bname = BOOKMAKER_LABELS.get(str(bk.get("key", "")).lower(), str(bk.get("key", "")))
            for mk in bk.get("markets", []) or []:
                if mk.get("key") != mkey:
                    continue
                found_pts: Dict[float, Dict[str, float]] = {}
                for out in mk.get("outcomes", []) or []:
                    if normalize_name(str(out.get("description", ""))) == pnorm:
                        pt = out.get("point")
                        pr = out.get("price")
                        sd = str(out.get("name", "")).lower()
                        if pt is not None and pr is not None and sd in ("over", "under"):
                            found_pts.setdefault(float(pt), {})[sd] = float(pr)
                for pt_val, sides in found_pts.items():
                    matched_line = pt_val
                    matched_over_odds = sides.get("over")
                    matched_under_odds = sides.get("under")
                    matched_source = bname
                    matched_note = f"Matched {bname} line: **{pt_val:g}**"
                    break
            if matched_line is not None:
                break
        if matched_line is None:
            matched_note = "No exact line auto-found — enter the real line & odds in Step 1 below."

    if matched_note:
        st.caption(matched_note)

    # Row: Side, Line, Platform, Price/Hurdle
    c_side, c_line, c_plat, c_price = st.columns([1.0, 1.1, 1.3, 1.4])
    side_idx = 1 if (prefill and prefill.get("side") == "Under") else 0
    with c_side:
        side = st.selectbox("Side", ["Over", "Under"], index=side_idx, key=f"slip_side_{active_key}_{normalize_name(player_name)}")
    with c_line:
        line_default = matched_line if matched_line is not None else 0.0
        prop_line = st.number_input(
            "Line",
            min_value=0.0,
            max_value=500.0,
            value=float(line_default),
            step=0.5,
            key=f"slip_line_{active_key}_{normalize_name(player_name)}_{stat_label}_{line_default}",
        )
    plat_list = ["Kalshi", "PrizePicks", "Underdog"]
    plat_idx = plat_list.index(prefill["platform"]) if (prefill and prefill.get("platform") in plat_list) else 0
    with c_plat:
        platform = st.selectbox("Platform", plat_list, index=plat_idx, key=f"slip_plat_{active_key}")
    with c_price:
        if platform == "Kalshi":
            k_def = int(prefill["kalshi_cents"]) if (prefill and prefill.get("kalshi_cents")) else 52
            kalshi_cents = st.number_input("Ask (¢)", min_value=1, max_value=99, value=k_def, step=1, key=f"slip_kcents_{active_key}")
            hurdle_p = kalshi_breakeven(kalshi_cents)
            raw_fee_c = kalshi_taker_fee(kalshi_cents / 100.0) * 100.0
            rnd_fee_c = math.ceil(raw_fee_c)
            platform_price_txt = f"{kalshi_cents}¢ (+{raw_fee_c:.2f}¢ taker fee)"
            st.caption(f"Kalshi fee: **{raw_fee_c:.2f}¢** taker (rounds to **{rnd_fee_c}¢** on 1-contract whole-cent displays). Resting maker fee: **0¢** or **{0.0175*(kalshi_cents/100.0)*(1-kalshi_cents/100.0)*100:.2f}¢** on listed series.")
        elif platform == "PrizePicks":
            pp_opts = {
                "6-Pick Flex 25x/2x/0.4x (54.21%)": 0.5421,
                "5-Pick Flex 10x/2x/0.4x (54.25%)": 0.5425,
                "6-Pick Power 37.5x (54.66%)": 0.5466,
                "5-Pick Power 20x (54.93%)": 0.5493,
                "3-Pick Power 6x / 4-Flex (55.03%)": 0.5503,
                "4-Pick Power 10x (56.23%)": 0.5623,
                "2-Pick Power 3x / 3-Flex (57.74%)": 0.5774,
                "Custom %": -1.0,
            }
            pp_mode = st.selectbox("Payout type", list(pp_opts.keys()), key=f"slip_ppmode_{active_key}")
            if pp_opts[pp_mode] > 0:
                hurdle_p = pp_opts[pp_mode]
            else:
                hurdle_p = st.number_input("Custom %", 40.0, 75.0, 54.25, 0.1, key=f"slip_ppcust_{active_key}") / 100.0
            platform_price_txt = f"{hurdle_p*100:.2f}%"
        else:
            ud_opts = {
                "5-Pick Standard 20x (54.93%)": 0.5493,
                "3-Pick Power 6x (55.03%)": 0.5503,
                "4-Pick Power 10x (56.23%)": 0.5623,
                "2-Pick Power 3x (57.74%)": 0.5774,
                "Custom %": -1.0,
            }
            ud_mode = st.selectbox("Payout type", list(ud_opts.keys()), key=f"slip_udmode_{active_key}")
            if ud_opts[ud_mode] > 0:
                hurdle_p = ud_opts[ud_mode]
            else:
                hurdle_p = st.number_input("Custom %", 40.0, 75.0, 54.93, 0.1, key=f"slip_udcust_{active_key}") / 100.0
            platform_price_txt = f"{hurdle_p*100:.2f}%"

    # 1-Tap Goblin/Demon Multiplier Override (computes 1 / multiplier directly)
    _gm_c1, _gm_c2 = st.columns([1.4, 2.8], vertical_alignment="center")
    with _gm_c1:
        line_mult_override = st.number_input(
            "Line Multiplier (Goblin/Demon override, optional)",
            min_value=0.0,
            max_value=50.0,
            value=0.0,
            step=0.01,
            format="%.2f",
            key=f"slip_lmult_{active_key}",
            help="Leave 0.00 to use your preset. Enter real multiplier (e.g., 1.52, 1.69, 2.33) to set Hurdle = 1 / multiplier.",
        )
    with _gm_c2:
        if line_mult_override and line_mult_override > 1.0:
            hurdle_p = min(0.99, 1.0 / float(line_mult_override))
            platform_price_txt = f"{line_mult_override:.2f}× override ({hurdle_p*100:.2f}%)"
            st.caption(f"Live override active: **{line_mult_override:.2f}×** → break-even hurdle **{hurdle_p*100:.2f}%** (1 ÷ {line_mult_override:.2f}).")
        else:
            st.caption("Leave at **0.00** to use the preset hurdle above, or type a real Goblin/Demon multiplier (e.g., `1.52`, `1.69`, `2.33`).")

    # -------------------------------------------------------------------------
    # STEP 1 — SHARP ODDS & LINE MOVEMENT (Manual entry always available!)
    # -------------------------------------------------------------------------
    anchor_tier_sel = "Auto (from live APIs)"
    sharp_prob_over: Optional[float] = None
    sharp_source_used = "Missing"
    line_shift_note = ""
    sharp_over_val: Optional[int] = None
    sharp_under_val: Optional[int] = None

    with st.expander("Step 1 · Sharp Odds & Line Movement (60% weight)", expanded=(matched_line is None)):
        s1a, s1b = st.columns(2)
        with s1a:
            anchor_tier_sel = st.selectbox(
                "Anchor Tier",
                [
                    "Auto (from live APIs)",
                    "Tier 1 (Pinnacle)",
                    "Tier 2 (DK + FD / 2+ books backup)",
                    "Tier 3 (Missing)",
                ],
                key=f"s1_tier_{active_key}",
            )
        with s1b:
            src_dropdown = st.selectbox(
                "Odds source",
                [
                    "Auto (The Odds API)",
                    "Betwatch.io",
                    "WagerWise",
                    "PropCruncher",
                    "OddsPortal",
                    "SportsGameOdds",
                    "Manual",
                ],
                key=f"s1_src_{active_key}",
            )

        s1c, s1d, s1e = st.columns(3)
        with s1c:
            sharp_line_in = st.number_input(
                "Sharp Line",
                min_value=0.0,
                max_value=500.0,
                value=float(prop_line),
                step=0.5,
                key=f"s1_line_{active_key}_{normalize_name(player_name)}_{stat_label}_{prop_line}",
            )
        with s1d:
            ov_def = int(round(matched_over_odds)) if matched_over_odds is not None else 0
            sharp_over_in = st.number_input(
                "Over Odds (e.g. -112)",
                min_value=-2000,
                max_value=2000,
                value=ov_def,
                step=1,
                key=f"s1_ov_{active_key}_{normalize_name(player_name)}_{stat_label}_{ov_def}",
            )
        with s1e:
            un_def = int(round(matched_under_odds)) if matched_under_odds is not None else 0
            sharp_under_in = st.number_input(
                "Under Odds (e.g. -108)",
                min_value=-2000,
                max_value=2000,
                value=un_def,
                step=1,
                key=f"s1_un_{active_key}_{normalize_name(player_name)}_{stat_label}_{un_def}",
            )

        if sharp_over_in != 0 and sharp_under_in != 0 and anchor_tier_sel != "Tier 3 (Missing)":
            raw_ov = american_to_implied(sharp_over_in)
            raw_un = american_to_implied(sharp_under_in)
            if raw_ov and raw_un:
                f_ov, f_un = power_devig(raw_ov, raw_un)
                sharp_prob_over = f_ov
                sharp_over_val = int(sharp_over_in)
                sharp_under_val = int(sharp_under_in)
                sharp_source_used = src_dropdown if src_dropdown != "Auto (The Odds API)" else matched_source
                st.success(f"Stripped fair chances — **Over: {f_ov*100:.1f}%** · **Under: {f_un*100:.1f}%** ({sharp_source_used})")
        elif (
            prefill
            and prefill.get("player") == player_name
            and prefill.get("stat_label") == stat_label
            and prefill.get("true_over") is not None
            and anchor_tier_sel != "Tier 3 (Missing)"
        ):
            sharp_prob_over = float(prefill["true_over"])
            sharp_source_used = prefill.get("anchor_tier", "Board match")
            st.success(f"Preserved Board fair chances — **Over: {sharp_prob_over*100:.1f}%** · **Under: {(1.0 - sharp_prob_over)*100:.1f}%** ({sharp_source_used})")
        if (
            sharp_prob_over is not None
            and prefill
            and prefill.get("player") == player_name
            and prefill.get("stat_label") == stat_label
            and prefill.get("sources")
        ):
            _k_ov = float(prefill["kalshi_cents"]) if (platform == "Kalshi" and side == "Over" and prefill.get("kalshi_cents")) else None
            st.markdown(
                render_book_spread_dotbar_html(
                    prefill.get("sources", []),
                    float(sharp_prob_over),
                    prefill.get("agreement", "High agreement"),
                    kalshi_over_cents=_k_ov,
                ),
                unsafe_allow_html=True,
            )
        else:
            st.info("Enter both **Over Odds** and **Under Odds** (non-zero) to calculate the sharp fair price.")

        # Flag line mismatches and whole-number push risk
        if sharp_line_in > 0 and prop_line > 0 and abs(sharp_line_in - prop_line) >= 0.5:
            st.warning(f"Line mismatch: Platform line ({prop_line:g}) vs. Sharp line ({sharp_line_in:g}).")
        if prop_line > 0 and abs(prop_line - round(prop_line)) < 1e-6:
            st.caption("Whole-number line: tie pushes are possible.")

        # Opening line / movement tracker
        op1, op2 = st.columns(2)
        with op1:
            open_line = st.number_input("Opening Line (optional)", min_value=0.0, max_value=500.0, value=0.0, step=0.5, key=f"s1_opline_{active_key}")
        with op2:
            open_odds = st.number_input("Opening Odds (optional)", min_value=-2000, max_value=2000, value=0, step=1, key=f"s1_opodds_{active_key}")
        if open_line > 0 and prop_line > 0:
            diff = prop_line - open_line
            line_shift_note = f"Line moved {open_line:g} → {prop_line:g} ({diff:+.1f})"
            st.caption(line_shift_note)
        if open_odds != 0 and sharp_over_in != 0:
            st.caption(f"Odds shift (Over): {fmt_american(open_odds)} → {fmt_american(sharp_over_in)}")

    # -------------------------------------------------------------------------
    # STEP 2 — ROLE & OPPORTUNITY FLOOR + CIRCLES OFF HELPER
    # -------------------------------------------------------------------------
    role_adj = 0.0
    player_stat_key = f"{active_key}_{normalize_name(player_name)}_{stat_label}"
    loaded_logs_key = f"nba_logs_{player_stat_key}"

    # Auto-load player game logs when arriving from Board '+' (cached & guarded once per player+stat)
    if prefill and prefill.get("auto_load_logs") and player_name and prefill.get("player") == player_name and prefill.get("stat_label") == stat_label:
        aw_tm = prefill.get("away_team") or (sel_game["away"] if sel_game else "")
        hm_tm = prefill.get("home_team") or (sel_game["home"] if sel_game else "")
        with st.spinner(f"Loading recent logs for {player_name}..."):
            _auto_load_player_logs_into_state(
                sport=sport,
                active_key=active_key,
                player_name=player_name,
                stat_label=stat_label,
                prop_line=prop_line,
                away_team=aw_tm,
                home_team=hm_tm,
                force=False,
            )
        if isinstance(st.session_state.get("active_board_pick"), dict):
            st.session_state["active_board_pick"]["auto_load_logs"] = False

    loaded_logs = st.session_state.get(loaded_logs_key)
    loaded_msg = st.session_state.get(f"nba_logs_msg_{player_stat_key}", "")

    with st.expander("Step 2 · Role, Opportunity & Circles Off Projection (25% weight)", expanded=False):
        if sport == "NBA":
            st.caption("Floor check: ≥24 MPG. Excludes injury-shortened exits (<8 min). Always anchor to no-vig sharp odds first — treat hot/cold streaks as small nudges only, never stand-alone hit-rate claims.")
            if player_name and st.button("Pull free NBA last-10 & season logs", key=f"pull_nba_{player_stat_key}"):
                aw_tm = sel_game["away"] if sel_game else ""
                hm_tm = sel_game["home"] if sel_game else ""
                info, msg = fetch_nba_last10_avg(player_name, stat_label, aw_tm, hm_tm)
                st.session_state[f"nba_logs_msg_{player_stat_key}"] = msg
                loaded_msg = msg
                if info:
                    st.session_state[loaded_logs_key] = info
                    loaded_logs = info
                    # Pre-fill Step 2 Circles Off inputs with real player logs
                    st.session_state[f"co_m10_{player_stat_key}"] = round(float(info["l10_min"]), 1)
                    st.session_state[f"co_mszn_{player_stat_key}"] = round(float(info["szn_min"]), 1)
                    st.session_state[f"co_v10_{player_stat_key}"] = round(float(info.get("vol_l10", 0.0)), 2)
                    st.session_state[f"co_vszn_{player_stat_key}"] = round(float(info.get("vol_szn", 0.0)), 2)
                    # Pre-fill Step 4 projection with blended mean & real SD
                    blended_mean = round(0.5 * float(info["l10_mean"]) + 0.5 * float(info["szn_mean"]), 2)
                    st.session_state[f"s4_mean_{player_stat_key}_{prop_line}"] = blended_mean
                    if float(info.get("l10_sd", 0.0)) > 0:
                        st.session_state[f"s4_sd_{player_stat_key}"] = round(max(0.5, float(info["l10_sd"])), 1)
                else:
                    st.session_state.pop(loaded_logs_key, None)
                    loaded_logs = None

            if loaded_logs:
                st.success(
                    f"{loaded_msg} — L10 avg: **{loaded_logs['l10_mean']:.1f}** · "
                    f"Season avg: **{loaded_logs['szn_mean']:.1f}** · "
                    f"L10 min: **{loaded_logs['l10_min']:.1f}** · "
                    f"Season min: **{loaded_logs['szn_min']:.1f}**"
                )
                if loaded_logs.get("l10_vals"):
                    st.markdown(
                        render_l10_bars_and_sparkline_html(
                            loaded_logs["l10_vals"],
                            float(prop_line),
                            vol_vals=loaded_logs.get("l10_min_vals"),
                            vol_label="Minutes",
                        ),
                        unsafe_allow_html=True,
                    )
            elif loaded_msg:
                st.warning(f"{loaded_msg} — enter numbers manually below.")
            else:
                st.caption("Default placeholder — pull logs or enter manually.")

            def_m10 = round(float(loaded_logs["l10_min"]), 1) if loaded_logs else 30.0
            def_mszn = round(float(loaded_logs["szn_min"]), 1) if loaded_logs else 29.0
            def_v10 = round(float(loaded_logs.get("vol_l10", 0.50)), 2) if loaded_logs else 0.50
            def_vszn = round(float(loaded_logs.get("vol_szn", 0.48)), 2) if loaded_logs else 0.48

            co1, co2 = st.columns(2)
            with co1:
                min_l10 = st.number_input("Minutes (Last 10 avg)", 0.0, 48.0, def_m10, 0.5, key=f"co_m10_{player_stat_key}")
                min_szn = st.number_input("Minutes (Season avg)", 0.0, 48.0, def_mszn, 0.5, key=f"co_mszn_{player_stat_key}")
                min_ctx = st.selectbox("Game minute adjustment", ["Auto (spread-scaled blowout)", "Normal (0 min)", "Tight game (+2 min)"], key=f"co_ctx_{active_key}")
            with co2:
                scorer_out = st.checkbox("Leading scorer out 5+ games (+1.7 min / +11% shots/min / +2.3 pts hint)", key=f"co_out_{active_key}")
                vol_l10 = st.number_input("2PA+3PA per min (L10)", 0.0, 2.0, def_v10, 0.02, key=f"co_v10_{player_stat_key}")
                vol_szn = st.number_input("2PA+3PA per min (Season)", 0.0, 2.0, def_vszn, 0.02, key=f"co_vszn_{player_stat_key}")

            # Single clean recency method (smooth exponential decay when L10 logs loaded, no double-counting)
            _l10_m = loaded_logs.get("l10_min_vals") if isinstance(loaded_logs, dict) else None
            adj_min = exp_decay_mean(_l10_m, 0.88) if _l10_m else min_l10
            if "Tight" in min_ctx:
                adj_min += 2.0
            elif "Auto" in min_ctx:
                _sp_cur = abs(float(st.session_state.get(f"spread_{active_key}", 0.0) or 0.0))
                if _sp_cur > 0.0:
                    _pb, _cut = spread_scaled_blowout_cut(_sp_cur)
                    adj_min = max(0.0, adj_min - _cut)
            if scorer_out:
                adj_min += 1.7
            blend_vol = 0.50 * vol_l10 + 0.50 * vol_szn
            if scorer_out:
                blend_vol *= 1.11
            st.caption(
                f"Circles Off blend — **Projected Minutes: {adj_min:.1f}** (75/25 blend) · "
                f"**Shot rate: {blend_vol:.2f}/min** (50/50 blend; zero weight on hot last-10 shooting streaks — 3P% carries over only ~10%; cushion: 100 2s / 200 3s / 25 FTs)."
            )
            role_adj = st.slider("Role / Opportunity adjustment (%)", -5.0, 5.0, 0.0, 0.5, key=f"s2_adj_{active_key}")
        else:
            st.caption("NFL floors: QB ≥25 attempts · RB ≥10 carries · WR/TE ≥4 targets. Track snap share, routes, target share, TPRR, and red-zone looks.")
            if player_name and st.button("Pull free NFL last-10 & season logs", key=f"pull_nfl_{player_stat_key}"):
                loaded_logs, loaded_msg = _auto_load_player_logs_into_state(
                    sport="NFL",
                    active_key=active_key,
                    player_name=player_name,
                    stat_label=stat_label,
                    prop_line=prop_line,
                    force=True,
                )
            if loaded_logs:
                st.success(
                    f"{loaded_msg} — L10 avg: **{loaded_logs['l10_mean']:.1f}** · "
                    f"Season avg: **{loaded_logs['szn_mean']:.1f}**"
                )
                if loaded_logs.get("l10_vals"):
                    st.markdown(
                        render_l10_bars_and_sparkline_html(
                            loaded_logs["l10_vals"],
                            float(prop_line),
                            vol_vals=loaded_logs.get("l10_vals"),
                            vol_label=stat_label,
                        ),
                        unsafe_allow_html=True,
                    )
            elif loaded_msg:
                st.info(f"{loaded_msg} — you can still enter numbers manually in Step 4.")
            st.text_input("Role notes (snaps / routes / targets / red zone)", key=f"s2_nfl_notes_{active_key}")
            role_adj = st.slider("Role / Opportunity adjustment (%)", -5.0, 5.0, 0.0, 0.5, key=f"s2_adj_nfl_{active_key}")

    # -------------------------------------------------------------------------
    # STEP 3 — GAME ENVIRONMENT & SCRIPT FILTERS (auto-reset on matchup change!)
    # -------------------------------------------------------------------------
    env_adj = 0.0
    wind_note = ""
    with st.expander("Step 3 · Game Environment & Script Filters (15% weight)", expanded=False):
        e1, e2, e3 = st.columns(3)
        with e1:
            home_team_val = st.text_input("Home team", key=f"home_team_{active_key}")
        with e2:
            spread_val = st.number_input("Home team spread", -30.0, 30.0, step=0.5, key=f"spread_{active_key}")
        with e3:
            total_val = st.number_input("Game total (O/U)", 0.0, 270.0, step=0.5, key=f"total_{active_key}")

        if total_val > 0.0:
            implied_home = (total_val / 2.0) - (spread_val / 2.0)
            implied_away = (total_val / 2.0) + (spread_val / 2.0)
            st.caption(
                f"Implied team totals — Home: **{implied_home:.1f}** · Away: **{implied_away:.1f}**"
                + (" (NFL avg ~22.5)" if sport == "NFL" else "")
            )
        else:
            st.caption("Live spread/total not posted yet (showing **Missing**). Enter them manually above to see implied team totals.")

        if sport == "NFL":
            if home_team_val:
                ws, is_dome, wstatus = fetch_stadium_wind(home_team_val)
                wind_note = wstatus
                st.caption(
                    f"Live stadium weather: **{wstatus}**"
                    + (" · Heavy wind (15+ mph)!" if (ws is not None and ws >= 15.0 and not is_dome) else "")
                )
            else:
                st.caption("Live stadium weather: **Missing** (enter Home team above to pull wind/dome status).")
            _ol_col, _df_col = st.columns(2)
            with _ol_col:
                ol_out = st.selectbox(
                    "O-Line Out:",
                    ["None", "Tackle (LT/RT)", "Center (C)", "Guard (LG/RG)", "2+ Starters"],
                    key=f"s3_ol_out_{active_key}",
                )
            with _df_col:
                def_funnel = st.selectbox(
                    "Defense Funnel:",
                    [
                        "Neutral",
                        "Pass funnel (strong run D / soft pass D)",
                        "Run funnel (strong pass D / soft run D)",
                    ],
                    key=f"s3_funnel_{active_key}",
                )
            _ol_notes = {
                "Tackle (LT/RT)": "Faster edge pressure: Pass Yds & deep shots lean slightly Under; quick checkdowns & mobile QB scrambles lean slightly Over. Don't double-count what sharp books already priced in.",
                "Center (C)": "Blitz & protection-call disruption: Pass Yds & TD efficiency lean slightly Under. Don't double-count what sharp books already priced in.",
                "Guard (LG/RG)": "Smallest QB impact; interior push & RB rushing are affected more. Don't double-count what sharp books already priced in.",
                "2+ Starters": "Quick-game / max-protect script: TE & RB routes can dip and explosive plays shrink. Don't double-count what sharp books already priced in.",
            }
            if ol_out in _ol_notes:
                st.caption(f"**O-Line ({ol_out}):** {_ol_notes[ol_out]}")
            if def_funnel != "Neutral":
                st.caption(f"**{def_funnel}:** Check per-play efficiency (YPA, YPC, pressure rate, EPA/play) instead of raw total yards allowed — keep adjustments modest (±1% to ±5%).")
            st.text_input("Defense vs position / O-line notes", key=f"s3_nfl_def_{active_key}")
            if total_val > 0.0 and abs(spread_val) >= 3.0:
                _p_bl, _m_cut = spread_scaled_blowout_cut(abs(spread_val))
                if abs(spread_val) >= 11.5:
                    st.warning(f"Spread-scaled blowout risk: ~**{_p_bl*100:.0f}%** chance → ~**−{_m_cut:.1f} min** expected cut (don't double-count what sharp lines already price in).")
                else:
                    st.caption(f"Spread-scaled blowout estimate: ~**{_p_bl*100:.0f}%** chance → ~**−{_m_cut:.1f} min** expected cut (sharp lines already price much of this in).")
        else:
            b2b = st.checkbox("Back-to-back game (0 days rest)", key=f"b2b_{active_key}")
            if total_val > 0.0 and abs(spread_val) >= 3.0:
                _p_bl, _m_cut = spread_scaled_blowout_cut(abs(spread_val))
                if abs(spread_val) >= 11.5:
                    st.warning(f"Spread-scaled blowout risk: ~**{_p_bl*100:.0f}%** chance → ~**−{_m_cut:.1f} min** expected cut (don't double-count what sharp lines already price in).")
                else:
                    st.caption(f"Spread-scaled blowout estimate: ~**{_p_bl*100:.0f}%** chance → ~**−{_m_cut:.1f} min** expected cut (sharp lines already price much of this in).")
            if b2b:
                st.caption("Fatigue flag: back-to-back (0 days rest).")

        env_adj = st.slider("Environment adjustment (modest, no double-counting Pinnacle) (%)", -5.0, 5.0, 0.0, 0.5, key=f"s3_adj_{active_key}")

    # -------------------------------------------------------------------------
    # STEP 4 — DISTRIBUTION, MEAN VS MEDIAN & ALTERNATE-LINE LADDER
    # -------------------------------------------------------------------------
    proj_over_prob: Optional[float] = None
    proj_is_real = False
    uncertainty_driver = "Volume-driven"
    with st.expander("Step 4 · Distribution Sanity Check & Alternate-Line Ladder", expanded=False):
        recency_mode = st.radio(
            "Recency weighting (one method only — zero double-counting)",
            ["Exponential decay (0.88)", "50/50 Last 10 + Season"],
            horizontal=True,
            key=f"s4_rec_{active_key}",
        )
        if loaded_logs:
            _l10_v = loaded_logs.get("l10_vals") or []
            if recency_mode.startswith("Exponential") and _l10_v:
                default_mean = round(exp_decay_mean(_l10_v, 0.88), 2)
                st.caption(f"Mean pre-filled from {loaded_logs.get('source', 'logs')} using smooth **0.88 exponential decay** (single recency method).")
            else:
                default_mean = round(0.5 * float(loaded_logs["l10_mean"]) + 0.5 * float(loaded_logs["szn_mean"]), 2)
                st.caption(f"Mean pre-filled from {loaded_logs.get('source', 'logs')} using **50/50 Last 10 + Season** (single recency method).")
        else:
            default_mean = 0.0
            st.caption("Leave Mean at **0.00** (or pull player logs in Step 2) to skip Market Sanity Check, or enter your own projection below.")

        d1, d2 = st.columns(2)
        with d1:
            proj_mean = st.number_input(
                "Your projected average (Mean)",
                0.0,
                450.0,
                value=float(default_mean),
                step=0.25,
                key=f"s4_mean_{player_stat_key}_{prop_line}_{recency_mode[:4]}",
            )
        with d2:
            if sport == "NFL":
                vol_preset = st.selectbox("NFL stat spread shape", list(NFL_VOLATILITY.keys()), key=f"s4_vol_{active_key}")
                mult = NFL_VOLATILITY[vol_preset]["mult"]
                is_skewed = NFL_VOLATILITY[vol_preset]["skewed"]
                proj_sd = max(0.5, proj_mean * mult) if proj_mean > 0 else 1.0
                st.caption(f"Auto spread: **±{proj_sd:.1f}** ({mult:.2f}× · Starting default, not backtested yet · {NFL_VOLATILITY[vol_preset]['note']})")
            else:
                is_skewed = False
                if loaded_logs and float(loaded_logs.get("l10_sd", 0.0)) > 0:
                    default_sd = max(0.5, float(loaded_logs["l10_sd"]))
                elif proj_mean > 0:
                    default_sd = max(1.0, proj_mean * 0.35)
                else:
                    default_sd = max(1.0, prop_line * 0.45) if prop_line > 0 else 5.0
                proj_sd = st.number_input("Typical swing (SD)", 0.5, 50.0, value=float(round(default_sd, 1)), step=0.5, key=f"s4_sd_{player_stat_key}")
                st.caption("Reminder: around 20 pts, only ~half land within ±5 pts and ~1 in 6 miss by 10+.")

        if is_skewed and proj_mean > 0:
            med = lognormal_median(proj_mean, proj_sd)
            st.info(f"**Projected Average (Mean): {proj_mean:.1f}** · **Typical Game (Median): {med:.1f}** — monster games drag the average above the typical line.")

        uncertainty_driver = st.selectbox("Uncertainty driver", ["Volume-driven", "Efficiency-driven (size down)"], key=f"s4_unc_{active_key}")

        # Mark projection as real ONLY when logs loaded OR user typed a non-zero Mean
        proj_is_real = proj_mean > 0.0
        sim_res: Optional[Dict[str, Any]] = None
        if proj_is_real and prop_line > 0:
            sim_res = run_prop_simulation(
                player=player_name or "Player",
                stat_label=stat_label,
                sport=sport,
                mean=proj_mean,
                sd=proj_sd,
                line=prop_line,
                is_skewed=is_skewed,
                n_sims=10000,
            )
            proj_over_prob = sim_res["nopush_over"]
            sim_cushion = (sim_res["median"] - prop_line) if side == "Over" else (prop_line - sim_res["median"])
            cushion_lbl = f"+{sim_cushion:.1f}" if sim_cushion >= 0 else f"{sim_cushion:.1f}"

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Sim Over %", f"{sim_res['over_pct']*100:.1f}%", sim_res["fair_over_odds"])
            m2.metric("Sim Under %", f"{sim_res['under_pct']*100:.1f}%", sim_res["fair_under_odds"])
            m3.metric("Typical (Median)", f"{sim_res['median']:.1f}", f"Avg {sim_res['mean_sim']:.1f}")
            m4.metric("10th–90th Range", f"{sim_res['p10']:.1f}–{sim_res['p90']:.1f}", f"{cushion_lbl} {stat_label} cushion")

            st.caption(
                f"Fair value vs. posted **{prop_line:g} {stat_label}**: Simulated fair line is **{sim_res['fair_line']:.1f}** "
                f"({cushion_lbl} unit {'cushion' if sim_cushion >= 0 else 'deficit'} on **{side}**). "
                f"Fair odds: Over **{sim_res['fair_over_odds']}** · Under **{sim_res['fair_under_odds']}**"
                + (f" · Push: {sim_res['push_pct']*100:.1f}%" if sim_res["push_pct"] >= 0.005 else "")
            )

            l10_dots = loaded_logs.get("l10_vals") if isinstance(loaded_logs, dict) else None
            if l10_dots:
                _is_spk, _spk_sh = is_spike_shooter(l10_dots, stat_label)
                if _is_spk:
                    st.warning(f"Spike-shooter note: one game accounts for **{_spk_sh*100:.0f}%** of recent {stat_label} — discrete Poisson curves can overstate P(1+) for boom-or-bust players.")
            st.markdown(render_sim_range_chart_html(sim_res, prop_line, l10_dots), unsafe_allow_html=True)
            if l10_dots:
                if st.button("Run Future-Leak Check", key=f"btn_leak_{player_stat_key}"):
                    _ok, _diff, _lmsg = run_future_leak_check(l10_dots, stat_label, 0.88)
                    if _ok:
                        st.success(_lmsg)
                    else:
                        st.error(_lmsg)

            # Deduplicated Alternate-Line Ladder Pricer (5 distinct ascending lines!)
            step = 1.0 if (sport == "NBA" and prop_line < 12) else (2.0 if sport == "NBA" else (5.0 if prop_line >= 30 else 1.0))
            raw_candidates: List[float] = []
            seen_lines = set()
            for k in (-2, -1, 0, 1, 2, 3, 4):
                alt_l = round(prop_line + k * step, 1)
                if alt_l < 0.5:
                    continue
                if alt_l in seen_lines:
                    continue
                seen_lines.add(alt_l)
                raw_candidates.append(alt_l)
                if len(raw_candidates) >= 5:
                    break
            raw_candidates.sort()

            ladder_rows = []
            for alt_l in raw_candidates:
                po = prob_over_line(proj_mean, proj_sd, alt_l, is_skewed)
                is_main = abs(alt_l - prop_line) < 1e-6
                ladder_rows.append(
                    {
                        "Line": f"{alt_l:.1f}" + (" ★" if is_main else ""),
                        "True Over %": f"{po*100:.1f}%",
                        "Fair Over Odds": prob_to_american(po),
                        "Fair Under Odds": prob_to_american(1.0 - po),
                    }
                )
            st.dataframe(pd.DataFrame(ladder_rows), hide_index=True, use_container_width=True)

    # -------------------------------------------------------------------------
    # BANKROLL SIZING SETTINGS (USER DEFAULTS: $20 / $0.50 / $1.00 / $2.50 cap)
    # -------------------------------------------------------------------------
    with st.expander("Bankroll Sizing Settings ($20 default)", expanded=False):
        b1, b2, b3, b4 = st.columns(4)
        st.session_state["bankroll_total"] = b1.number_input("Bankroll ($)", 5.0, 50000.0, float(st.session_state["bankroll_total"]), 5.0)
        st.session_state["stake_standard"] = b2.number_input("Standard ($)", 0.10, 500.0, float(st.session_state["stake_standard"]), 0.25)
        st.session_state["stake_strong"] = b3.number_input("Strong ($)", 0.10, 1000.0, float(st.session_state["stake_strong"]), 0.25)
        st.session_state["daily_cap"] = b4.number_input("Daily cap ($)", 0.50, 5000.0, float(st.session_state["daily_cap"]), 0.50)
        st.session_state["sizing_mode"] = st.radio(
            "Sizing mode",
            ["Tiered Dollars ($0.50 / $1.00)", "Conservative Quarter-Kelly"],
            horizontal=True,
            index=0 if st.session_state["sizing_mode"].startswith("Tiered") else 1,
        )
        st.caption("Straight single props remain the softest market. For a $20 bankroll, flat tiny stakes ($0.50–$1.00) beat aggressive sizing every time.")

    # -------------------------------------------------------------------------
    # COMBINE MODEL & COMPUTE VERDICT (STEP 5 BREAK-EVEN GATE)
    # -------------------------------------------------------------------------
    confidence = "Low"
    if sharp_prob_over is not None:
        if "Tier 1" in anchor_tier_sel or "Pinnacle" in sharp_source_used:
            confidence = "High"
        else:
            confidence = "Medium"
    if uncertainty_driver.startswith("Efficiency") and confidence == "High":
        confidence = "Medium"

    # Market Sanity Check (>8% gap warning) — ONLY when a real/loaded/user-entered projection exists
    if prefill and prefill.get("player") == player_name and prefill.get("stat_label") == stat_label and float(prefill.get("spread_pp", 0.0)) > 5.5:
        st.warning(f"Wide gap — double-check news: Sharp books disagree by {float(prefill['spread_pp']):.1f} pp on this line. Verify injuries and starting lineups before betting.")
    if sharp_prob_over is not None:
        if proj_is_real and proj_over_prob is not None:
            gap = abs(proj_over_prob - sharp_prob_over) * 100.0
            if gap > 8.0:
                st.warning(f"Wide gap — double-check news ({gap:.1f}% gap between 10k simulator and sharp odds): Ask yourself — what does the market know that I don't?")
        else:
            st.info("Pull player logs in Step 2 or enter your own average in Step 4 to compare against sharp odds.")

    true_low: Optional[float] = None
    true_high: Optional[float] = None
    edge_pct: Optional[float] = None
    verdict = "MISSING DATA"
    badge_cls = "badge-missing"
    suggested_stake = 0.0
    ev_dollars = 0.0

    if sharp_prob_over is not None:
        base_p = sharp_prob_over if side == "Over" else (1.0 - sharp_prob_over)
        # Apply modest role + env adjustments (in probability points)
        net_adj = ((role_adj * 0.25) + (env_adj * 0.15)) / 100.0
        adj_p = max(0.02, min(0.98, base_p + net_adj))
        half_band = 0.015 if confidence == "High" else 0.028
        true_low = max(0.01, adj_p - half_band)
        true_high = min(0.99, adj_p + half_band)

        # Gate uses LOW end of True % range
        edge_pct = (true_low - hurdle_p) * 100.0
        opp_low = max(0.01, (1.0 - adj_p) - half_band)

        if true_low >= hurdle_p:
            verdict = "PLAY"
            badge_cls = "badge-play"
            if st.session_state["sizing_mode"].startswith("Tiered"):
                suggested_stake = st.session_state["stake_strong"] if confidence == "High" else st.session_state["stake_standard"]
                if uncertainty_driver.startswith("Efficiency"):
                    suggested_stake = min(suggested_stake, st.session_state["stake_standard"])
            else:
                dec = 1.0 / max(0.01, hurdle_p)
                b = dec - 1.0
                q = 1.0 - true_low
                kelly = max(0.0, (b * true_low - q) / b) if b > 0 else 0.0
                suggested_stake = min(st.session_state["daily_cap"], round(st.session_state["bankroll_total"] * kelly * 0.25, 2))
            suggested_stake = min(suggested_stake, st.session_state["daily_cap"])
            ev_dollars = suggested_stake * ((adj_p / hurdle_p) - 1.0)
        elif opp_low >= hurdle_p:
            verdict = f"FLIP TO {'UNDER' if side == 'Over' else 'OVER'}"
            badge_cls = "badge-flip"
        else:
            verdict = "PASS"
            badge_cls = "badge-pass"

    # Hero Verdict Card (2×3 mini-grid)
    _h_line_lbl = (
        format_kalshi_contract(side, float(prop_line), stat_label) + f" (eq. {side} {prop_line:g})"
        if platform == "Kalshi"
        else f"{side} {prop_line:g} {stat_label}"
    )
    _h_vol = '<span class="vol-badge">Volatile 0.5 line</span>' if is_volatile_half_line(stat_label, float(prop_line)) else ''
    _h_steep = '<span class="steep-badge">Steep price (75%+ hurdle)</span>' if is_steep_price_volatile(stat_label, float(prop_line), hurdle_p) else ''
    _role_lbl, _role_note = compute_role_tier(sport, stat_label, loaded_logs)
    _h_role = f'<span class="role-badge">{html.escape(_role_lbl)}</span>' if _role_lbl else ''

    # Daily Cap & Duplicate-Leg Guard (checks today's logged bets + Results checks across all apps)
    _today_iso = today_pacific_iso()
    _today_risked = 0.0
    _dup_hits: List[str] = []
    _pnorm_cur = normalize_name(player_name or "")
    _ldf = st.session_state.get("bet_log")
    if isinstance(_ldf, pd.DataFrame) and not _ldf.empty:
        for _, _lrow in _ldf.iterrows():
            if str(_lrow.get("Date", "")).strip() == _today_iso:
                try:
                    _today_risked += float(_lrow.get("Stake $") or 0.0)
                except Exception:
                    pass
                if _pnorm_cur and normalize_name(str(_lrow.get("Player", ""))) == _pnorm_cur and str(_lrow.get("Stat", "")).strip().lower() == stat_label.lower():
                    _dup_hits.append(f"Log ({_lrow.get('Platform', 'app')})")
    for _rchk in st.session_state.get("results_picks", []):
        if _pnorm_cur and normalize_name(str(_rchk.get("Player", ""))) == _pnorm_cur and str(_rchk.get("Stat", "")).strip().lower() == stat_label.lower():
            _dup_hits.append(f"Results ({_rchk.get('Platform', 'app')})")
    _dcap = float(st.session_state.get("daily_cap", 2.50))
    if _dcap > 0 and _today_risked >= _dcap * 0.80:
        _cap_status = "exceeded" if _today_risked > _dcap else "at/approaching"
        st.warning(f"Daily cap {_cap_status}: **${_today_risked:.2f}** risked today vs. **${_dcap:.2f}** cap.")
    if _dup_hits:
        st.warning(f"Duplicate leg warning: **{player_name} {stat_label}** is already in {', '.join(sorted(set(_dup_hits)))} today.")
    _h_true = f"{true_low*100:.1f}–{true_high*100:.1f}%" if true_low is not None else "Missing"
    _h_edge = f"{edge_pct:+.1f}%" if edge_pct is not None else "—"
    _h_edge_c = ACCENT_LIME if (edge_pct or -1) > 0 else TEXT_PRIMARY
    _h_stake = f"${suggested_stake:.2f}" if suggested_stake > 0 else "$0.00"
    _h_ev = f"${ev_dollars:+.2f}" if ev_dollars != 0 else "$0.00"
    _h_ev_c = ACCENT_LIME if ev_dollars > 0 else TEXT_PRIMARY
    _h_meter = render_edge_meter_html(true_low, hurdle_p) if true_low is not None else ""
    hero_html = (
        f'<div class="hero-card">'
        f'<div class="hero-top">'
        f'<div>'
        f'<div style="font-size:1.05rem;font-weight:800;color:{TEXT_PRIMARY};">{html.escape(player_name or "Select player")}{_h_role}</div>'
        f'<div style="font-size:0.8rem;color:{TEXT_MUTED};">{html.escape(_h_line_lbl)} · {html.escape(platform)} {html.escape(platform_price_txt)}{_h_vol}{_h_steep}</div>'
        f'</div>'
        f'<div class="hero-badge {badge_cls}">{html.escape(verdict)}</div>'
        f'</div>'
        f'<div class="mini-grid">'
        f'<div class="mini-cell"><div class="mini-label">Hurdle</div><div class="mini-val">{hurdle_p*100:.1f}%</div></div>'
        f'<div class="mini-cell"><div class="mini-label">True %</div><div class="mini-val">{_h_true}</div></div>'
        f'<div class="mini-cell"><div class="mini-label">Edge</div><div class="mini-val" style="color:{_h_edge_c};">{_h_edge}</div></div>'
        f'<div class="mini-cell"><div class="mini-label">Stake</div><div class="mini-val">{_h_stake}</div></div>'
        f'<div class="mini-cell"><div class="mini-label">$ EV</div><div class="mini-val" style="color:{_h_ev_c};">{_h_ev}</div></div>'
        f'<div class="mini-cell"><div class="mini-label">Anchor</div><div class="mini-val" style="font-size:0.82rem;">{html.escape(confidence)}</div></div>'
        f'</div>'
        f'{_h_meter}'
        f'</div>'
    )
    st.markdown(hero_html, unsafe_allow_html=True)

    if _role_note:
        st.caption(f"Role tier (**{_role_lbl}**): {_role_note}")
    if is_steep_price_volatile(stat_label, float(prop_line), hurdle_p):
        st.warning("Steep price (75%+ hurdle) on a volatile stat — one spike wipes out 3–4 wins.")
    if is_volatile_half_line(stat_label, float(prop_line)):
        st.warning("Volatile 0.5 line — double-check the exact multiplier inside PrizePicks or Underdog before betting.")

    # 1-Tap Copy Pre-Game Snapshot
    _warn_list: List[str] = []
    if is_steep_price_volatile(stat_label, float(prop_line), hurdle_p):
        _warn_list.append("Steep 75%+")
    if is_volatile_half_line(stat_label, float(prop_line)):
        _warn_list.append("Volatile 0.5")
    if _dup_hits:
        _warn_list.append("Duplicate")
    if prefill and float(prefill.get("spread_pp", 0.0)) > 5.5:
        _warn_list.append(f"Wide gap {float(prefill['spread_pp']):.1f}pp")
    _snap_role = f" [{_role_lbl}]" if _role_lbl else ""
    _snap_line = format_kalshi_contract(side, float(prop_line), stat_label) if platform == "Kalshi" else f"{side} {prop_line:g} {stat_label}"
    _snap_fair = f"{(sharp_prob_over if side == 'Over' else (1.0 - sharp_prob_over))*100:.1f}% ({sharp_source_used})" if sharp_prob_over is not None else "Missing"
    _snap_warns = ", ".join(_warn_list) if _warn_list else "None"
    _snap_game = sel_game["pill"].split(" · ")[0] if sel_game else sel_matchup_label
    _snap_txt = (
        f"{_today_iso} | {_snap_game} | {player_name or 'Player'}{_snap_role} | {_snap_line} | "
        f"{platform} {hurdle_p*100:.2f}% | Fair {_snap_fair} | True {_h_true} | "
        f"{_h_edge} -> {verdict} | {_snap_warns}"
    )
    if st.button("Copy Pre-Game Snapshot", use_container_width=True, key=f"btn_snap_{active_key}"):
        st.session_state[f"show_snap_{active_key}"] = True
    if st.session_state.get(f"show_snap_{active_key}"):
        st.caption("Tap the copy icon on the right to save for CLV & multiplier backtesting:")
        st.code(_snap_txt, language=None)
    risk_text = st.text_input("Biggest risk (1 short sentence)", value="", placeholder="e.g., Blowout could cap 4th-quarter minutes.", key=f"slip_risk_{active_key}")

    act1, act2 = st.columns(2)
    with act1:
        if st.button("Add to Results & SGP Check", type="primary", use_container_width=True, key=f"btn_save_res_{active_key}"):
            rec = {
                "Sport": sport,
                "Matchup": sel_matchup_label,
                "Player": player_name or "Unknown",
                "Stat": stat_label,
                "Side": ("Yes" if side == "Over" else "No") if platform == "Kalshi" else side,
                "Line": format_kalshi_line_plus(float(prop_line)) if platform == "Kalshi" else prop_line,
                "Platform": platform,
                "Platform Implied %": f"{hurdle_p*100:.2f}%",
                "hurdle_p": hurdle_p,
                "true_low": true_low,
                "true_high": true_high,
                "Estimated True % Range": f"{true_low*100:.1f}–{true_high*100:.1f}%" if true_low is not None else "Missing",
                "Edge %": f"{edge_pct:+.1f}%" if edge_pct is not None else "—",
                "Confidence": confidence,
                "Verdict": verdict,
                "Suggested Stake": f"${suggested_stake:.2f}",
                "$ EV": f"${ev_dollars:+.2f}",
                "Anchor": sharp_source_used,
                "Risk": risk_text or ("Line relies on unconfirmed inputs." if verdict == "MISSING DATA" else "Variance/game-script shift."),
                "Wind": wind_note,
                "Line Move": line_shift_note,
            }
            st.session_state["results_picks"].append(rec)
            st.success("Added to **Results** tab!")
    with act2:
        if st.button("Log bet in CLV Tracker", use_container_width=True, key=f"btn_log_bet_{active_key}"):
            entry_odds = sharp_over_val if side == "Over" else sharp_under_val
            new_row = {
                "Date": today_pacific_iso(),
                "Sport": sport,
                "Matchup": sel_matchup_label,
                "Player": player_name or "Unknown",
                "Stat": stat_label,
                "Side": side,
                "Line": prop_line,
                "Platform": platform,
                "Hurdle %": round(hurdle_p * 100, 2),
                "True % Low": round(true_low * 100, 1) if true_low is not None else None,
                "True % High": round(true_high * 100, 1) if true_high is not None else None,
                "Edge %": round(edge_pct, 1) if edge_pct is not None else None,
                "Confidence": confidence,
                "Verdict": verdict,
                "Stake $": round(suggested_stake, 2),
                "Entry Odds": entry_odds,
                "Pinnacle Close Odds": None,
                "CLV %": None,
                "Result": "Pending",
                "Notes": risk_text,
            }
            st.session_state["bet_log"] = pd.concat(
                [st.session_state["bet_log"], pd.DataFrame([new_row])],
                ignore_index=True,
            )
            st.success("Logged in **Log** tab!")

    # 3 Quick Questions helper
    with st.expander("Need missing odds? 3 Quick Questions", expanded=False):
        st.write(
            "1. What are the exact **Over and Under odds** on Pinnacle, DraftKings, or FanDuel? "
            "(Spot-check **Betwatch.io**, **WagerWise**, **PropCruncher**, **OddsPortal**, **SportsGameOdds**, or **The Odds API**.)\n"
            "2. Is this player's **role or starting status** confirmed with no fresh injury news?\n"
            "3. What is the **actual line** posted on Kalshi, PrizePicks, or Underdog right now?"
        )


# =============================================================================
# TAB 3: RESULTS (EXACT 4-PART OUTPUT + STEP 6 SGP & 5-LEG CALCULATOR)
# =============================================================================

def render_results_tab() -> None:
    picks: List[Dict[str, Any]] = st.session_state["results_picks"]

    st.subheader("1) Summary Table")
    if not picks:
        st.info("No picks saved yet. Go to **Board** (tap **＋**) or **Slip** and click **Add to Results & SGP Check**.")
    else:
        df_disp = pd.DataFrame(
            [
                {
                    "Player / Prop": f"{p['Player']} — {p['Side']} {p['Line']} {p['Stat']}",
                    "Platform Implied %": p["Platform Implied %"],
                    "Estimated True % Range": p["Estimated True % Range"],
                    "Edge %": p["Edge %"],
                    "Confidence": p["Confidence"],
                    "Verdict": p["Verdict"],
                    "Suggested Stake": p["Suggested Stake"],
                    "$ EV": p["$ EV"],
                }
                for p in picks
            ]
        )
        st.dataframe(df_disp, hide_index=True, use_container_width=True)
        if st.button("Clear Results list", key="clear_results_btn"):
            st.session_state["results_picks"] = []
            st.rerun()

    st.subheader("2) Same-Game Parlay & Multi-Leg Check")
    if len(picks) <= 1:
        st.caption("Skipped for single-leg plays (Kalshi / straight bets). Add 2+ picks to check correlation and multi-leg math.")
    else:
        tpl_name = st.selectbox("Correlation template", list(CORRELATION_TEMPLATES.keys()), key="sgp_tpl")
        tpl = CORRELATION_TEMPLATES[tpl_name]
        st.caption(f"No Filler Leans reminder: never let a parlay rescue a losing single leg. {tpl['hint']}")
        game_script = st.text_input("1-sentence game script", value=tpl["script"], key=f"sgp_script_{tpl_name}")

        hurts_count = 0
        for idx, p in enumerate(picks):
            sc1, sc2 = st.columns([1.2, 2.8])
            with sc1:
                tag = st.selectbox(
                    f"{p['Player']}",
                    ["Neutral", "Adds", "Hurts"],
                    key=f"sgp_tag_{idx}",
                )
            with sc2:
                st.text_input(
                    "1-sentence reason",
                    value="",
                    placeholder=f"Why this leg helps or hurts: {game_script or 'your game script'}",
                    key=f"sgp_reason_{idx}",
                )
            if tag == "Hurts":
                hurts_count += 1
        if hurts_count >= 2:
            st.warning(f"Correlation warning: **{hurts_count} legs Hurt** each other under this game script. Consider cutting conflicting legs.")

        # 5-leg / Multi-leg Combination Calculator
        with st.expander("Multi-Leg / 5-Leg Combination Calculator", expanded=True):
            leg_probs = [p["true_low"] for p in picks if p.get("true_low") is not None]
            payout_mult = st.number_input("Platform payout multiplier (e.g. 10x for 5-Flex)", 1.5, 100.0, 10.0, 0.5, key="sgp_mult")
            breakeven_combo = 1.0 / payout_mult
            if len(leg_probs) >= 2:
                naive_p = 1.0
                for lp in leg_probs[:5]:
                    naive_p *= lp
                st.write(
                    f"- **Naive independent combined hit %** (low-end × together, {min(len(leg_probs), 5)} legs): **{naive_p*100:.2f}%**\n"
                    f"- **Actual payout break-even %:** **{breakeven_combo*100:.2f}%**"
                )
                st.caption("Note: Sportsbooks and DFS apps trim payouts when legs are positively correlated.")
            else:
                st.caption("Add at least 2 picks with sharp odds to calculate combined hit probability.")

    st.subheader("3) Missing Data Checklist & 3 Quick Questions")
    missing_items = [
        f"**{p['Player']}** — missing sharp odds anchor"
        for p in picks
        if p["Verdict"] == "MISSING DATA"
    ]
    if missing_items:
        for mi in missing_items:
            st.warning(mi)
    else:
        st.write("All saved picks have a sharp odds anchor loaded." if picks else "No picks queued yet.")
    st.write(
        "Quick checks before betting: spot-check **Betwatch.io**, **WagerWise**, **PropCruncher**, **OddsPortal**, **SportsGameOdds**, or **The Odds API**.\n"
        "1. Do any legs show fresh **injury or starting-lineup news**?\n"
        "2. Did the **Pinnacle line** move sharply since you pulled odds?\n"
        "3. Is your **exact platform line** still available at the same price?"
    )

    st.subheader("4) Biggest Risk")
    if not picks:
        st.caption("Risks appear here once you add picks from Slip.")
    else:
        for p in picks:
            st.write(f"- **{p['Player']} ({p['Side']} {p['Line']:g} {p['Stat']}):** {p['Risk']}")


# =============================================================================
# TAB 4: LOG (POST-BET CLV & CALIBRATION LOG + CSV BACKUP)
# =============================================================================

def render_log_tab() -> None:
    st.subheader("Post-Bet CLV & Calibration Log")
    log_df: pd.DataFrame = st.session_state["bet_log"]

    if not log_df.empty:
        n_bets = len(log_df)
        plural = "s" if n_bets != 1 else ""
        st.markdown(
            f'<div class="fresh-banner" style="margin-bottom:0.55rem;">'
            f'{n_bets} bet{plural} in your log — download a CSV backup periodically so nothing is lost if Streamlit restarts.'
            f'</div>',
            unsafe_allow_html=True,
        )

    u1, u2 = st.columns(2)
    with u1:
        csv_bytes = log_df.to_csv(index=False).encode("utf-8")
        st.download_button(
            "Export CSV Backup",
            data=csv_bytes,
            file_name="prop_analyst_clv_log.csv",
            mime="text/csv",
            use_container_width=True,
        )
    with u2:
        uploaded = st.file_uploader("Restore / Import CSV", type=["csv"], help="Upload a previously exported CSV log backup")
        if uploaded is not None:
            try:
                loaded_df = pd.read_csv(io.BytesIO(uploaded.read()))
                for col in DEFAULT_LOG_COLUMNS:
                    if col not in loaded_df.columns:
                        loaded_df[col] = None
                st.session_state["bet_log"] = loaded_df[DEFAULT_LOG_COLUMNS]
                log_df = st.session_state["bet_log"]
                st.success(f"Restored {len(log_df)} logged bets.")
            except Exception:
                st.error("Could not read that CSV file. Make sure it came from this app.")

    # Read-only ESPN Auto-Grade Preview panel (available even before logging rows!)
    with st.expander("Auto-Grade Preview (Read-Only from ESPN)", expanded=False):
        st.caption("Checks FINAL / FINAL/OT ESPN box scores only — never auto-overwrites saved rows. Missing players or 0 min = DNP/Void. All dates converted to Pacific Time.")
        snap_paste = st.text_area(
            "Optional: paste Copy Pre-Game Snapshot lines (one per line) to grade alongside your log",
            height=90,
            key="ag_paste_snaps",
        )
        if st.button("Preview Grades from ESPN", type="primary", use_container_width=True, key="btn_espn_grade"):
            candidates: List[Dict[str, Any]] = []
            if not log_df.empty:
                for _, _r in log_df.iterrows():
                    if str(_r.get("Result", "Pending")).strip() in ("", "Pending", "nan", "None"):
                        candidates.append({
                            "Date": str(_r.get("Date", "") or "").strip()[:10],
                            "Sport": str(_r.get("Sport", "NBA") or "NBA").upper(),
                            "Player": str(_r.get("Player", "") or ""),
                            "Stat": str(_r.get("Stat", "") or ""),
                            "Side": str(_r.get("Side", "") or ""),
                            "Line": _r.get("Line", ""),
                            "Platform": str(_r.get("Platform", "") or ""),
                        })
            for ln in (snap_paste or "").splitlines():
                if ln.strip():
                    parsed_s = parse_snapshot_line(ln)
                    if parsed_s:
                        candidates.append(parsed_s)
            if not candidates:
                st.info("No Pending logged bets or valid snapshot lines to grade.")
            else:
                box_cache: Dict[Tuple[str, str], Dict[str, Any]] = {}
                preview_rows: List[Dict[str, Any]] = []
                copy_lines: List[str] = []
                for c_item in candidates:
                    bkey = (c_item["Sport"], c_item["Date"])
                    if bkey not in box_cache:
                        box_cache[bkey] = fetch_espn_box_scores_for_date(c_item["Sport"], c_item["Date"])
                    bmap = box_cache[bkey]
                    pnorm_g = normalize_grade_name(c_item["Player"])
                    pdata = bmap.get(pnorm_g)
                    if pdata:
                        g_status = pdata.get("status", "FINAL")
                        p_min = pdata.get("min")
                        act_v = (pdata.get("stats") or {}).get(c_item["Stat"])
                    else:
                        has_final = any("FINAL" in str(v.get("status", "")).upper() for v in bmap.values() if isinstance(v, dict))
                        g_status = "FINAL (missing)" if has_final else "Pending / Scheduled"
                        p_min = 0.0 if has_final else None
                        act_v = None
                    s_grade, reason = grade_single_pick(
                        c_item["Side"], c_item["Line"], c_item["Platform"], act_v, g_status, p_min
                    )
                    pick_str = f"{c_item['Side']} {c_item['Line']} {c_item['Stat']}"
                    box_str = f"{act_v:g}" if act_v is not None else "—"
                    preview_rows.append({
                        "Date": c_item["Date"],
                        "Player": c_item["Player"],
                        "Pick": pick_str,
                        "Box Score": box_str,
                        "Status": g_status,
                        "Suggested Grade": s_grade,
                        "Source": "ESPN",
                    })
                    copy_lines.append(f"{c_item['Date']}\t{c_item['Player']}\t{pick_str}\t{box_str}\t{s_grade}\tESPN")
                st.session_state["ag_preview_rows"] = preview_rows
                st.session_state["ag_copy_text"] = "\n".join(copy_lines)
        if st.session_state.get("ag_preview_rows"):
            st.dataframe(pd.DataFrame(st.session_state["ag_preview_rows"]), hide_index=True, use_container_width=True)
            st.caption("Copy Graded Rows (tab-separated for pasting straight into Google Sheets):")
            st.code(st.session_state.get("ag_copy_text", ""), language=None)

    if log_df.empty:
        st.info("No bets logged yet. Tap **Log bet in CLV Tracker** on the **Slip** tab after checking a pick.")
        return

    edited = st.data_editor(
        log_df,
        num_rows="dynamic",
        use_container_width=True,
        hide_index=True,
        column_config={
            "Result": st.column_config.SelectboxColumn("Result", options=["Pending", "Win", "Loss", "Push"]),
            "Confidence": st.column_config.SelectboxColumn("Confidence", options=["Low", "Medium", "High"]),
        },
        key="log_editor",
    )

    # Recompute CLV % automatically whenever Entry & Pinnacle Close odds are filled
    clv_list = []
    for _, row in edited.iterrows():
        e_o = row.get("Entry Odds")
        c_o = row.get("Pinnacle Close Odds")
        try:
            ev_f = float(e_o) if pd.notna(e_o) else None
            cv_f = float(c_o) if pd.notna(c_o) else None
        except Exception:
            ev_f, cv_f = None, None
        val = calc_clv_pct(ev_f, cv_f)
        clv_list.append(round(val, 2) if val is not None else None)
    edited["CLV %"] = clv_list
    st.session_state["bet_log"] = edited

    # Calibration summary
    settled = edited[edited["Result"].isin(["Win", "Loss"])]
    if not settled.empty:
        st.markdown("#### Calibration by Confidence")
        cal_rows = []
        for lvl in ("High", "Medium", "Low"):
            sub = settled[settled["Confidence"] == lvl]
            if not sub.empty:
                wins = int((sub["Result"] == "Win").sum())
                total_g = len(sub)
                avg_clv = pd.to_numeric(sub["CLV %"], errors="coerce").dropna().mean()
                cal_rows.append(
                    {
                        "Confidence": lvl,
                        "Record": f"{wins}-{total_g - wins}",
                        "Win Rate": f"{(wins / total_g) * 100:.1f}%",
                        "Avg CLV %": f"{avg_clv:+.2f}%" if pd.notna(avg_clv) else "—",
                    }
                )
        if cal_rows:
            st.dataframe(pd.DataFrame(cal_rows), hide_index=True, use_container_width=True)


# =============================================================================
# MAIN APP FLOW
# =============================================================================

def main() -> None:
    init_state()
    inject_css()

    sport = st.session_state["sport"]
    try:
        games, games_status = fetch_upcoming_games(sport)
    except Exception as exc:
        games, games_status = [], f"Error — {type(exc).__name__}"
    try:
        kalshi_list, kalshi_status = fetch_kalshi_markets(sport)
    except Exception as exc:
        kalshi_list, kalshi_status = [], f"Error — {type(exc).__name__}"
    try:
        sgo_list, sgo_status = fetch_sgo_dfs_lines(sport)
    except Exception as exc:
        sgo_list, sgo_status = [], f"Error — {type(exc).__name__}"
    try:
        _, espn_status = fetch_espn_teams(sport)
    except Exception as exc:
        espn_status = f"Error — {type(exc).__name__}"

    render_top_header(games_status, kalshi_status, sgo_status, espn_status)
    render_nav_tabs()

    tab = st.session_state["active_tab"]
    if tab == "Board":
        render_board_tab(games, games_status, kalshi_status, sgo_status, len(kalshi_list), len(sgo_list))
    elif tab == "Slip":
        render_slip_tab(games)
    elif tab == "Results":
        render_results_tab()
    elif tab == "Log":
        render_log_tab()


if __name__ == "__main__":
    main()
