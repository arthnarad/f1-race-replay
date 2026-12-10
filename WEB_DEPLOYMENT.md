# F1 RaceLab — Race Replay & Engineering Analytics

A web dashboard extension for the original [F1 Race Replay](https://github.com/IAmTomShaw/f1-race-replay) project. The original Arcade/PySide6 desktop application remains available through `main.py`; this fork adds a separate Streamlit deployment entry point.

## Web application

The Streamlit app provides:
- Season, Grand Prix and session selection
- Lap-time progression and classification
- Sector time comparisons
- Driver telemetry comparisons (speed, throttle and brake)
- Tyre compound and stint analysis
- Engineering views with estimated longitudinal acceleration
- Session lap data export to CSV

## Run locally

Python 3.11 is recommended.

```bash
git clone https://github.com/arthnarad/f1-race-replay.git
cd f1-race-replay
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements-web.txt
streamlit run app.py
```

The original desktop requirements remain in `requirements.txt`. To run the desktop app, follow the upstream project's instructions.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io/ using GitHub.
2. Select repository `arthnarad/f1-race-replay`.
3. Select branch `web-dashboard` (or merge the branch into main first).
4. Set the main file path to `app.py`.
5. Deploy.

Streamlit Cloud installs packages from `requirements-web.txt` only when that file is selected as the dependency file in advanced settings; alternatively rename it to `requirements.txt` for a deployment-only repository. Because the repository's root `requirements.txt` contains desktop GUI dependencies, the simplest reliable Streamlit Cloud setup is to configure the app's dependency file to `requirements-web.txt` if that option is available. If not, merge the web dependencies into a separate deployment branch with root `requirements.txt` containing only the web stack.

## Data access and limitations

FastF1 retrieves timing and telemetry from its supported data providers and caches downloads. First-time loads can be slow. Some sessions/data fields may be unavailable; FastF1's F1TV authentication requirements can apply to certain telemetry. No live timing or guaranteed current-season feed is claimed.

Longitudinal acceleration is estimated by differentiating speed (converted from km/h to m/s) with respect to telemetry time. It is sensitive to sampling and measurement noise; treat it as an educational estimate, not an instrumented vehicle measurement.

## Academic project framing

**Title:** Web-Based Formula 1 Race Telemetry Visualisation and Vehicle Performance Analysis

**Objective:** Use historical motorsport telemetry to visualise lap performance and derive basic vehicle-dynamics indicators.

**Engineering concepts:** speed-distance profiles, longitudinal acceleration, braking zones, lap/sector timing, tyre stint comparison and data-driven performance benchmarking.

**Method:** Retrieve session data via FastF1; clean and filter lap/telemetry records; calculate derived quantities; visualise with Plotly; interpret results with stated measurement limitations.

## Attribution

The original replay engine and desktop application are authored by [Tom Shaw](https://github.com/IAmTomShaw). This fork retains upstream attribution and adds the Streamlit web analytics interface. Formula 1 and team trademarks belong to their respective owners. This is an unofficial educational project.
