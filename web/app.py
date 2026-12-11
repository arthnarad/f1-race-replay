from __future__ import annotations

import math
import os
import threading
import time
from collections import deque
from pathlib import Path
from types import SimpleNamespace

import requests

import fastf1
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

st.set_page_config(page_title="F1 RaceLab | Race Analytics", page_icon="🏎️", layout="wide")

def configure_f1_auth() -> bool:
    """Load F1TV credentials from Streamlit Secrets or the process environment."""
    try:
        username = st.secrets.get("F1_USERNAME", os.environ.get("F1_USERNAME"))
        password = st.secrets.get("F1_PASSWORD", os.environ.get("F1_PASSWORD"))
    except Exception:
        username = os.environ.get("F1_USERNAME")
        password = os.environ.get("F1_PASSWORD")

    if username and password:
        # FastF1 reads these variables when its authentication flow is invoked.
        os.environ["F1_USERNAME"] = str(username)
        os.environ["F1_PASSWORD"] = str(password)
        fastf1.set_auth_method("password")
        return True

    return False


F1_AUTH_CONFIGURED = configure_f1_auth()

# FastF1's on-disk cache reduces repeated provider downloads across app reruns.
FASTF1_CACHE_DIR = Path(".fastf1-cache")
FASTF1_CACHE_DIR.mkdir(parents=True, exist_ok=True)
if hasattr(fastf1.Cache, "configure"):
    fastf1.Cache.configure(cache_dir=str(FASTF1_CACHE_DIR))
else:
    fastf1.Cache.enable_cache(str(FASTF1_CACHE_DIR))

RED = "#E10600"
BG = "#090B10"
PANEL = "#121722"
MUTED = "#8992A3"

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');
:root { color-scheme: dark; }
.stApp { background: #050A11; color: #E7EDF5; font-family: Inter, sans-serif; }
[data-testid="stSidebar"] { background: #080E17; border-right: 1px solid #263342; }
[data-testid="stSidebar"] > div { padding-top: 1.15rem; }
.block-container { padding: .85rem 1.1rem 2rem; max-width: 1900px; }
h1,h2,h3,.race-title { font-family: 'Barlow Condensed', sans-serif !important; letter-spacing: 1.1px; }
h1 { font-size: 2.35rem !important; font-weight: 800 !important; }
h2 { font-size: 1.55rem !important; }
h3 { font-size: 1.2rem !important; }
.eyebrow { color: #A7BACB; font-size: .64rem; font-weight: 800; letter-spacing: 2.5px; text-transform: uppercase; }
.masthead { display:flex; align-items:center; justify-content:space-between; gap:1rem; border:1px solid #2B3948; border-left:3px solid #E10600; background:linear-gradient(100deg,#0E1824 0%,#0A111B 65%,#160F15 100%); padding:11px 17px; margin:0 0 13px 0; }
.masthead h1 { margin:0; line-height:1; font-size:2.15rem !important; }
.masthead p { color:#8999A9; margin:4px 0 0 0; font-size:.62rem; letter-spacing:1.6px; }
.masthead-meta { text-align:right; color:#8B9AAA; font-size:.62rem; letter-spacing:1.4px; line-height:1.9; }
.masthead-meta strong { display:block; color:#B6C5D2; font-size:.69rem; }
.metric { background: #111B27; border: 1px solid #2A3948; border-radius: 3px; padding: 10px 12px; min-height: 78px; }
.metric-label { color:#91A2B4; font-size:.62rem; text-transform:uppercase; letter-spacing:1.35px; font-weight:700; }
.metric-value { color:#EAF4F6; font-size:1.55rem; font-weight:800; font-family:'Barlow Condensed',sans-serif; margin-top:2px; }
.section-kicker { color:#E10600; font-size:.67rem; letter-spacing:2px; font-weight:800; text-transform:uppercase; margin: 8px 0 2px; }
.panel-heading { color:#DCE6EF; font-family:'Barlow Condensed',sans-serif; font-size:1.02rem; letter-spacing:1.8px; font-weight:700; text-transform:uppercase; border-bottom:1px solid #344454; padding:0 0 7px 0; margin:0 0 10px 0; }
.panel-sub { color:#8192A2; font-size:.65rem; letter-spacing:1px; text-transform:uppercase; }
div[data-testid="stTabs"] { border-bottom:1px solid #2B3948; margin-top:7px; }
div[data-testid="stTabs"] button { font-weight:700; letter-spacing:.7px; font-size:.68rem; }
div[data-testid="stTabs"] button[aria-selected="true"] { color:#E10600; }
.stButton > button { border-radius:2px; border:1px solid #455666; background:#131E2A; color:#E8EFF5; font-weight:700; letter-spacing:.7px; }
.stButton > button[kind="primary"] { background:#B90912; border-color:#D31B24; }
.stDownloadButton > button { border-radius:2px; }
div[data-testid="stAlert"] { border-radius:2px; }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius:2px; border-color:#2D3C4B; background:#0A121D; }
div[data-testid="stDataFrame"] { border:1px solid #273646; }
div[data-testid="stImage"] img { border:1px solid #2B3948; }
hr { border-color:#2C3B4A !important; }
footer {visibility:hidden;}
@media (max-width: 1000px) {
 .masthead { align-items:flex-start; }
 .masthead-meta { font-size:.55rem; }
 .block-container { padding-left:.55rem; padding-right:.55rem; }
}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="masthead">
  <div>
    <div class="eyebrow">F1 RACELAB / MOTORSPORT CONTROL SYSTEM</div>
    <h1>RACE<span style="color:#E10600">LAB</span></h1>
    <p>SESSION INTELLIGENCE &nbsp; / &nbsp; PERFORMANCE ENGINEERING</p>
  </div>
  <div class="masthead-meta">
    UNOFFICIAL MOTORSPORT ANALYTICS
    <strong>HISTORICAL SESSION MODE</strong>
  </div>
</div>
""", unsafe_allow_html=True)

@st.cache_data(ttl=3600, show_spinner=False)
def get_schedule(year: int) -> pd.DataFrame:
    schedule = fastf1.get_event_schedule(year, include_testing=False)
    return schedule.copy()

OPENF1_BASE_URL = "https://api.openf1.org/v1"


class _OpenF1RequestPacer:
    """Enforce conservative per-second and rolling per-minute API budgets."""

    def __init__(self):
        self._lock = threading.Lock()
        self._next_request_at = 0.0
        self._request_times = deque()

    def wait(self):
        with self._lock:
            now = time.monotonic()
            while self._request_times and now - self._request_times[0] >= 60:
                self._request_times.popleft()

            # OpenF1's free tier allows 30 requests/minute. Reserve headroom
            # for shared Streamlit users and other app instances.
            if len(self._request_times) >= 24:
                raise RuntimeError(
                    "This app has reached its conservative OpenF1 request budget "
                    "(24 requests per minute). Wait about one minute, then retry."
                )

            delay = max(0.0, self._next_request_at - now)
            scheduled_at = now + delay
            self._request_times.append(scheduled_at)
            self._next_request_at = scheduled_at + 0.42

        if delay:
            time.sleep(delay)


@st.cache_resource
def get_openf1_request_pacer():
    return _OpenF1RequestPacer()


@st.cache_data(ttl=86400, show_spinner=False)
def openf1_get(endpoint: str, params: tuple) -> pd.DataFrame:
    """Fetch and cache one historical OpenF1 endpoint response."""
    get_openf1_request_pacer().wait()
    try:
        response = requests.get(
            f"{OPENF1_BASE_URL}/{endpoint}",
            params=dict(params),
            headers={"User-Agent": "F1-RaceLab/1.0 (educational project)"},
            timeout=45,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"OpenF1 network request failed for {endpoint}: {exc}") from exc

    if response.status_code == 429:
        retry_after = response.headers.get("Retry-After", "about 60 seconds")
        raise RuntimeError(
            "OpenF1 rate limit reached (free tier: 3 requests/second and "
            f"30 requests/minute). Retry after {retry_after}."
        )
    if response.status_code in (401, 403):
        raise RuntimeError(
            "OpenF1 denied this request. Historical data is free, but a session "
            "within the live-data window requires an authenticated OpenF1 plan."
        )
    if response.status_code == 404:
        # OpenF1 uses 404 with a "No results found" detail for an empty filter.
        # Treat this as an empty dataset; callers can show a useful no-samples message.
        try:
            error_payload = response.json()
            error_detail = str(error_payload.get("detail", "")) if isinstance(error_payload, dict) else ""
        except ValueError:
            error_detail = ""
        if "no results found" in error_detail.lower():
            return pd.DataFrame()

    if response.status_code >= 400:
        detail = response.text[:250].replace("\\n", " ")
        raise RuntimeError(
            f"OpenF1 returned HTTP {response.status_code} for {endpoint}: {detail}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(f"OpenF1 returned invalid JSON for {endpoint}.") from exc
    return pd.DataFrame(payload if isinstance(payload, list) else [])


def _normalise_name(value: object) -> str:
    return "".join(ch.lower() for ch in str(value) if ch.isalnum())


@st.cache_resource(ttl=3600, show_spinner=False)
def load_openf1_session(
    year: int,
    event_name: str,
    session_name: str,
    cache_schema: str = "driver-metadata-v2",
):
    """Create a small FastF1-like session object from OpenF1 historical data."""
    # cache_schema is part of Streamlit's cache key. Increment it whenever
    # the session wrapper shape changes, so deployments cannot reuse old objects.
    _ = cache_schema
    meetings = openf1_get("meetings", (("year", year),))
    if meetings.empty:
        raise RuntimeError(f"OpenF1 has no meeting index for season {year}.")

    wanted_event = _normalise_name(event_name)
    matches = meetings[meetings["meeting_name"].map(_normalise_name) == wanted_event]
    if matches.empty:
        # Event names can differ slightly between schedule providers.
        matches = meetings[
            meetings["circuit_short_name"].map(_normalise_name)
            == _normalise_name(event_name.replace(" Grand Prix", ""))
        ]
    if matches.empty:
        available = ", ".join(meetings["meeting_name"].astype(str).tolist())
        raise RuntimeError(f"Could not match '{event_name}' in OpenF1. Events returned: {available}")

    meeting = matches.iloc[0]
    meeting_key = int(meeting["meeting_key"])
    sessions = openf1_get("sessions", (("meeting_key", meeting_key),))
    if sessions.empty:
        raise RuntimeError(f"OpenF1 has no sessions listed for {event_name}.")

    wanted_session = _normalise_name(session_name)
    selected = sessions[sessions["session_name"].map(_normalise_name) == wanted_session]
    if selected.empty:
        available = ", ".join(sessions["session_name"].astype(str).tolist())
        raise RuntimeError(f"Session '{session_name}' was not found. Available sessions: {available}")

    session_meta = selected.iloc[0].to_dict()
    session_key = int(session_meta["session_key"])

    raw_laps = openf1_get("laps", (("session_key", session_key),))
    drivers = openf1_get("drivers", (("session_key", session_key),))
    raw_results = openf1_get("session_result", (("session_key", session_key),))
    stints = openf1_get("stints", (("session_key", session_key),))
    raw_weather = openf1_get("weather", (("session_key", session_key),))

    if raw_laps.empty:
        raise RuntimeError(
            f"OpenF1 returned no lap records for {event_name} — {session_name}. "
            "The session may not have published historical data yet."
        )

    drivers = drivers.copy()
    drivers["driver_number"] = pd.to_numeric(drivers["driver_number"], errors="coerce")
    if "name_acronym" not in drivers:
        drivers["name_acronym"] = drivers["driver_number"].astype("Int64").astype(str)
    driver_code = drivers.set_index("driver_number")["name_acronym"].to_dict()
    driver_team = drivers.set_index("driver_number")["team_name"].to_dict()
    driver_names = drivers.set_index("driver_number")["full_name"].to_dict()
    driver_full_names = {
        code: str(driver_names.get(number, code))
        for number, code in driver_code.items()
    }
    driver_colors = {}
    if "team_colour" in drivers.columns:
        team_colours = drivers.set_index("driver_number")["team_colour"].to_dict()
        driver_colors = {
            code: f"#{str(team_colours.get(number, 'E10600')).lstrip('#')}"
            for number, code in driver_code.items()
        }

    laps = raw_laps.copy()
    laps["DriverNumber"] = pd.to_numeric(laps["driver_number"], errors="coerce")
    laps["Driver"] = laps["DriverNumber"].map(driver_code)
    laps["Team"] = laps["DriverNumber"].map(driver_team)
    laps["LapNumber"] = pd.to_numeric(laps["lap_number"], errors="coerce")
    laps["LapTime"] = pd.to_timedelta(pd.to_numeric(laps["lap_duration"], errors="coerce"), unit="s")
    for source, target in [
        ("duration_sector_1", "Sector1Time"),
        ("duration_sector_2", "Sector2Time"),
        ("duration_sector_3", "Sector3Time"),
    ]:
        laps[target] = pd.to_timedelta(pd.to_numeric(laps[source], errors="coerce"), unit="s")
    laps["DateStart"] = pd.to_datetime(laps.get("date_start"), utc=True, errors="coerce")
    for source, target in [
        ("i1_speed", "SpeedI1"),
        ("i2_speed", "SpeedI2"),
        ("st_speed", "SpeedTrap"),
    ]:
        laps[target] = (
            pd.to_numeric(raw_laps[source], errors="coerce")
            if source in raw_laps.columns else np.nan
        )
    laps["Compound"] = pd.NA
    laps["Stint"] = np.nan
    laps["TyreLife"] = np.nan
    laps["FreshTyre"] = pd.NA

    if not stints.empty:
        for _, stint in stints.iterrows():
            number = pd.to_numeric(stint.get("driver_number"), errors="coerce")
            first_lap = pd.to_numeric(stint.get("lap_start"), errors="coerce")
            last_lap = pd.to_numeric(stint.get("lap_end"), errors="coerce")
            if pd.isna(number) or pd.isna(first_lap) or pd.isna(last_lap):
                continue
            mask = (
                (laps["DriverNumber"] == int(number))
                & laps["LapNumber"].between(int(first_lap), int(last_lap))
            )
            laps.loc[mask, "Compound"] = stint.get("compound")
            laps.loc[mask, "Stint"] = stint.get("stint_number")
            tyre_age = pd.to_numeric(stint.get("tyre_age_at_start", 0), errors="coerce")
            if pd.isna(tyre_age):
                tyre_age = 0
            # One-based lap age: the first lap on a new set is tyre lap 1.
            laps.loc[mask, "TyreLife"] = tyre_age + (
                laps.loc[mask, "LapNumber"] - int(first_lap) + 1
            )
            laps.loc[mask, "FreshTyre"] = bool(tyre_age == 0)

    laps = laps.sort_values(["Driver", "LapNumber"]).reset_index(drop=True)

    results = raw_results.copy()
    if not results.empty:
        results["DriverNumber"] = pd.to_numeric(results["driver_number"], errors="coerce")
        results["Position"] = pd.to_numeric(results["position"], errors="coerce")
        results["Abbreviation"] = results["DriverNumber"].map(driver_code)
        results["FullName"] = results["DriverNumber"].map(driver_names)
        results["TeamName"] = results["DriverNumber"].map(driver_team)
        status_flags = [
            results.get("dnf", pd.Series(False, index=results.index)).fillna(False).astype(bool),
            results.get("dns", pd.Series(False, index=results.index)).fillna(False).astype(bool),
            results.get("dsq", pd.Series(False, index=results.index)).fillna(False).astype(bool),
        ]
        results["Status"] = np.select(
            status_flags, ["DNF", "DNS", "DSQ"], default="Classified"
        )
        results = results.sort_values("Position")

    weather = raw_weather.rename(columns={
        "air_temperature": "AirTemp",
        "track_temperature": "TrackTemp",
        "humidity": "Humidity",
        "pressure": "Pressure",
        "rainfall": "Rainfall",
        "wind_speed": "WindSpeed",
        "wind_direction": "WindDirection",
    })

    start_value = session_meta.get("date_start")
    session_object = SimpleNamespace(
        event={
            "EventName": str(meeting.get("meeting_name", event_name)),
            "EventDate": pd.to_datetime(start_value, utc=True, errors="coerce"),
        },
        laps=laps,
        results=results,
        weather_data=weather,
        driver_numbers={code: int(number) for number, code in driver_code.items() if pd.notna(number)},
        driver_full_names=driver_full_names,
        driver_colors=driver_colors,
        session_key=session_key,
        meeting_key=meeting_key,
        circuit_image=meeting.get("circuit_image"),
        provider="OpenF1",
        _racelab_provider="OpenF1",
        _racelab_telemetry_available=True,
    )
    return session_object, laps, True


@st.cache_data(ttl=86400, show_spinner=False)
def openf1_driver_session_locations(
    session_key: int,
    driver_number: int,
) -> pd.DataFrame:
    """Fetch and cache all available recorded locations for one driver in a session."""
    locations = openf1_get(
        "location",
        (
            ("session_key", int(session_key)),
            ("driver_number", int(driver_number)),
        ),
    )
    if locations.empty or not {"x", "y", "date"}.issubset(locations.columns):
        return pd.DataFrame()

    locations = locations.copy()
    locations["x"] = pd.to_numeric(locations["x"], errors="coerce")
    locations["y"] = pd.to_numeric(locations["y"], errors="coerce")
    locations["date"] = pd.to_datetime(locations["date"], utc=True, errors="coerce")
    return (
        locations.dropna(subset=["x", "y", "date"])
        .sort_values("date")
        .drop_duplicates(subset=["date"])
        .reset_index(drop=True)
    )


@st.cache_data(ttl=86400, show_spinner=False)
def openf1_lap_location(
    session_key: int,
    driver_number: int,
    date_start: str,
    lap_duration: float,
) -> pd.DataFrame:
    """Select one lap from the cached session-wide location samples."""
    start = pd.to_datetime(date_start, utc=True, errors="coerce")
    if pd.isna(start) or pd.isna(lap_duration) or lap_duration <= 0:
        return pd.DataFrame()

    all_locations = openf1_driver_session_locations(
        int(session_key), int(driver_number)
    )
    if all_locations.empty:
        return pd.DataFrame()

    end = start + pd.Timedelta(seconds=float(lap_duration))
    # The lap timestamp and position feed are generated by separate streams.
    # A small margin includes samples nearest the start/finish boundaries.
    lap_locations = all_locations[
        (all_locations["date"] >= start - pd.Timedelta(seconds=3))
        & (all_locations["date"] <= end + pd.Timedelta(seconds=3))
    ].copy()

    # If the lap record's start timestamp is offset slightly, anchor the window
    # on the nearest recorded position sample rather than failing with no rows.
    if lap_locations.empty:
        nearest_index = (all_locations["date"] - start).abs().idxmin()
        nearest_time = all_locations.loc[nearest_index, "date"]
        if abs((nearest_time - start).total_seconds()) <= 45:
            aligned_start = nearest_time
            aligned_end = aligned_start + pd.Timedelta(seconds=float(lap_duration))
            lap_locations = all_locations[
                (all_locations["date"] >= aligned_start - pd.Timedelta(seconds=1))
                & (all_locations["date"] <= aligned_end + pd.Timedelta(seconds=1))
            ].copy()

    return lap_locations.reset_index(drop=True)


@st.cache_resource(ttl=3600, show_spinner=False)
def load_session_data(
    year: int, round_no: int, session_code: str, event_name: str, session_name: str
):
    # OpenF1 provides free, unauthenticated historical data from 2023 onwards.
    if year >= 2023:
        return load_openf1_session(
            year, event_name, session_name, cache_schema="driver-metadata-v2"
        )

    # Before 2023, use FastF1. The official archive now requires F1TV authentication.
    session = fastf1.get_session(year, round_no, session_code)
    telemetry_available = True
    try:
        session.load(telemetry=True, laps=True, weather=True, messages=False)
    except Exception:
        session = fastf1.get_session(year, round_no, session_code)
        telemetry_available = False
        session.load(telemetry=False, laps=True, weather=True, messages=False)

    try:
        laps = session.laps
    except fastf1.exceptions.DataNotLoadedError:
        laps = pd.DataFrame()
    if laps is None:
        laps = pd.DataFrame()
    session._racelab_provider = "FastF1"
    session._racelab_telemetry_available = telemetry_available
    return session, laps, telemetry_available

def fmt_time(value):
    if pd.isna(value):
        return "—"
    try:
        return str(value).replace("0 days ", "").split(".")[0]
    except Exception:
        return str(value)

def metric(label, value, sub=""):
    st.markdown(f'<div class="metric"><div class="metric-label">{label}</div><div class="metric-value">{value}</div><div style="color:#778195;font-size:.72rem">{sub}</div></div>', unsafe_allow_html=True)

def clean_laps(laps):
    if laps is None or laps.empty:
        return pd.DataFrame()
    data = laps.copy()
    for col in ["LapTime", "Sector1Time", "Sector2Time", "Sector3Time"]:
        if col in data:
            data[col + "Seconds"] = data[col].dt.total_seconds()
    return data

def telemetry_for_lap(session, driver, lap_number=None):
    # OpenF1's high-frequency car_data endpoint has returned HTTP 500 for
    # this session's narrow time-window requests. Avoid repeating that
    # failing request; use the lap-level speed checkpoints already loaded.
    if getattr(session, "_racelab_provider", "") == "OpenF1":
        return pd.DataFrame()

    laps = session.laps.pick_drivers(driver).copy()
    laps = laps.dropna(subset=["LapTime"])
    if lap_number is not None:
        laps = laps[laps["LapNumber"] == lap_number]
    if laps.empty:
        return pd.DataFrame()
    fastest = laps.pick_fastest()
    try:
        tel = fastest.get_telemetry().copy()
        tel["Driver"] = driver
        tel["LapNumber"] = int(fastest["LapNumber"])
        return tel
    except Exception:
        return pd.DataFrame()

def add_speed_accel(data):
    d = data.copy()
    if "Speed" in d:
        speed_ms = pd.to_numeric(d["Speed"], errors="coerce") / 3.6
        if "Time" in d:
            seconds = d["Time"].dt.total_seconds()
            dt = seconds.diff()
            d["Longitudinal Accel (m/s²)"] = speed_ms.diff() / dt.replace(0, np.nan)
        else:
            d["Longitudinal Accel (m/s²)"] = np.nan
    return d

with st.sidebar:
    st.markdown('<div class="eyebrow">Session control</div>', unsafe_allow_html=True)
    year = st.selectbox("Season", list(range(pd.Timestamp.now().year, 2017, -1)), index=0)
    try:
        schedule = get_schedule(int(year))
        if schedule.empty:
            st.warning("No event schedule returned for this season.")
            st.stop()
        event_labels = [f"{int(row['RoundNumber']):02d}  ·  {row['EventName']}" for _, row in schedule.iterrows()]
        event_idx = st.selectbox("Grand Prix", range(len(event_labels)), format_func=lambda i: event_labels[i])
        event_row = schedule.iloc[event_idx]
        round_no = int(event_row["RoundNumber"])
        code_by_name = {
            "Practice 1": "FP1", "Practice 2": "FP2", "Practice 3": "FP3",
            "Sprint Qualifying": "SQ", "Sprint Shootout": "SS",
            "Sprint": "S", "Qualifying": "Q", "Race": "R"
        }
        session_names = []
        for slot in range(1, 6):
            name = event_row.get(f"Session{slot}")
            session_date = event_row.get(f"Session{slot}Date")
            if pd.notna(name) and str(name).strip() and pd.notna(session_date):
                session_names.append((code_by_name.get(str(name), str(name)), str(name)))
        available_codes = [code for code, _ in session_names] or ["R"]
        display_names = {code: name for code, name in session_names}
        default_session = "R" if "R" in available_codes else available_codes[0]
        session_code = st.selectbox(
            "Session", available_codes, index=available_codes.index(default_session),
            format_func=lambda code: display_names.get(code, code)
        )
    except Exception as exc:
        st.error(f"Could not load the season schedule: {exc}")
        st.stop()
    st.markdown("---")
    if int(year) >= 2023:
        st.caption("Data source: OpenF1 historical archive · free access · 2023 onwards")
    else:
        st.caption("Data source: FastF1 archive · pre-2023 historical sessions require F1 TV authentication")
    load_clicked = st.button("LOAD SESSION", type="primary", use_container_width=True)

st.markdown(f'<div class="section-kicker">{year} season / round {round_no:02d}</div>', unsafe_allow_html=True)
st.subheader(f"{event_row.get('EventName', 'Grand Prix')}  ·  {session_code}")
if load_clicked:
    st.session_state.pop("openf1_telemetry_error", None)
    for state_key in [
        "car_position_replay_loaded",
        "car_position_replay_key",
        "car_position_replay_data",
        "multi_replay_loaded_key",
        "multi_replay_data",
        "multi_replay_lap_info",
        "multi_replay_errors",
    ]:
        st.session_state.pop(state_key, None)
    st.session_state["lap_replay_enabled"] = False
    st.session_state["driver_comparison_enabled"] = False
    st.session_state["engineering_data_enabled"] = False
    st.session_state["requested_session"] = (
        int(year),
        int(round_no),
        session_code,
        str(event_row.get("EventName", "Grand Prix")),
        str(display_names.get(session_code, session_code)),
    )

session_key = st.session_state.get("requested_session")
if not session_key:
    st.info("Select a season, Grand Prix and session in the sidebar, then select **LOAD SESSION**. Historical data may take longer to download on the first run.")
    st.markdown("### Platform modules")
    c1,c2,c3 = st.columns(3)
    with c1: metric("01 · TIMING", "Lap & sector analysis", "Session classification and pace")
    with c2: metric("02 · TELEMETRY", "Vehicle dynamics", "Speed, throttle, brake and gear")
    with c3: metric("03 · STRATEGY", "Tyre performance", "Stints, compounds and pit stops")
    st.stop()

current_request = (
    int(year),
    int(round_no),
    session_code,
    str(event_row.get("EventName", "Grand Prix")),
    str(display_names.get(session_code, session_code)),
)
if session_key != current_request:
    st.warning("The loaded session differs from the current sidebar selection. Load the new selection to update.")
    st.stop()

try:
    with st.spinner("Loading historical Formula 1 session data..."):
        session, session_laps, telemetry_available = load_session_data(*session_key)
except Exception as exc:
    st.error("The selected session could not be loaded.")
    st.caption(f"Technical detail: {type(exc).__name__}: {exc}")
    if year >= 2023:
        st.markdown("[OpenF1 API documentation](https://openf1.org/docs/)")
    else:
        st.markdown("[FastF1 authentication guide](https://docs.fastf1.dev/api_reference/accounts_auth.html)")
    st.stop()

laps = clean_laps(session_laps)
if laps.empty:
    provider_name = getattr(session, "provider", "FastF1")
    st.error(f"{provider_name} did not return lap-timing data for this session. The session metadata exists, but lap records were not available.")
    try:
        partial_results = session.results.copy()
    except Exception:
        partial_results = pd.DataFrame()

    if not partial_results.empty:
        st.markdown("### Available classification data")
        result_columns = [c for c in ["Position", "Abbreviation", "FullName", "TeamName", "Points", "Status"] if c in partial_results]
        st.dataframe(partial_results[result_columns], hide_index=True, use_container_width=True)

    if getattr(session, "_racelab_provider", "") == "OpenF1":
        st.warning("OpenF1 did not return lap records for this session. Try another session or check the OpenF1 service status.")
        st.markdown("[OpenF1 historical-data coverage and documentation](https://openf1.org/docs/)")
    elif not F1_AUTH_CONFIGURED:
        st.warning("The FastF1 historical archive requires an active F1 TV Access, Pro or Premium subscription. No credentials are configured for this deployment.")
        with st.expander("Configure F1 TV access for a private deployment"):
            st.markdown("In Streamlit Community Cloud, open **App settings → Secrets** and add your own account credentials:")
            st.code('F1_USERNAME = "your-f1-account-email"\nF1_PASSWORD = "your-f1-account-password"', language="toml")
            st.markdown("Keep credentials out of GitHub and use a private app. Do not share a public deployment that is authenticated with your personal subscription.")
    else:
        st.warning("F1 TV credentials are configured, but FastF1 returned no lap data. Check the Streamlit logs and confirm the subscription is active.")
    st.stop()

if not telemetry_available:
    st.warning("Lap timing loaded, but telemetry did not. Timing and classification remain available; telemetry-dependent tabs may be limited.")

results = session.results.copy() if session.results is not None else pd.DataFrame()
drivers = sorted(laps["Driver"].dropna().astype(str).unique().tolist())
if not drivers:
    st.warning("No driver data was returned for this session.")
    st.stop()

event_name = str(session.event.get("EventName", "Formula 1"))
event_date = session.event.get("EventDate")
date_text = pd.Timestamp(event_date).strftime("%d %B %Y") if pd.notna(event_date) else "Date unavailable"
fastest_lap = laps["LapTime"].min()
fastest_driver = laps.loc[laps["LapTime"].idxmin(), "Driver"]
total_laps = int(laps["LapNumber"].max()) if laps["LapNumber"].notna().any() else 0
try:
    weather_data = session.weather_data
    weather = weather_data.copy() if weather_data is not None else pd.DataFrame()
except fastf1.exceptions.DataNotLoadedError:
    weather = pd.DataFrame()
avg_temp = f"{weather['AirTemp'].mean():.1f}°C" if not weather.empty and "AirTemp" in weather else "—"

tab_dashboard, tab_telemetry, tab_tyre, tab_engineering, tab_data = st.tabs([
    "01  DASHBOARD",
    "02  DRIVER LAB",
    "03  ENGINEERING",
    "04  TYRE STRATEGY",
    "05  DATA",
])

@st.cache_data(ttl=86400, show_spinner=False)
def load_openf1_race_replay_data(session_key: int, driver_specs: tuple):
    """Load selected drivers' session positions plus timing and race-event streams."""
    payload = {
        "locations": {},
        "errors": {},
        "positions": pd.DataFrame(),
        "intervals": pd.DataFrame(),
        "race_control": pd.DataFrame(),
        "overtakes": pd.DataFrame(),
        "pit": pd.DataFrame(),
        "endpoint_errors": {},
    }

    for abbreviation, driver_number in driver_specs:
        try:
            position_data = openf1_driver_session_locations(
                int(session_key), int(driver_number)
            )
            payload["locations"][str(abbreviation)] = position_data
            if position_data.empty:
                payload["errors"][str(abbreviation)] = (
                    "No recorded location samples were returned for this driver."
                )
        except Exception as exc:
            payload["locations"][str(abbreviation)] = pd.DataFrame()
            payload["errors"][str(abbreviation)] = str(exc)

    # Each endpoint is queried once for the whole session, not once per car.
    for endpoint in ["position", "intervals", "race_control", "overtakes", "pit"]:
        try:
            payload[endpoint] = openf1_get(
                endpoint, (("session_key", int(session_key)),)
            )
        except Exception as exc:
            payload["endpoint_errors"][endpoint] = str(exc)
            payload[endpoint] = pd.DataFrame()

    return payload


def _prepare_event_frame(frame):
    if frame is None or frame.empty or "date" not in frame.columns:
        return pd.DataFrame()
    result = frame.copy()
    result["date"] = pd.to_datetime(result["date"], utc=True, errors="coerce")
    result = result.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    result["_date_ns"] = result["date"].astype("int64")
    return result


def render_openf1_race_replay():
    st.markdown("### Synchronized race replay")
    st.caption(
        "All selected cars use the same recorded session timestamps. "
        "Positions, gaps, lap counter and race-control messages update with the replay clock."
    )

    control_col, action_col = st.columns([4, 1])
    with control_col:
        selected_replay_drivers = st.multiselect(
            "DRIVERS ON TRACK · MAX 4",
            drivers,
            default=drivers[:min(4, len(drivers))],
            max_selections=4,
            key="multi_replay_drivers",
        )
    with action_col:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        load_replay = st.button(
            "LOAD RACE",
            type="primary",
            use_container_width=True,
            key="load_synchronized_race",
        )

    current_replay_key = (int(session.session_key), tuple(selected_replay_drivers))
    if load_replay:
        st.session_state["race_replay_loaded_key"] = current_replay_key
        st.session_state["race_replay_payload"] = None
        st.session_state.pop("race_replay_error", None)
        if selected_replay_drivers:
            number_map = getattr(session, "driver_numbers", {}) or {}
            driver_specs = []
            for abbreviation in selected_replay_drivers:
                number = number_map.get(abbreviation)
                if number is not None:
                    driver_specs.append((str(abbreviation), int(number)))
            try:
                with st.spinner("Loading synchronized race positions, gaps and race events..."):
                    payload = load_openf1_race_replay_data(
                        int(session.session_key), tuple(driver_specs)
                    )
                st.session_state["race_replay_payload"] = payload
            except Exception as exc:
                st.session_state["race_replay_error"] = str(exc)
        else:
            st.warning("Select at least one driver.")

    loaded_key = st.session_state.get("race_replay_loaded_key")
    payload = st.session_state.get("race_replay_payload")
    if loaded_key != current_replay_key:
        st.info("Choose up to four drivers and select LOAD RACE.")
        return
    if st.session_state.get("race_replay_error"):
        st.error(f"Race replay data could not be loaded: {st.session_state['race_replay_error']}")
        return
    if not isinstance(payload, dict):
        st.info("Select drivers and load the race replay.")
        return

    locations = payload.get("locations", {})
    driver_names = getattr(session, "driver_full_names", {}) or {}
    driver_colours = getattr(session, "driver_colors", {}) or {}
    number_map = getattr(session, "driver_numbers", {}) or {}
    selected_with_data = [
        driver for driver in selected_replay_drivers
        if isinstance(locations.get(driver), pd.DataFrame)
        and not locations[driver].empty
        and {"date", "x", "y"}.issubset(locations[driver].columns)
    ]

    missing_drivers = payload.get("errors", {})
    if missing_drivers:
        with st.expander("Drivers without position data"):
            st.dataframe(
                pd.DataFrame([
                    {"Driver": driver, "Reason": reason}
                    for driver, reason in missing_drivers.items()
                ]),
                hide_index=True,
                use_container_width=True,
            )
    if not selected_with_data:
        st.warning("No recorded position samples were returned for the selected drivers.")
        return

    # Clean and index location streams once. Each replay frame then uses the
    # most recent recorded sample at or before the same shared timestamp.
    location_streams = {}
    all_x_parts, all_y_parts, all_time_parts = [], [], []
    for driver in selected_with_data:
        position_data = locations[driver].copy()
        position_data["date"] = pd.to_datetime(
            position_data["date"], utc=True, errors="coerce"
        )
        position_data["x"] = pd.to_numeric(position_data["x"], errors="coerce")
        position_data["y"] = pd.to_numeric(position_data["y"], errors="coerce")
        position_data = (
            position_data.dropna(subset=["date", "x", "y"])
            .sort_values("date")
            .drop_duplicates(subset=["date"])
            .reset_index(drop=True)
        )
        if position_data.empty:
            continue
        date_ns = position_data["date"].astype("int64").to_numpy()
        location_streams[driver] = (position_data, date_ns)
        all_x_parts.append(position_data["x"])
        all_y_parts.append(position_data["y"])
        all_time_parts.append(date_ns)

    selected_with_data = list(location_streams)
    if not selected_with_data:
        st.warning("The position records did not contain usable coordinates.")
        return

    # Use the time interval covered by every selected driver. A union window
    # would create long stretches where some cars have no position samples.
    start_ns = max(int(values[0]) for values in all_time_parts if len(values))
    end_ns = min(int(values[-1]) for values in all_time_parts if len(values))
    if end_ns <= start_ns:
        st.warning(
            "The selected drivers do not have an overlapping position-data window. "
            "Choose drivers with position records from the same part of the session."
        )
        return

    duration_seconds = (end_ns - start_ns) / 1_000_000_000
    # Keep a full-race animation reasonably sized; short windows retain finer
    # time resolution. All cars still share the exact same frame timestamps.
    frame_count = min(600, max(120, int(duration_seconds / 2.5)))
    timeline_ns = np.linspace(start_ns, end_ns, frame_count).astype("int64")
    race_start = pd.Timestamp(start_ns, unit="ns", tz="UTC")

    positions = _prepare_event_frame(payload.get("positions"))
    intervals = _prepare_event_frame(payload.get("intervals"))
    race_control = _prepare_event_frame(payload.get("race_control"))
    overtakes = _prepare_event_frame(payload.get("overtakes"))
    pit_events = _prepare_event_frame(payload.get("pit"))

    def group_by_driver(frame, column="driver_number"):
        groups = {}
        if frame.empty or column not in frame.columns:
            return groups
        for number, group in frame.groupby(column):
            try:
                number_key = int(number)
            except (TypeError, ValueError):
                continue
            groups[number_key] = (
                group.sort_values("date").reset_index(drop=True),
                group.sort_values("date")["_date_ns"].to_numpy(),
            )
        return groups

    position_groups = group_by_driver(positions)
    interval_groups = group_by_driver(intervals)

    def latest_asof(groups, driver_number, timestamp_ns, max_age_seconds=None):
        group_info = groups.get(int(driver_number))
        if group_info is None:
            return None
        group, dates = group_info
        row_index = int(np.searchsorted(dates, timestamp_ns, side="right") - 1)
        if row_index < 0:
            return None
        age = (timestamp_ns - int(dates[row_index])) / 1_000_000_000
        if max_age_seconds is not None and age > max_age_seconds:
            return None
        return group.iloc[row_index]

    # Lap start times are approximate in the OpenF1 schema. They are used only
    # to label the current lap; the moving cars are synchronized by location dates.
    lap_streams = {}
    for driver in selected_with_data:
        driver_laps = laps[
            (laps["Driver"] == driver) & laps["DateStart"].notna()
        ].sort_values("DateStart").reset_index(drop=True)
        if not driver_laps.empty:
            lap_streams[driver] = (
                driver_laps,
                driver_laps["DateStart"].astype("int64").to_numpy(),
            )

    number_to_driver = {int(number): code for code, number in number_map.items()}
    colour_map = {
        driver: driver_colours.get(driver, "#E10600")
        for driver in selected_with_data
    }

    # Use the first completed lap of the first selected driver as a clean
    # coordinate-derived circuit outline. The car markers share these raw axes.
    reference_driver = selected_with_data[0]
    reference_positions = location_streams[reference_driver][0]
    reference_laps = lap_streams.get(reference_driver)
    track_path = pd.DataFrame()
    if reference_laps is not None:
        first_lap = reference_laps[0].iloc[0]
        lap_start_value = first_lap.get("DateStart")
        lap_duration_value = first_lap.get("LapTime")
        if pd.notna(lap_start_value) and pd.notna(lap_duration_value):
            lap_end_value = lap_start_value + lap_duration_value
            track_path = reference_positions[
                (reference_positions["date"] >= lap_start_value - pd.Timedelta(seconds=4))
                & (reference_positions["date"] <= lap_end_value + pd.Timedelta(seconds=4))
            ].copy()
    if len(track_path) < 20:
        track_path = reference_positions.head(min(1200, len(reference_positions))).copy()
    if len(track_path) > 1800:
        indices = np.linspace(0, len(track_path) - 1, 1800).round().astype(int)
        track_path = track_path.iloc[indices]

    all_x = pd.concat(all_x_parts, ignore_index=True)
    all_y = pd.concat(all_y_parts, ignore_index=True)
    min_x, max_x = float(all_x.min()), float(all_x.max())
    min_y, max_y = float(all_y.min()), float(all_y.max())
    pad_x = max((max_x - min_x) * 0.06, 40.0)
    pad_y = max((max_y - min_y) * 0.06, 40.0)

    def format_clock(timestamp_ns):
        elapsed = max(0, int((timestamp_ns - start_ns) / 1_000_000_000))
        hours, remainder = divmod(elapsed, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"+{hours:02d}:{minutes:02d}:{seconds:02d}"

    def format_gap(value, position):
        if position == 1:
            return "LEADER"
        if value is None or pd.isna(value):
            return "GAP —"
        try:
            return f"+{float(value):.1f}s"
        except (TypeError, ValueError):
            return str(value)

    def format_interval(value):
        if value is None or pd.isna(value):
            return "—"
        try:
            return f"+{float(value):.1f}s"
        except (TypeError, ValueError):
            return str(value)

    # Build an event feed that can be checked independently of the animation.
    event_rows = []
    for _, event in race_control.iterrows():
        category = str(event.get("category") or "RACE CONTROL").upper()
        message = str(event.get("message") or event.get("flag") or category)
        event_rows.append({
            "_date": event["date"],
            "TIME (UTC)": event["date"].strftime("%H:%M:%S"),
            "TYPE": category,
            "LAP": event.get("lap_number", "—"),
            "EVENT": message,
        })
    for _, event in overtakes.iterrows():
        overtaker = number_to_driver.get(int(event["overtaking_driver_number"]), str(event["overtaking_driver_number"])) if pd.notna(event.get("overtaking_driver_number")) else "?"
        overtaken = number_to_driver.get(int(event["overtaken_driver_number"]), str(event["overtaken_driver_number"])) if pd.notna(event.get("overtaken_driver_number")) else "?"
        event_rows.append({
            "_date": event["date"],
            "TIME (UTC)": event["date"].strftime("%H:%M:%S"),
            "TYPE": "OVERTAKE",
            "LAP": "—",
            "EVENT": f"{overtaker} / {overtaken} · position exchange recorded",
        })
    for _, event in pit_events.iterrows():
        number = event.get("driver_number")
        code = number_to_driver.get(int(number), str(int(number))) if pd.notna(number) else "?"
        stop_duration = event.get("stop_duration")
        stop_text = f"{float(stop_duration):.1f}s stationary" if pd.notna(stop_duration) else "stop duration unavailable"
        event_rows.append({
            "_date": event["date"],
            "TIME (UTC)": event["date"].strftime("%H:%M:%S"),
            "TYPE": "PIT STOP",
            "LAP": event.get("lap_number", "—"),
            "EVENT": f"{code} · {stop_text}",
        })
    event_feed = pd.DataFrame(event_rows)
    if not event_feed.empty:
        event_feed = event_feed.sort_values("_date", ascending=False).drop(columns="_date")

    # Construct one fixed track plus one moving marker per selected driver.
    figure_data = [
        go.Scatter(
            x=track_path["x"], y=track_path["y"],
            mode="lines", name="Track edge",
            line=dict(color="#1B2A3A", width=17), hoverinfo="skip",
        ),
        go.Scatter(
            x=track_path["x"], y=track_path["y"],
            mode="lines", name="Circuit",
            line=dict(color="#E9EEF4", width=5), hoverinfo="skip",
        ),
    ]

    def position_at_shared_time(driver, timestamp_ns):
        """Interpolate recorded X/Y between neighbouring samples at one shared timestamp."""
        info, dates = location_streams[driver]
        if timestamp_ns < int(dates[0]) or timestamp_ns > int(dates[-1]):
            return None
        x_values = info["x"].to_numpy(dtype=float)
        y_values = info["y"].to_numpy(dtype=float)
        x_value = float(np.interp(timestamp_ns, dates, x_values))
        y_value = float(np.interp(timestamp_ns, dates, y_values))
        return x_value, y_value

    first_timestamp_ns = int(timeline_ns[0])
    driver_trace_indices = []
    for driver_index, driver in enumerate(selected_with_data):
        point = position_at_shared_time(driver, first_timestamp_ns)
        if point is None:
            # The common-overlap window should make this exceptional, but don't
            # create an off-map placeholder when a stream has a timestamp gap.
            continue
        x_initial, y_initial = point
        driver_number = number_map.get(driver)
        position_row = latest_asof(position_groups, driver_number, first_timestamp_ns)
        interval_row = latest_asof(interval_groups, driver_number, first_timestamp_ns, 15)
        position_value = (
            int(position_row["position"])
            if position_row is not None and pd.notna(position_row.get("position")) else None
        )
        gap_value = interval_row.get("gap_to_leader") if interval_row is not None else None
        interval_value = interval_row.get("interval") if interval_row is not None else None
        gap_label = format_gap(gap_value, position_value)
        interval_label = format_interval(interval_value)
        label = f"{driver} · P{position_value if position_value else '—'} · {gap_label}"
        current_lap = "—"
        lap_stream = lap_streams.get(driver)
        if lap_stream is not None:
            lap_frame, lap_dates = lap_stream
            lap_index = int(np.searchsorted(lap_dates, first_timestamp_ns, side="right") - 1)
            if lap_index >= 0 and pd.notna(lap_frame.iloc[lap_index]["LapNumber"]):
                current_lap = int(lap_frame.iloc[lap_index]["LapNumber"])
        figure_data.append(go.Scatter(
            x=[x_initial], y=[y_initial],
            mode="markers+text",
            name=f"{driver} · {driver_names.get(driver, driver)}",
            text=[label],
            textposition="top center",
            textfont=dict(color="#FFFFFF", size=10, family="Inter"),
            marker=dict(
                color=colour_map[driver],
                size=15,
                symbol="circle",
                line=dict(color="#FFFFFF", width=1.6),
            ),
            customdata=[[
                driver_names.get(driver, driver),
                position_value if position_value is not None else "—",
                gap_label,
                interval_label,
                current_lap,
                format_clock(first_timestamp_ns),
            ]],
            hovertemplate=(
                "<b>%{customdata[0]} · " + driver + "</b><br>"
                "Position: P%{customdata[1]}<br>"
                "Gap to leader: %{customdata[2]}<br>"
                "Gap to car ahead: %{customdata[3]}<br>"
                "Lap: %{customdata[4]}<br>"
                "Race clock: %{customdata[5]}<extra></extra>"
            ),
        ))
        driver_trace_indices.append(len(figure_data) - 1)

    if not driver_trace_indices:
        st.warning("No selected driver has coordinates inside the shared replay window.")
        return

    frames = []
    last_lap_overall = 0
    for frame_index, timestamp_ns in enumerate(timeline_ns):
        updates = []
        lap_values = []
        current_positions = {}

        # Position and interval records are sparse snapshots, so use the last
        # available value at or before this shared race-clock timestamp.
        for driver_index, driver in enumerate(selected_with_data):
            driver_number = number_map.get(driver)
            point = position_at_shared_time(driver, int(timestamp_ns))

            position_row = latest_asof(
                position_groups, driver_number, timestamp_ns
            )
            interval_row = latest_asof(
                interval_groups, driver_number, timestamp_ns, 15
            )
            position_value = (
                int(position_row["position"])
                if position_row is not None and pd.notna(position_row.get("position"))
                else None
            )
            current_positions[driver] = position_value
            gap_value = (
                interval_row.get("gap_to_leader")
                if interval_row is not None else None
            )
            interval_value = (
                interval_row.get("interval")
                if interval_row is not None else None
            )
            gap_label = format_gap(gap_value, position_value)
            interval_label = format_interval(interval_value)

            lap_number = "—"
            lap_stream = lap_streams.get(driver)
            if lap_stream is not None:
                lap_frame, lap_dates = lap_stream
                lap_index = int(
                    np.searchsorted(lap_dates, timestamp_ns, side="right") - 1
                )
                if lap_index >= 0:
                    lap_value = lap_frame.iloc[lap_index].get("LapNumber")
                    if pd.notna(lap_value):
                        lap_number = int(lap_value)
                        lap_values.append(lap_number)

            if point is None:
                x_value, y_value = None, None
            else:
                x_value, y_value = point

            pos_text = f"P{position_value}" if position_value else "P—"
            marker_label = f"{driver} · {pos_text} · {gap_label}"
            updates.append(go.Scatter(
                x=[x_value], y=[y_value],
                text=[marker_label],
                customdata=[[
                    driver_names.get(driver, driver),
                    position_value if position_value is not None else "—",
                    gap_label,
                    interval_label,
                    lap_number,
                    format_clock(int(timestamp_ns)),
                ]],
            ))

        # Prefer the lap number of the selected driver currently classified P1;
        # otherwise show the highest available lap counter among selected drivers.
        leader = next(
            (driver for driver, position in current_positions.items() if position == 1),
            None,
        )
        if leader and lap_streams.get(leader) is not None:
            lap_frame, lap_dates = lap_streams[leader]
            lap_index = int(np.searchsorted(lap_dates, timestamp_ns, side="right") - 1)
            if lap_index >= 0 and pd.notna(lap_frame.iloc[lap_index]["LapNumber"]):
                current_lap_overall = int(lap_frame.iloc[lap_index]["LapNumber"])
            else:
                current_lap_overall = max(lap_values, default=0)
        else:
            current_lap_overall = max(lap_values, default=0)
        last_lap_overall = current_lap_overall

        # Add a concise race-control / action callout to the current animation frame.
        event_callout = ""
        rc_idx = int(np.searchsorted(race_control["_date_ns"].to_numpy(), timestamp_ns, side="right") - 1) if not race_control.empty else -1
        if rc_idx >= 0:
            event_row = race_control.iloc[rc_idx]
            event_age = (timestamp_ns - int(event_row["_date_ns"])) / 1_000_000_000
            if event_age <= 60:
                event_callout = str(event_row.get("message") or event_row.get("flag") or event_row.get("category") or "")[:90]

        overtake_callout = ""
        if not overtakes.empty:
            overtake_idx = int(np.searchsorted(overtakes["_date_ns"].to_numpy(), timestamp_ns, side="right") - 1)
            if overtake_idx >= 0:
                overtake_row = overtakes.iloc[overtake_idx]
                overtake_age = (timestamp_ns - int(overtake_row["_date_ns"])) / 1_000_000_000
                if overtake_age <= 18:
                    a_number = overtake_row.get("overtaking_driver_number")
                    b_number = overtake_row.get("overtaken_driver_number")
                    a_code = number_to_driver.get(int(a_number), str(a_number)) if pd.notna(a_number) else "?"
                    b_code = number_to_driver.get(int(b_number), str(b_number)) if pd.notna(b_number) else "?"
                    overtake_callout = f"OVERTAKE RECORDED: {a_code} / {b_code}"

        clock_text = format_clock(int(timestamp_ns))
        frame_title = f"RACE CLOCK {clock_text} · LAP {current_lap_overall or '—'}"
        if event_callout:
            frame_title += f" · {event_callout}"
        elif overtake_callout:
            frame_title += f" · {overtake_callout}"

        frames.append(go.Frame(
            name=str(frame_index),
            data=updates,
            traces=driver_trace_indices,
            layout=go.Layout(title=frame_title),
        ))

    replay_figure = go.Figure(data=figure_data, frames=frames)
    slider_stride = max(1, frame_count // 14)
    slider_steps = []
    for i in range(frame_count):
        timestamp_ns = int(timeline_ns[i])
        label = format_clock(timestamp_ns)[1:] if i % slider_stride == 0 or i == frame_count - 1 else ""
        slider_steps.append({
            "args": [
                [str(i)],
                {
                    "frame": {"duration": 0, "redraw": True},
                    "mode": "immediate",
                    "transition": {"duration": 0},
                },
            ],
            "label": label,
            "method": "animate",
        })

    replay_figure.update_layout(
        template="plotly_dark",
        paper_bgcolor="#050A11",
        plot_bgcolor="#080F18",
        title=frames[0].layout.title.text,
        height=500,
        margin=dict(l=4, r=4, t=58, b=34),
        showlegend=False,
        xaxis=dict(
            range=[min_x - pad_x, max_x + pad_x],
            visible=False,
            showgrid=False,
            zeroline=False,
            fixedrange=True,
            constrain="domain",
        ),
        yaxis=dict(
            range=[min_y - pad_y, max_y + pad_y],
            visible=False,
            showgrid=False,
            zeroline=False,
            fixedrange=True,
            scaleanchor="x",
            scaleratio=1,
        ),
        updatemenus=[{
            "type": "buttons",
            "direction": "left",
            "x": 0.02,
            "y": 1.13,
            "showactive": False,
            "buttons": [
                {
                    "label": "▶ PLAY RACE",
                    "method": "animate",
                    "args": [
                        None,
                        {
                            "frame": {"duration": 75, "redraw": True},
                            "fromcurrent": True,
                            "transition": {"duration": 0},
                            "mode": "immediate",
                        },
                    ],
                },
                {
                    "label": "Ⅱ PAUSE",
                    "method": "animate",
                    "args": [
                        [None],
                        {
                            "frame": {"duration": 0, "redraw": False},
                            "mode": "immediate",
                            "transition": {"duration": 0},
                        },
                    ],
                },
            ],
        }],
        sliders=[{
            "active": 0,
            "x": 0.12,
            "y": -0.06,
            "len": 0.86,
            "currentvalue": {"prefix": "RACE CLOCK  "},
            "steps": slider_steps,
        }],
    )
    st.plotly_chart(
        replay_figure,
        use_container_width=True,
        config={"displayModeBar": False, "scrollZoom": False},
    )

    st.caption(
        f"Shared recorded window: {race_start.strftime('%Y-%m-%d %H:%M:%S UTC')} to "
        f"{pd.Timestamp(end_ns, unit='ns', tz='UTC').strftime('%H:%M:%S UTC')}. "
        f"{len(driver_trace_indices)} cars · {frame_count} synchronized frames. "
        "Marker positions are interpolated between neighbouring recorded samples at each shared timestamp. "
        "Playback is accelerated; T+00:00:00 is the start of the common recorded window, not a guaranteed lights-out time."
    )

    if not positions.empty or not intervals.empty:
        p1,p2,p3 = st.columns(3)
        with p1: metric("POSITION UPDATES", f"{len(positions):,}", "OpenF1 position feed")
        with p2: metric("GAP SNAPSHOTS", f"{len(intervals):,}", "Leader / car-ahead intervals")
        with p3: metric("RACE CONTROL", f"{len(race_control):,}", "Flags, safety car and messages")

    if not event_feed.empty:
        with st.expander("RACE CONTROL / OVERTAKES / PIT STOPS", expanded=False):
            st.dataframe(
                event_feed.drop(columns=[], errors="ignore").head(12),
                hide_index=True,
                use_container_width=True,
            )

    endpoint_errors = payload.get("endpoint_errors", {})
    if endpoint_errors:
        with st.expander("Some race data feeds were unavailable"):
            st.dataframe(
                pd.DataFrame([
                    {"Feed": endpoint, "Error": error}
                    for endpoint, error in endpoint_errors.items()
                ]),
                hide_index=True,
                use_container_width=True,
            )

    st.caption(
        "Position and gap labels use OpenF1's time-stamped position and interval snapshots. "
        "Lap labels use approximate lap-start timestamps. Overtake records can include "
        "position changes from pit stops or penalties, not only on-track passes."
    )


def render_race_replay(circuit_image=None):
    if getattr(session, "_racelab_provider", "") == "OpenF1":
        render_openf1_race_replay()
    else:
        st.markdown("### Fastest-lap track replay")
        st.caption("Pre-2023 sessions use FastF1 telemetry where the archive provides it.")
        replay_drivers = st.multiselect(
            "Drivers in replay", drivers, default=drivers[:min(2, len(drivers))],
            max_selections=3, key="replay_drivers"
        )
        replay_progress = st.slider("Lap distance progress", 0, 100, 0, 1, key="replay_progress")
        if st.button("LOAD LAP REPLAY", type="primary", key="load_lap_replay"):
            st.session_state["lap_replay_enabled"] = True
        if not st.session_state.get("lap_replay_enabled", False):
            st.info("Choose up to three drivers, then select LOAD LAP REPLAY.")
        else:
            replay_fig = go.Figure()
            replay_rows = []
            replay_colors = px.colors.qualitative.Bold
            replay_count = 0
            for replay_i, replay_driver in enumerate(replay_drivers):
                replay_tel = telemetry_for_lap(session, replay_driver)
                required = {"X", "Y", "Distance", "Speed"}
                if replay_tel.empty or not required.issubset(replay_tel.columns):
                    continue
                replay_tel = replay_tel.dropna(subset=["X", "Y", "Distance", "Speed"]).sort_values("Distance")
                if replay_tel.empty:
                    continue
                distance_max = float(replay_tel["Distance"].max())
                target_distance = distance_max * replay_progress / 100.0
                current_idx = (replay_tel["Distance"] - target_distance).abs().idxmin()
                current_point = replay_tel.loc[current_idx]
                line_color = replay_colors[replay_i % len(replay_colors)]
                replay_fig.add_trace(go.Scatter(
                    x=replay_tel["X"], y=replay_tel["Y"], mode="lines",
                    name=f"{replay_driver} lap path",
                    line=dict(color=line_color, width=2), opacity=0.55,
                    hoverinfo="skip"
                ))
                replay_fig.add_trace(go.Scatter(
                    x=[current_point["X"]], y=[current_point["Y"]], mode="markers",
                    name=f"{replay_driver} position",
                    marker=dict(color=line_color, size=13, line=dict(color="#FFFFFF", width=1.5)),
                    hovertemplate=f"{replay_driver}<br>Speed: {current_point['Speed']:.0f} km/h<extra></extra>"
                ))
                replay_rows.append({
                    "Driver": replay_driver,
                    "Lap": int(current_point["LapNumber"]) if "LapNumber" in current_point else "—",
                    "Distance (m)": round(float(current_point["Distance"]), 1),
                    "Speed (km/h)": round(float(current_point["Speed"]), 1),
                    "Gear": int(current_point["nGear"]) if "nGear" in current_point and pd.notna(current_point["nGear"]) else "—",
                    "Throttle (%)": round(float(current_point["Throttle"]), 1) if "Throttle" in current_point and pd.notna(current_point["Throttle"]) else "—",
                    "Brake": int(current_point["Brake"]) if "Brake" in current_point and pd.notna(current_point["Brake"]) else "—",
                })
                replay_count += 1
            if replay_count:
                replay_fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0E131D",
                    title=f"Track position at {replay_progress}% lap distance",
                    yaxis_scaleanchor="x", height=540,
                    xaxis_title="Local X", yaxis_title="Local Y",
                    margin=dict(l=10, r=10, t=45, b=10), legend_title=""
                )
                st.plotly_chart(replay_fig, use_container_width=True)
                st.dataframe(pd.DataFrame(replay_rows), hide_index=True, use_container_width=True)
            else:
                st.info("Track-position telemetry is unavailable for the selected drivers in this session.")

with tab_dashboard:
    classified_results = results.copy()
    if not classified_results.empty and "Position" in classified_results:
        classified_results["Position"] = pd.to_numeric(
            classified_results["Position"], errors="coerce"
        )
        classified_results = classified_results.sort_values("Position").dropna(subset=["Position"])

    winner_row = classified_results.iloc[0] if not classified_results.empty else None
    winner_label = str(winner_row.get("Abbreviation", "—")) if winner_row is not None else "—"
    winner_name = str(winner_row.get("FullName", winner_label)) if winner_row is not None else "Classification unavailable"
    winner_team = str(winner_row.get("TeamName", "Team unavailable")) if winner_row is not None else "Team unavailable"

    speed_values = (
        pd.to_numeric(laps["SpeedTrap"], errors="coerce").dropna()
        if "SpeedTrap" in laps else pd.Series(dtype=float)
    )
    peak_speed = f"{speed_values.max():.0f}" if not speed_values.empty else "—"
    track_temp = f"{weather['TrackTemp'].mean():.1f}°C" if not weather.empty and "TrackTemp" in weather else "—"
    air_temp = f"{weather['AirTemp'].mean():.1f}°C" if not weather.empty and "AirTemp" in weather else "—"
    rain_state = (
        "RAIN RECORDED" if "Rainfall" in weather and weather["Rainfall"].fillna(0).astype(float).max() > 0
        else "NO RAIN RECORDED" if "Rainfall" in weather and weather["Rainfall"].notna().any()
        else "NO WEATHER DATA"
    )

    banner_left, banner_right = st.columns([1.5, 1])
    with banner_left:
        st.markdown(
            f'<div class="section-kicker">{year} SEASON / ROUND {round_no:02d}</div>'
            f'<h2 style="margin:0">{event_name.upper()}</h2>'
            f'<div class="panel-sub">{display_names.get(session_code, session_code)} &nbsp; / &nbsp; {date_text} &nbsp; / &nbsp; {getattr(session, "provider", "FastF1")} ARCHIVE</div>',
            unsafe_allow_html=True,
        )
    with banner_right:
        st.markdown(
            '<div style="text-align:right;padding-top:10px;color:#91A2B4;font-size:.64rem;letter-spacing:1.5px">'
            '<span style="color:#6FC5A5">● DATA LOADED</span> &nbsp;&nbsp; HISTORICAL SESSION<br>'
            '<span style="color:#66798A">NOT A LIVE TIMING FEED</span></div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
    left_panel, centre_panel, right_panel = st.columns([0.92, 1.42, 1.12], gap="small")

    with left_panel:
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Podium / classification</div>', unsafe_allow_html=True)
            if winner_row is not None:
                st.markdown(
                    f'<div style="background:#111D29;border-left:3px solid #E10600;padding:12px 12px 10px;margin-bottom:10px">'
                    f'<div style="font-size:.62rem;letter-spacing:1.5px;color:#8FA1B2">SESSION LEADER</div>'
                    f'<div style="display:flex;align-items:baseline;gap:9px">'
                    f'<span style="font-family:Barlow Condensed;font-size:2.5rem;color:#D9F2EF;font-weight:800">P1</span>'
                    f'<span style="font-family:Barlow Condensed;font-size:1.18rem;letter-spacing:1px;color:#E6EDF3;font-weight:700">{winner_label}</span>'
                    f'</div><div style="font-size:.7rem;color:#9AABB9">{winner_name}</div>'
                    f'<div style="font-size:.6rem;color:#718396;letter-spacing:1px;margin-top:4px">{winner_team.upper()}</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.info("Official classification is unavailable.")
            st.markdown('<div class="panel-sub">OFFICIAL SESSION ORDER</div>', unsafe_allow_html=True)
            if not classified_results.empty and "Abbreviation" in classified_results:
                board_cols = [c for c in ["Position","Abbreviation","TeamName","Status"] if c in classified_results]
                board = classified_results[board_cols].head(12).copy()
                board = board.rename(columns={
                    "Position":"POS", "Abbreviation":"DRIVER",
                    "TeamName":"TEAM", "Status":"STATUS",
                })
                board["POS"] = board["POS"].apply(
                    lambda value: f"P{int(value)}" if pd.notna(value) else "—"
                )
                st.dataframe(
                    board, hide_index=True, use_container_width=True, height=360,
                    column_config={
                        "POS": st.column_config.TextColumn(width="small"),
                        "DRIVER": st.column_config.TextColumn(width="small"),
                        "TEAM": st.column_config.TextColumn(width="medium"),
                        "STATUS": st.column_config.TextColumn(width="small"),
                    },
                )
            else:
                st.info("No classification rows were returned.")
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Session indicators</div>', unsafe_allow_html=True)
            p1,p2 = st.columns(2)
            with p1: metric("FASTEST LAP", fmt_time(fastest_lap), str(fastest_driver))
            with p2: metric("LAPS LOGGED", f"{total_laps}", f"{len(laps):,} lap records")
            p3,p4 = st.columns(2)
            with p3: metric("PEAK SPEED TRAP", f"{peak_speed} km/h", "Recorded checkpoint")
            with p4: metric("DRIVERS", str(len(drivers)), "With lap records")

    with centre_panel:
        with st.container(border=True):
            st.markdown(
                f'<div class="panel-heading" style="display:flex;justify-content:space-between">'
                f'<span>{event_name.upper()}</span><span style="color:#8A9BAB">{year} / R{round_no:02d}</span></div>',
                unsafe_allow_html=True,
            )
            circuit_image = getattr(session, "circuit_image", None)
            render_race_replay(circuit_image)
            st.markdown(
                f'<div style="display:flex;justify-content:space-between;border-top:1px solid #2D3B49;padding-top:9px;'
                f'font-size:.62rem;letter-spacing:1.3px;color:#8C9EAE">'
                f'<span>SESSION: {display_names.get(session_code, session_code).upper()}</span>'
                f'<span>STATUS: HISTORICAL</span></div>',
                unsafe_allow_html=True,
            )
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Pace battle / gap to fastest</div>', unsafe_allow_html=True)
            best_per_driver = (
                laps.dropna(subset=["LapTimeSeconds"])
                .sort_values("LapTimeSeconds")
                .drop_duplicates("Driver")[["Driver","LapTimeSeconds"]]
                .copy()
            )
            if not best_per_driver.empty:
                best_per_driver["Gap (s)"] = best_per_driver["LapTimeSeconds"] - best_per_driver["LapTimeSeconds"].min()
                best_per_driver = best_per_driver.head(8).sort_values("Gap (s)", ascending=True)
                best_per_driver["Best lap"] = best_per_driver["LapTimeSeconds"].map(lambda x: f"{x:.3f}s")
                best_per_driver["Gap"] = best_per_driver["Gap (s)"].map(lambda x: f"+{x:.3f}s")
                st.dataframe(
                    best_per_driver[["Driver","Best lap","Gap"]],
                    hide_index=True, use_container_width=True, height=275,
                )
                st.caption("Gap is calculated from each driver's fastest recorded lap in this session. It is not the race time gap.")
            else:
                st.info("Fastest-lap comparisons are unavailable.")

    with right_panel:
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Lap-time telemetry</div>', unsafe_allow_html=True)
            plot_data = laps.dropna(subset=["LapTimeSeconds"]).copy()
            if not plot_data.empty:
                top_drivers = plot_data.groupby("Driver")["LapTimeSeconds"].min().sort_values().head(5).index.tolist()
                trend = plot_data[plot_data["Driver"].isin(top_drivers)]
                fig = px.line(
                    trend, x="LapNumber", y="LapTimeSeconds", color="Driver",
                    markers=False, labels={"LapNumber":"LAP","LapTimeSeconds":"TIME (S)"},
                    color_discrete_sequence=px.colors.qualitative.Bold,
                )
                fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0B1420",
                    height=245, margin=dict(l=8,r=8,t=8,b=8),
                    legend=dict(orientation="h",y=-0.25,font=dict(size=9)),
                    xaxis=dict(gridcolor="#263543",title="LAP",tickfont=dict(size=9)),
                    yaxis=dict(gridcolor="#263543",title="SECONDS",tickfont=dict(size=9)),
                    font=dict(size=10),
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("Lap-time history is unavailable.")
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Sector analysis</div>', unsafe_allow_html=True)
            sector_cols = [c for c in ["Sector1TimeSeconds","Sector2TimeSeconds","Sector3TimeSeconds"] if c in laps]
            sector_data = (
                laps.dropna(subset=sector_cols, how="all").groupby("Driver")[sector_cols].min().reset_index()
                if sector_cols else pd.DataFrame()
            )
            if not sector_data.empty:
                sector_data = sector_data.rename(columns={
                    "Sector1TimeSeconds":"S1 (s)", "Sector2TimeSeconds":"S2 (s)", "Sector3TimeSeconds":"S3 (s)",
                })
                for c in ["S1 (s)","S2 (s)","S3 (s)"]:
                    if c in sector_data:
                        sector_data[c] = sector_data[c].map(lambda x: f"{x:.3f}" if pd.notna(x) else "—")
                st.dataframe(sector_data.head(8), hide_index=True, use_container_width=True, height=225)
            else:
                st.info("Sector timing is unavailable.")
        with st.container(border=True):
            st.markdown('<div class="panel-heading">Track conditions / tyre mix</div>', unsafe_allow_html=True)
            w1,w2 = st.columns(2)
            with w1: metric("AIR TEMP", air_temp, rain_state)
            with w2: metric("TRACK TEMP", track_temp, "Session mean")
            if "Compound" in laps and laps["Compound"].notna().any():
                compound_counts = laps["Compound"].dropna().astype(str).value_counts().rename_axis("Compound").reset_index(name="Lap records")
                compound_fig = px.bar(
                    compound_counts, x="Compound", y="Lap records", color="Compound",
                    color_discrete_map={
                        "SOFT":"#E10600","MEDIUM":"#FFD12E","HARD":"#E8EDF2",
                        "INTERMEDIATE":"#42B883","WET":"#248BE0",
                    },
                )
                compound_fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0B1420",
                    height=170, margin=dict(l=5,r=5,t=5,b=5), showlegend=False,
                    xaxis_title="", yaxis_title="LAP RECORDS", font=dict(size=9),
                )
                st.plotly_chart(compound_fig, use_container_width=True)
            else:
                st.caption("Tyre compound data was not supplied for this session.")

    st.markdown(
        '<div style="padding:8px 2px;color:#647688;font-size:.62rem;letter-spacing:1.2px;'
        'display:flex;justify-content:space-between;border-top:1px solid #263543;margin-top:5px">'
        f'<span>F1 RACELAB / {getattr(session, "provider", "FastF1").upper()} DATA ARCHIVE</span>'
        '<span>MEASURED DATA ONLY · NO SYNTHETIC SENSOR READINGS</span></div>',
        unsafe_allow_html=True,
    )

with tab_telemetry:
    if getattr(session, "_racelab_provider", "") == "OpenF1":
        st.markdown("### Driver lap-performance comparison")
        st.caption(
            "The OpenF1 session provides lap-level intermediate and speed-trap speeds. "
            "These are checkpoint measurements, not continuous speed, throttle, brake or gear telemetry."
        )
        t1,t2 = st.columns(2)
        with t1: driver_a = st.selectbox("Driver A", drivers, index=0, key="tel_a")
        with t2: driver_b = st.selectbox("Driver B", drivers, index=min(1,len(drivers)-1), key="tel_b")
        if st.button("LOAD DRIVER COMPARISON", type="primary", key="load_driver_comparison"):
            st.session_state["driver_comparison_enabled"] = True
        if st.session_state.get("driver_comparison_enabled", False):
            selected_laps = laps[
                (laps["Driver"].isin([driver_a, driver_b])) & laps["LapTimeSeconds"].notna()
            ].copy()
            speed_columns = [c for c in ["SpeedI1", "SpeedI2", "SpeedTrap"] if c in selected_laps]
            if speed_columns and selected_laps[speed_columns].notna().any().any():
                checkpoint_names = {
                    "SpeedI1": "Intermediate 1",
                    "SpeedI2": "Intermediate 2",
                    "SpeedTrap": "Speed trap",
                }
                chart_data = selected_laps.melt(
                    id_vars=["Driver", "LapNumber"],
                    value_vars=speed_columns,
                    var_name="Checkpoint",
                    value_name="Speed (km/h)",
                ).dropna(subset=["Speed (km/h)"])
                chart_data["Checkpoint"] = chart_data["Checkpoint"].map(checkpoint_names)
                fig = px.line(
                    chart_data, x="LapNumber", y="Speed (km/h)",
                    color="Driver", line_dash="Checkpoint", markers=True,
                    title="Speed at lap checkpoints by lap",
                )
                fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="#0E131D", height=420,
                    xaxis_title="Lap", yaxis_title="Speed (km/h)",
                    margin=dict(l=10,r=10,t=45,b=10)
                )
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.info("Speed checkpoint values are not available for these drivers in this session.")
            pace_data = selected_laps[["Driver","LapNumber","LapTimeSeconds"]].dropna()
            if not pace_data.empty:
                fig = px.line(
                    pace_data, x="LapNumber", y="LapTimeSeconds", color="Driver",
                    markers=True, title="Lap-time comparison",
                    labels={"LapNumber":"Lap","LapTimeSeconds":"Lap time (s)"},
                )
                fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="#0E131D", height=350,
                    margin=dict(l=10,r=10,t=45,b=10)
                )
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(
                    pace_data.groupby("Driver")["LapTimeSeconds"].agg(
                        Laps="count", Best="min", Average="mean", Median="median"
                    ).round(3).reset_index(),
                    hide_index=True, use_container_width=True
                )
        else:
            st.info("Choose two drivers, then select LOAD DRIVER COMPARISON.")
    else:
        st.markdown("### Driver telemetry comparison")
        t1,t2 = st.columns(2)
        with t1: driver_a = st.selectbox("Driver A", drivers, index=0, key="tel_a")
        with t2: driver_b = st.selectbox("Driver B", drivers, index=min(1,len(drivers)-1), key="tel_b")
        if st.button("LOAD DRIVER COMPARISON", type="primary", key="load_driver_comparison"):
            st.session_state["driver_comparison_enabled"] = True
        if st.session_state.get("driver_comparison_enabled", False):
            tel_a = telemetry_for_lap(session, driver_a)
            tel_b = telemetry_for_lap(session, driver_b)
        else:
            tel_a, tel_b = pd.DataFrame(), pd.DataFrame()
            st.info("Choose two drivers, then select LOAD DRIVER COMPARISON to retrieve telemetry.")
        if not tel_a.empty and not tel_b.empty:
            ta,tb = add_speed_accel(tel_a), add_speed_accel(tel_b)
            if "Distance" in ta and "Speed" in ta:
                fig = go.Figure()
                fig.add_trace(go.Scatter(x=ta["Distance"],y=ta["Speed"],name=f"{driver_a} speed",line=dict(color="#E10600",width=2.5)))
                fig.add_trace(go.Scatter(x=tb["Distance"],y=tb["Speed"],name=f"{driver_b} speed",line=dict(color="#00A1E8",width=2.5)))
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                                  title="Speed vs distance · fastest available lap",xaxis_title="Distance (m)",yaxis_title="Speed (km/h)",
                                  height=400,margin=dict(l=10,r=10,t=45,b=10),legend_title="")
                st.plotly_chart(fig,use_container_width=True)
            if "Distance" in ta and "Throttle" in ta and "Throttle" in tb:
                fig=go.Figure()
                fig.add_trace(go.Scatter(x=ta["Distance"],y=ta["Throttle"],name=driver_a,line=dict(color="#E10600",width=2)))
                fig.add_trace(go.Scatter(x=tb["Distance"],y=tb["Throttle"],name=driver_b,line=dict(color="#00A1E8",width=2)))
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                                  title="Throttle application vs distance",xaxis_title="Distance (m)",yaxis_title="Throttle (%)",
                                  height=330,margin=dict(l=10,r=10,t=45,b=10),yaxis_range=[0,105])
                st.plotly_chart(fig,use_container_width=True)
            if "Distance" in ta and "Brake" in ta:
                fig=go.Figure()
                fig.add_trace(go.Scatter(x=ta["Distance"],y=ta["Brake"],name=f"{driver_a} brake",fill="tozeroy",line=dict(color="#FF8700")))
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                                  title=f"Braking trace · {driver_a}",xaxis_title="Distance (m)",yaxis_title="Brake input",
                                  height=280,margin=dict(l=10,r=10,t=45,b=10))
                st.plotly_chart(fig,use_container_width=True)
        elif st.session_state.get("driver_comparison_enabled", False):
            st.info("Telemetry is not available for one or both selected drivers.")

with tab_tyre:
    st.markdown("### Tyre stint and compound analysis")
    if "Compound" in laps and "Stint" in laps and laps["Compound"].notna().any():
        tyre = laps.dropna(subset=["Compound"]).copy()
        tyre_summary = tyre.groupby(["Driver","Stint","Compound"],dropna=False).agg(
            StartLap=("LapNumber","min"),EndLap=("LapNumber","max"),
            Laps=("LapNumber","count"),MeanLapTime=("LapTimeSeconds","mean"),
            BestLap=("LapTimeSeconds","min")).reset_index()
        tyre_summary["MeanLapTime"] = tyre_summary["MeanLapTime"].round(3)
        tyre_summary["BestLap"] = tyre_summary["BestLap"].round(3)
        st.dataframe(tyre_summary,hide_index=True,use_container_width=True)
        fig=px.scatter(tyre.dropna(subset=["LapTimeSeconds"]),x="LapNumber",y="LapTimeSeconds",
                       color="Compound",symbol="Driver",hover_data=["Stint","TyreLife"] if "TyreLife" in tyre else ["Stint"],
                       color_discrete_map={"SOFT":"#E10600","MEDIUM":"#FFD12E","HARD":"#E7E9ED","INTERMEDIATE":"#39B86B","WET":"#2588D8"})
        fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                          title="Lap time by compound and lap",xaxis_title="Lap",yaxis_title="Lap time (s)",height=400)
        st.plotly_chart(fig,use_container_width=True)
    else:
        st.info("Tyre compound or stint data is unavailable in this session.")

with tab_engineering:
    st.markdown("### Vehicle dynamics & performance engineering")
    selected = st.selectbox("Select driver for engineering analysis",drivers,key="eng_driver")
    if getattr(session, "_racelab_provider", "") == "OpenF1":
        st.caption(
            "Analysis uses lap-level speed checkpoints and timing from OpenF1. "
            "Continuous car telemetry is not available from the current endpoint response, "
            "so acceleration and braking-force calculations are intentionally omitted."
        )
        if st.button("LOAD ENGINEERING DATA", type="primary", key="load_engineering_data"):
            st.session_state["engineering_data_enabled"] = True
        if st.session_state.get("engineering_data_enabled", False):
            eng_laps = laps[
                (laps["Driver"] == selected) & laps["LapTimeSeconds"].notna()
            ].sort_values("LapNumber").copy()
            if not eng_laps.empty:
                best_lap = eng_laps["LapTimeSeconds"].min()
                best_speed = eng_laps["SpeedTrap"].max() if "SpeedTrap" in eng_laps else np.nan
                avg_lap = eng_laps["LapTimeSeconds"].mean()
                q1,q2,q3 = st.columns(3)
                with q1: metric("BEST LAP", f"{best_lap:.3f} s", selected)
                with q2: metric("AVERAGE LAP", f"{avg_lap:.3f} s", f"{len(eng_laps)} completed laps")
                with q3: metric("MAX SPEED TRAP", f"{best_speed:.0f} km/h" if pd.notna(best_speed) else "—", "Fastest recorded checkpoint")
                checkpoint_cols = [c for c in ["SpeedI1","SpeedI2","SpeedTrap"] if c in eng_laps and eng_laps[c].notna().any()]
                if checkpoint_cols:
                    checkpoint_long = eng_laps.melt(
                        id_vars=["LapNumber"], value_vars=checkpoint_cols,
                        var_name="Checkpoint", value_name="Speed (km/h)"
                    ).dropna(subset=["Speed (km/h)"])
                    checkpoint_names = {
                        "SpeedI1":"Intermediate 1",
                        "SpeedI2":"Intermediate 2",
                        "SpeedTrap":"Speed trap",
                    }
                    checkpoint_long["Checkpoint"] = checkpoint_long["Checkpoint"].map(checkpoint_names)
                    fig = px.line(
                        checkpoint_long, x="LapNumber", y="Speed (km/h)",
                        color="Checkpoint", markers=True,
                        title=f"{selected} · speed checkpoint progression",
                    )
                    fig.update_layout(
                        template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="#0E131D", height=390,
                        xaxis_title="Lap", yaxis_title="Speed (km/h)",
                        margin=dict(l=10,r=10,t=45,b=10)
                    )
                    st.plotly_chart(fig, use_container_width=True)
                eng_laps["Delta to best (s)"] = eng_laps["LapTimeSeconds"] - best_lap
                eng_laps["3-lap rolling pace (s)"] = eng_laps["LapTimeSeconds"].rolling(3, min_periods=1).mean()
                fig = px.line(
                    eng_laps, x="LapNumber", y=["LapTimeSeconds","3-lap rolling pace (s)"],
                    title=f"{selected} · lap pace and 3-lap rolling average",
                )
                fig.update_layout(
                    template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                    plot_bgcolor="#0E131D", height=360,
                    xaxis_title="Lap", yaxis_title="Time (s)",
                    margin=dict(l=10,r=10,t=45,b=10)
                )
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(
                    eng_laps[[
                        c for c in ["LapNumber","LapTimeSeconds","Sector1TimeSeconds","Sector2TimeSeconds",
                                    "Sector3TimeSeconds","SpeedI1","SpeedI2","SpeedTrap","Compound","TyreLife",
                                    "Delta to best (s)","3-lap rolling pace (s)"] if c in eng_laps
                    ]].round(3),
                    hide_index=True, use_container_width=True
                )
            else:
                st.info("No completed lap or speed checkpoint data is available for this driver.")
        else:
            st.info("Select a driver, then select LOAD ENGINEERING DATA.")
    else:
        if st.button("LOAD ENGINEERING DATA", type="primary", key="load_engineering_data"):
            st.session_state["engineering_data_enabled"] = True
        tel = telemetry_for_lap(session, selected) if st.session_state.get("engineering_data_enabled", False) else pd.DataFrame()
        if not st.session_state.get("engineering_data_enabled", False):
            st.info("Select a driver, then select LOAD ENGINEERING DATA to retrieve telemetry.")
        if not tel.empty:
            eng = add_speed_accel(tel)
            a,b,c = st.columns(3)
            if "Speed" in eng:
                with a: metric("MAXIMUM SPEED",f"{eng['Speed'].max():.0f} km/h","Fastest-lap telemetry")
                with b: metric("MINIMUM SPEED",f"{eng['Speed'].min():.0f} km/h","Fastest-lap telemetry")
            if "Longitudinal Accel (m/s²)" in eng:
                valid_acc = eng["Longitudinal Accel (m/s²)"].replace([np.inf,-np.inf],np.nan).dropna()
                with c: metric("PEAK |LONG. ACCEL|",f"{valid_acc.abs().max():.2f} m/s²" if not valid_acc.empty else "—","Estimated from speed derivative")
                if "Distance" in eng:
                    fig=px.line(eng,x="Distance",y="Longitudinal Accel (m/s²)",title="Estimated longitudinal acceleration vs distance")
                    fig.add_hline(y=0,line_dash="dash",line_color="#8992A3")
                    fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                                      xaxis_title="Distance (m)",yaxis_title="Acceleration (m/s²)",height=350)
                    st.plotly_chart(fig,use_container_width=True)
            st.markdown("**Interpretation notes**")
            st.caption("Positive longitudinal acceleration indicates acceleration; negative values indicate deceleration. The derivative is a telemetry-based estimate and can be noisy because of sampling, resampling and GPS/speed measurement. It is not a direct measurement of tyre force or vehicle longitudinal acceleration from an IMU.")
            if "X" in eng and "Y" in eng:
                fig=go.Figure()
                fig.add_trace(go.Scatter(x=eng["X"],y=eng["Y"],mode="lines",line=dict(color="#E10600",width=4),name="Lap path"))
                fig.update_layout(template="plotly_dark",paper_bgcolor="rgba(0,0,0,0)",plot_bgcolor="#0E131D",
                                  title="Circuit path from telemetry",yaxis_scaleanchor="x",height=450,
                                  xaxis_title="Local X",yaxis_title="Local Y",margin=dict(l=10,r=10,t=45,b=10))
                st.plotly_chart(fig,use_container_width=True)
        elif st.session_state.get("engineering_data_enabled", False):
            st.info("No usable telemetry was returned for this driver.")

with tab_data:
    st.markdown("### Session lap data")
    available_cols=[c for c in ["Driver","Team","LapNumber","LapTime","Sector1Time","Sector2Time","Sector3Time","SpeedI1","SpeedI2","SpeedTrap","Compound","TyreLife","FreshTyre","Stint","PitInTime","PitOutTime"] if c in laps]
    search_driver=st.multiselect("Filter drivers",drivers,default=drivers[:min(5,len(drivers))])
    filtered=laps[laps["Driver"].isin(search_driver)][available_cols]
    st.dataframe(filtered,hide_index=True,use_container_width=True,height=470)
    st.download_button("Download filtered lap data (CSV)",filtered.to_csv(index=False).encode("utf-8"),
                       file_name=f"f1_{year}_{round_no}_{session_code}_laps.csv",mime="text/csv")

st.markdown("---")
st.markdown('<div style="display:flex;justify-content:space-between;color:#788294;font-size:.75rem"><span>F1 RACELAB · EDUCATIONAL ENGINEERING ANALYTICS</span><span>Unofficial fan-made project · Not affiliated with Formula 1</span></div>',unsafe_allow_html=True)
