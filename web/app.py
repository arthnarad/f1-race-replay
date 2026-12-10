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
.stApp { background: #090B10; color: #F4F5F7; font-family: Inter, sans-serif; }
[data-testid="stSidebar"] { background: #0E121A; border-right: 1px solid #222938; }
.block-container { padding-top: 1.5rem; max-width: 1500px; }
h1,h2,h3,.race-title { font-family: 'Barlow Condensed', sans-serif !important; letter-spacing: .3px; }
h1 { font-size: 3.1rem !important; font-weight: 800 !important; }
h2 { font-size: 2rem !important; }
.eyebrow { color: #E10600; font-size: .72rem; font-weight: 800; letter-spacing: 2.8px; text-transform: uppercase; }
.hero { background: linear-gradient(110deg,#181e2a 0%,#111621 55%,#241012 100%); border: 1px solid #303746; border-left: 4px solid #E10600; border-radius: 13px; padding: 24px 28px; margin-bottom: 22px; }
.hero h1 { margin: 2px 0 0 0; line-height: 1; }
.hero p { color: #AAB2C1; margin: 9px 0 0 0; }
.metric { background: #121722; border: 1px solid #252D3B; border-radius: 10px; padding: 15px 17px; min-height: 90px; }
.metric-label { color:#929BAD; font-size:.7rem; text-transform:uppercase; letter-spacing:1.4px; font-weight:700; }
.metric-value { color:#F5F6F8; font-size:1.7rem; font-weight:800; font-family:'Barlow Condensed',sans-serif; margin-top:3px; }
.section-kicker { color:#E10600; font-size:.7rem; letter-spacing:2px; font-weight:800; text-transform:uppercase; margin: 14px 0 2px; }
div[data-testid="stTabs"] button { font-weight:700; }
.stButton > button { border-radius:7px; border:1px solid #384253; }
.stDownloadButton > button { border-radius:7px; }
div[data-testid="stAlert"] { border-radius:9px; }
footer {visibility:hidden;}
</style>
""", unsafe_allow_html=True)

st.markdown("""
<div class="hero">
  <div class="eyebrow">Motorsport data • telemetry • performance engineering</div>
  <h1>F1 RACE<span style="color:#E10600">LAB</span></h1>
  <p>A race analysis and engineering workspace powered by OpenF1 and FastF1. Explore session timing, compare drivers, and inspect on-track vehicle performance.</p>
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
def load_openf1_session(year: int, event_name: str, session_name: str):
    """Create a small FastF1-like session object from OpenF1 historical data."""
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
        session_key=session_key,
        meeting_key=meeting_key,
        provider="OpenF1",
        _racelab_provider="OpenF1",
        _racelab_telemetry_available=True,
    )
    return session_object, laps, True


@st.cache_data(ttl=86400, show_spinner=False)
def openf1_lap_telemetry(
    session_key: int, driver_number: int, date_start: str, lap_duration: float
) -> pd.DataFrame:
    """Retrieve car and position samples around one lap and align by timestamp."""
    start = pd.to_datetime(date_start, utc=True, errors="coerce")
    if pd.isna(start) or pd.isna(lap_duration):
        return pd.DataFrame()

    lower = (start - pd.Timedelta(seconds=2)).isoformat()
    upper = (start + pd.Timedelta(seconds=float(lap_duration) + 2)).isoformat()
    common = (
        ("session_key", session_key),
        ("driver_number", driver_number),
        ("date>=", lower),
        ("date<", upper),
    )
    car = openf1_get("car_data", common)
    location = openf1_get("location", common)
    if car.empty:
        return pd.DataFrame()

    car["date"] = pd.to_datetime(car["date"], utc=True, errors="coerce")
    car = car.dropna(subset=["date"]).sort_values("date")
    if not location.empty:
        location["date"] = pd.to_datetime(location["date"], utc=True, errors="coerce")
        location = location.dropna(subset=["date"]).sort_values("date")
        telemetry = pd.merge_asof(
            location,
            car,
            on="date",
            direction="nearest",
            tolerance=pd.Timedelta(milliseconds=600),
            suffixes=("_location", ""),
        )
    else:
        telemetry = car.copy()

    telemetry = telemetry.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
    telemetry = telemetry.rename(columns={
        "speed": "Speed",
        "throttle": "Throttle",
        "brake": "Brake",
        "n_gear": "nGear",
        "rpm": "RPM",
        "x": "X",
        "y": "Y",
    })
    telemetry["Time"] = telemetry["date"] - start
    if {"X", "Y"}.issubset(telemetry.columns):
        dx = pd.to_numeric(telemetry["X"], errors="coerce").diff()
        dy = pd.to_numeric(telemetry["Y"], errors="coerce").diff()
        telemetry["Distance"] = np.hypot(dx, dy).fillna(0).cumsum()
    elif "Speed" in telemetry:
        dt = telemetry["Time"].dt.total_seconds().diff().fillna(0).clip(lower=0)
        telemetry["Distance"] = (
            pd.to_numeric(telemetry["Speed"], errors="coerce").fillna(0) / 3.6 * dt
        ).cumsum()
    return telemetry


@st.cache_resource(ttl=3600, show_spinner=False)
def load_session_data(
    year: int, round_no: int, session_code: str, event_name: str, session_name: str
):
    # OpenF1 provides free, unauthenticated historical data from 2023 onwards.
    if year >= 2023:
        return load_openf1_session(year, event_name, session_name)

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
    if getattr(session, "_racelab_provider", "") == "OpenF1":
        driver_laps = session.laps[session.laps["Driver"] == driver].copy()
        driver_laps = driver_laps.dropna(subset=["LapTime"])
        if lap_number is not None:
            driver_laps = driver_laps[driver_laps["LapNumber"] == lap_number]
        if driver_laps.empty:
            return pd.DataFrame()
        fastest = driver_laps.sort_values("LapTime").iloc[0]
        driver_number = session.driver_numbers.get(driver)
        if driver_number is None:
            return pd.DataFrame()
        try:
            tel = openf1_lap_telemetry(
                int(session.session_key),
                int(driver_number),
                fastest["DateStart"].isoformat() if pd.notna(fastest["DateStart"]) else "",
                float(fastest["LapTime"].total_seconds()),
            ).copy()
        except (requests.RequestException, RuntimeError) as exc:
            st.session_state["openf1_telemetry_error"] = str(exc)
            return pd.DataFrame()
        if tel.empty:
            return tel
        st.session_state.pop("openf1_telemetry_error", None)
        tel["Driver"] = driver
        tel["LapNumber"] = int(fastest["LapNumber"])
        return tel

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

m1,m2,m3,m4 = st.columns(4)
with m1: metric("FASTEST LAP", fmt_time(fastest_lap), str(fastest_driver))
with m2: metric("DRIVERS", str(len(drivers)), "With recorded lap data")
with m3: metric("LAPS", str(total_laps), "Maximum recorded lap number")
with m4: metric("MEAN AIR TEMP", avg_temp, date_text)

tab_replay, tab_overview, tab_telemetry, tab_tyre, tab_engineering, tab_data = st.tabs(["LAP REPLAY", "RACE OVERVIEW", "TELEMETRY LAB", "TYRE STRATEGY", "ENGINEERING", "RAW DATA"])

with tab_replay:
    st.markdown("### Comparative lap-progress replay")
    st.caption("Each marker follows the selected driver's fastest available lap. The slider synchronizes by percentage of lap distance, not by race clock; this is a lap comparison view rather than a full-field race simulation.")
    replay_drivers = st.multiselect(
        "Drivers in replay", drivers, default=drivers[:min(2, len(drivers))], max_selections=3, key="replay_drivers"
    )
    replay_progress = st.slider("Lap distance progress", 0, 100, 0, 1, key="replay_progress")
    if st.button("LOAD LAP REPLAY", type="primary", key="load_lap_replay"):
        st.session_state["lap_replay_enabled"] = True
    if not st.session_state.get("lap_replay_enabled", False):
        st.info("Choose up to three drivers, then select LOAD LAP REPLAY. Telemetry downloads only when requested.")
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
            error_message = st.session_state.get("openf1_telemetry_error")
            if error_message:
                st.warning(f"Telemetry could not be retrieved: {error_message}")
            else:
                st.info("Track-position telemetry is unavailable for the selected drivers in this session.")

with tab_overview:
    if not getattr(session, "_racelab_telemetry_available", True):
        st.warning("Timing data loaded, but telemetry was unavailable for this session. Telemetry and vehicle-dynamics tabs may be limited.")
    left,right = st.columns([1.45,1])
    with left:
        st.markdown("### Lap-time progression")
        plot_data = laps.dropna(subset=["LapTimeSeconds"]).copy()
        if not plot_data.empty:
            fig = px.line(plot_data, x="LapNumber", y="LapTimeSeconds", color="Driver", markers=False,
                          hover_data=["Compound"] if "Compound" in plot_data else None,
                          labels={"LapNumber":"Lap","LapTimeSeconds":"Lap time (s)"},
                          color_discrete_sequence=px.colors.qualitative.Bold)
            fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0E131D",
                              height=390, margin=dict(l=10,r=10,t=20,b=10), legend_title="Driver",
                              xaxis=dict(gridcolor="#252D3B"), yaxis=dict(gridcolor="#252D3B"))
            st.plotly_chart(fig, use_container_width=True)
    with right:
        st.markdown("### Classification snapshot")
        if not results.empty and "Abbreviation" in results:
            cols = [c for c in ["Position","Abbreviation","TeamName","Points","Status"] if c in results]
            st.dataframe(results[cols].sort_values("Position") if "Position" in cols else results[cols],
                         hide_index=True, use_container_width=True, height=390)
        else:
            best = laps.sort_values("LapTime").drop_duplicates("Driver").head(20)
            st.dataframe(best[["Driver","LapTime"]], hide_index=True, use_container_width=True)
    st.markdown("### Sector performance")
    sector_cols = [c for c in ["Sector1TimeSeconds","Sector2TimeSeconds","Sector3TimeSeconds"] if c in laps]
    sector_data = laps.dropna(subset=sector_cols, how="all").groupby("Driver")[sector_cols].min().reset_index()
    if not sector_data.empty:
        sector_long = sector_data.melt("Driver", var_name="Sector", value_name="Fastest time (s)")
        fig = px.bar(sector_long, x="Driver", y="Fastest time (s)", color="Sector", barmode="group",
                     color_discrete_sequence=["#E10600","#FF8700","#00A1E8"])
        fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="#0E131D", height=330,
                          margin=dict(l=10,r=10,t=20,b=10))
        st.plotly_chart(fig, use_container_width=True)

with tab_telemetry:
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
    else:
        error_message = st.session_state.get("openf1_telemetry_error")
        if error_message:
            st.warning(f"Telemetry could not be retrieved: {error_message}")
        else:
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
    else:
        error_message = st.session_state.get("openf1_telemetry_error")
        if error_message:
            st.warning(f"Telemetry could not be retrieved: {error_message}")
        else:
            st.info("No usable telemetry was returned for this driver.")

with tab_data:
    st.markdown("### Session lap data")
    available_cols=[c for c in ["Driver","Team","LapNumber","LapTime","Sector1Time","Sector2Time","Sector3Time","Compound","TyreLife","FreshTyre","Stint","PitInTime","PitOutTime"] if c in laps]
    search_driver=st.multiselect("Filter drivers",drivers,default=drivers[:min(5,len(drivers))])
    filtered=laps[laps["Driver"].isin(search_driver)][available_cols]
    st.dataframe(filtered,hide_index=True,use_container_width=True,height=470)
    st.download_button("Download filtered lap data (CSV)",filtered.to_csv(index=False).encode("utf-8"),
                       file_name=f"f1_{year}_{round_no}_{session_code}_laps.csv",mime="text/csv")

st.markdown("---")
st.markdown('<div style="display:flex;justify-content:space-between;color:#788294;font-size:.75rem"><span>F1 RACELAB · EDUCATIONAL ENGINEERING ANALYTICS</span><span>Unofficial fan-made project · Not affiliated with Formula 1</span></div>',unsafe_allow_html=True)
