# F1 RaceLab — Race Replay & Engineering Analytics

A web dashboard extension for the original [F1 Race Replay](https://github.com/IAmTomShaw/f1-race-replay) project. The original Arcade/PySide6 desktop application remains available through `main.py`; this fork adds a separate Streamlit deployment entry point in `web/app.py`.

## Web application features

- Season, Grand Prix and session selection
- Three-panel race-control dashboard inspired by professional motorsport timing displays, with session KPIs, official classification, circuit layout, pace comparison, lap-time trends, sector analysis, track conditions and tyre mix
- OpenF1 historical-data support for 2023 onwards; FastF1 for earlier sessions
- Race Dashboard embeds the multi-driver replay directly on the circuit-image canvas; choose up to four drivers and animate team-coloured, driver-labelled markers over the highlighted circuit with Play/Pause controls and a progress timeline. The replay replaces the static map in the same panel rather than creating a second map/chart area
- Selected-driver finish-order panel showing the best and last official classification positions among the chosen drivers, embedded alongside the dashboard replay
- Lap timing, sector splits, checkpoint speeds and circuit image
- Lap-time progression, classification and sector comparisons
- Driver comparison using lap times, sector times and OpenF1 intermediate/speed-trap checkpoints
- Continuous speed, throttle, brake and gear traces for pre-2023 sessions where FastF1 telemetry is available
- Tyre compound, stint and lap-time analysis
- Engineering views with estimated longitudinal acceleration and circuit path
- Filterable session lap data with CSV export

## Run the web application locally

Python 3.11 is recommended.

```bash
git clone https://github.com/arthnarad/f1-race-replay.git
cd f1-race-replay
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r web/requirements.txt
streamlit run web/app.py
```

The original desktop setup remains available through the upstream project's instructions and root `requirements.txt`.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io/ using GitHub.
2. Choose **Create app** and select repository `arthnarad/f1-race-replay`.
3. Select branch `web-dashboard`.
4. Set **Main file path** to `web/app.py`.
5. Deploy.

The app dependencies are declared in `web/requirements.txt`. Streamlit Community Cloud checks for a dependency file next to the entrypoint before checking the repository root, so the desktop dependencies in root `requirements.txt` are not used for this web app. See the [Streamlit dependency documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies).

## Data sources and availability

### 2023 onwards: OpenF1

The web app uses the [OpenF1 API](https://openf1.org/docs/) for historical sessions from 2023 onwards. Its historical endpoints are free and do not require an API key or subscription. The adapter retrieves meeting/session metadata, lap and sector timing, driver information, session results, tyre stints, weather, and lap-level speed at two intermediate points and the speed trap.

The current OpenF1 high-frequency `car_data` request returned HTTP 500 for the selected session. The dashboard does not call `car_data` for OpenF1 sessions. For the requested lap animation, it uses the separate `location` endpoint, which returns approximate recorded X/Y coordinates at about 3.7 Hz. The app fetches one selected driver's chosen lap only after the user presses **LOAD CAR POSITION DATA**, caches the result, and uses Plotly frames for Play/Pause animation and timeline scrubbing. The driver's name and team colour are attached to the moving marker.

The location feed is approximate, has no lateral-position detail, and its coordinate origin is arbitrary. The app fetches a driver's session-wide location samples once, caches them, and selects the chosen lap's time window locally. If the lap timestamp is offset slightly from the position stream, it tries a nearest-sample alignment within a limited tolerance. A genuine lack of location samples is reported as unavailable data. For a multi-driver replay, up to four drivers can be selected. Each marker follows that driver's fastest completed lap; the animation synchronises markers by normalised lap progress, not by a shared race clock. The adjacent finishing-order panel uses the official session-result positions to identify the best and last classified drivers among the selected group. The animation is not a live feed, a precise GPS reconstruction, or a synchronised full-field race replay. Lap-level speed checkpoints remain separate from continuous speed/throttle/brake telemetry.

OpenF1 is an independent, unofficial data service. Its free tier documents limits of 3 requests per second and 30 requests per minute. The app caches historical responses and spaces uncached requests to reduce rate-limit errors. The API's location samples are approximately 3.7 Hz and are intended for estimating progress around the circuit, not precise GPS or lateral-placement analysis. Some endpoints or fields may be missing for individual sessions.

### Before 2023: FastF1

The app uses FastF1 for pre-2023 seasons. Current FastF1 archive access requires an active F1 TV Access, Pro or Premium subscription. For a private Streamlit deployment, credentials can be added under **App settings → Secrets** using `F1_USERNAME` and `F1_PASSWORD`. Do not commit credentials to GitHub or expose a public app authenticated with a personal subscription. See the [FastF1 authentication guide](https://docs.fastf1.dev/api_reference/accounts_auth.html).


### API request limits and telemetry loading

OpenF1's free historical API tier documents limits of 3 requests per second and 30 requests per minute. F1 RaceLab spaces uncached requests, applies a conservative local rolling-minute budget, and loads telemetry only when a user selects the relevant module's **Load** button. This is important because Streamlit reruns the script and renders the contents of all tabs, including tabs that are not currently visible. If a request is denied, the dashboard reports the HTTP/API reason and preserves the lap timing views. After a rate-limit notice, wait about one minute before retrying. See [OpenF1 rate limits](https://openf1.org/).

### Engineering-data limitations

For 2023+ OpenF1 sessions, no longitudinal acceleration is calculated because the public dashboard uses lap-level speed checkpoints and a separate position feed, not a continuous speed-time trace. For pre-2023 FastF1 sessions, where continuous telemetry is available, the app estimates longitudinal acceleration by differentiating speed (converted from km/h to m/s) with respect to telemetry time. This estimate is sensitive to sampling and measurement noise and is not a direct IMU measurement.

## Academic project framing

**Suggested title:** Web-Based Formula 1 Race Telemetry Visualisation and Vehicle Performance Analysis

**Objective:** Use historical motorsport telemetry to visualise lap performance and derive basic vehicle-dynamics indicators.

**Engineering concepts:** speed-distance profiles, longitudinal acceleration, braking inputs, lap/sector timing, tyre stint comparison and data-driven performance benchmarking.

**Method:** Retrieve session data via FastF1; clean and filter lap/telemetry records; calculate derived quantities; visualise with Plotly; interpret results with measurement limitations stated.

## Attribution

The original replay engine and desktop application are authored by [Tom Shaw](https://github.com/IAmTomShaw). This fork retains upstream attribution and adds the Streamlit web analytics interface. Formula 1 and team trademarks belong to their respective owners. This is an unofficial educational project.
