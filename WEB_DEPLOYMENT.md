# F1 RaceLab — Race Replay & Engineering Analytics

A web dashboard extension for the original [F1 Race Replay](https://github.com/IAmTomShaw/f1-race-replay) project. The original Arcade/PySide6 desktop application remains available through `main.py`; this fork adds a separate Streamlit deployment entry point in `web/app.py`.

## Web application features

- Season, Grand Prix and session selection
- Three-panel race-control dashboard inspired by professional motorsport timing displays, with session KPIs, official classification, circuit layout, pace comparison, lap-time trends, sector analysis, track conditions and tyre mix
- OpenF1 historical-data support for 2023 onwards; FastF1 for earlier sessions
- Race Dashboard embeds a synchronized multi-car race replay in the centre circuit panel; choose up to four drivers and animate their recorded positions against one shared UTC race clock
- Race replay includes time-stamped position updates, gaps to leader and car ahead, approximate lap counter, race-control messages, recorded overtakes and pit-stop events
- Play/Pause controls and a race-clock timeline are included; all selected cars move at the same replay timestamp rather than being aligned by individual fastest-lap progress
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

The current OpenF1 high-frequency `car_data` request returned HTTP 500 for the selected session. The dashboard does not call `car_data` for OpenF1 replay. It uses the separate `location` endpoint for approximate recorded X/Y car positions (about 3.7 samples per second). The replay retrieves and caches session-wide location records for up to four selected drivers.

For each animation frame, the app uses one shared UTC timestamp inside the common time window covered by every selected driver. Each car marker's X/Y position is linearly interpolated between that driver's neighbouring recorded location samples at the shared timestamp. This keeps the markers visible between sampled records without extrapolating beyond a driver's recorded time range. The circuit outline is drawn from recorded X/Y samples in the same coordinate system as the markers, with equal X/Y scaling. The `position` endpoint supplies current classification-position snapshots, and `intervals` supplies time gaps to the leader and car ahead. The lap counter is inferred from approximate lap-start timestamps. `race_control`, `overtakes` and `pit` endpoints provide the event timeline. Plotly frames provide Play/Pause and race-clock timeline controls.

This is a historical reconstruction, not a live feed. OpenF1 location coordinates are approximate and do not describe lateral placement (left/right side of the track). Position and interval data are sparse snapshots; intervals are documented as updating about every four seconds during races. The replay uses a capped number of sampled frames to keep the browser responsive, so playback is accelerated and each frame may skip several seconds of race time. The displayed T+ clock begins at the earliest recorded position sample among the selected drivers; it is not guaranteed to match the official lights-out timestamp. The user selects up to four drivers; this is not yet an automatic all-20-car field replay. OpenF1 notes that overtake records may include position changes from pit stops or penalties and may be incomplete. Race gaps or event feeds can be missing for some sessions or drivers. Lap-level speed checkpoints remain separate from continuous speed/throttle/brake telemetry.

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
