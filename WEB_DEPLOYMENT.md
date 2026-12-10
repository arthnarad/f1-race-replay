# F1 RaceLab — Race Replay & Engineering Analytics

A web dashboard extension for the original [F1 Race Replay](https://github.com/IAmTomShaw/f1-race-replay) project. The original Arcade/PySide6 desktop application remains available through `main.py`; this fork adds a separate Streamlit deployment entry point in `web/app.py`.

## Web application features

- Season, Grand Prix and session selection
- Comparative lap-progress replay with a track map and distance-progress scrubber
- Lap-time progression, classification and sector comparisons
- Driver telemetry comparison: speed, throttle and brake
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

## Data availability

FastF1 retrieves historical timing and telemetry from its supported data providers and caches downloads. First-time loads can be slow. Availability varies by event and data source. Some telemetry may be restricted by provider authentication requirements; when telemetry fails, the dashboard attempts to load lap timing and classification without it. See the [FastF1 documentation](https://docs.fastf1.dev/).

Longitudinal acceleration is estimated by differentiating speed (converted from km/h to m/s) with respect to telemetry time. It is sensitive to sampling and measurement noise; treat it as an educational estimate, not a direct instrumented vehicle measurement. A circuit path is reconstructed from telemetry coordinates; it is not a surveyed track map.

## Academic project framing

**Suggested title:** Web-Based Formula 1 Race Telemetry Visualisation and Vehicle Performance Analysis

**Objective:** Use historical motorsport telemetry to visualise lap performance and derive basic vehicle-dynamics indicators.

**Engineering concepts:** speed-distance profiles, longitudinal acceleration, braking inputs, lap/sector timing, tyre stint comparison and data-driven performance benchmarking.

**Method:** Retrieve session data via FastF1; clean and filter lap/telemetry records; calculate derived quantities; visualise with Plotly; interpret results with measurement limitations stated.

## Attribution

The original replay engine and desktop application are authored by [Tom Shaw](https://github.com/IAmTomShaw). This fork retains upstream attribution and adds the Streamlit web analytics interface. Formula 1 and team trademarks belong to their respective owners. This is an unofficial educational project.
