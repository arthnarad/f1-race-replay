# Project Report — F1 RaceLab

## 1. Project title

**Web-Based Formula 1 Race Telemetry Visualisation and Vehicle Performance Analysis**

## 2. Problem statement

Motorsport sessions produce high-volume timing, position and car telemetry data. Raw tables are difficult to interpret quickly, and desktop-only replay tools can be inconvenient to access across devices. This project builds a browser-based analysis workspace that turns supported historical Formula 1 session data into interactive visualisations and basic engineering indicators.

## 3. Aim

To develop a web application for exploring Formula 1 session performance and demonstrating how telemetry can be used for comparative vehicle-performance analysis.

## 4. Objectives

1. Retrieve historical session, lap, weather and lap-level checkpoint-speed data through OpenF1 (2023 onwards); use FastF1 for earlier sessions where authenticated telemetry is available.
2. Present session classification, lap-time progression and sector comparisons.
3. Compare selected drivers using speed, throttle and brake traces.
4. Visualise a track path and provide an animated replay for up to four selected drivers, with driver-labelled markers, Play/Pause controls and a timeline scrubber.
5. Compare the selected drivers' actual official session finishing positions, identifying the best and last classified drivers within the selected group.
5. Summarise tyre compounds and stints.
6. Estimate longitudinal acceleration from speed and time data, while explaining measurement limitations.
7. Provide filtered lap data for export and further analysis.

## 5. Tools and technologies

| Component | Technology | Purpose |
|---|---|---|
| Programming language | Python 3.11 | Application logic and calculations |
| Data source/API | OpenF1 and FastF1 | OpenF1 lap timing and speed checkpoints from 2023 onwards; FastF1 for earlier authenticated telemetry |
| Data processing | Pandas, NumPy | Cleaning, filtering and numerical operations |
| Web interface | Streamlit | Interactive browser application |
| Visualisation | Plotly | Interactive charts and track plots |
| Version control | Git and GitHub | Source management and collaboration |
| Deployment | Streamlit Community Cloud | Public web hosting |

## 6. System architecture

1. **Data retrieval:** The selected season, event and session are routed to OpenF1 for seasons from 2023 onwards, and to FastF1 for earlier seasons.
2. **Data loading:** For OpenF1, session and driver identifiers are used to retrieve lap timing, sector times, results, stints, weather and telemetry. For pre-2023 FastF1 requests, archive access may require F1 TV authentication. Missing lap data is checked before downstream analysis.
3. **Processing:** Pandas filters driver laps and calculates lap/sector metrics. NumPy is used for numerical operations. OpenF1 requests are cached, spaced and kept within a conservative rolling-minute request budget. Replay locations, positions, intervals and event feeds are fetched only when a user requests the race replay.
4. **Engineering calculation:** Speed is converted from km/h to m/s. Longitudinal acceleration is estimated using a finite difference.
5. **Race replay synchronisation:** Up to four selected drivers' location streams are aligned on a common UTC timeline. The replay first computes the common time overlap covered by all selected drivers. For each frame, each marker's X/Y coordinate is linearly interpolated between the driver's neighbouring recorded location samples at the same shared timestamp. Position and interval snapshots are aligned using as-of timestamps; race-control, overtake and pit events are attached to the replay clock.
6. **Visualisation:** Plotly renders the shared-clock replay, timing, telemetry, tyre, track and engineering plots.
7. **Presentation/export:** Streamlit presents the analysis and offers a CSV export of filtered lap data.

## 7. Engineering methodology

### 7.1 Speed conversion

FastF1 telemetry speed is represented in km/h. Convert it to m/s before calculating acceleration:

\[
v_{m/s}=\frac{v_{km/h}}{3.6}
\]

### 7.2 Longitudinal acceleration estimate

For two successive telemetry samples:

\[
a_x \approx \frac{v_i-v_{i-1}}{t_i-t_{i-1}}
\]

where speed is in m/s and time is in seconds. Positive values indicate increasing speed; negative values indicate deceleration.

This is a finite-difference estimate. It can amplify noise from sampling, interpolation and speed measurement. It should not be presented as a direct IMU measurement or as a direct calculation of tyre force.

### 7.3 Comparative lap-progress view

For each selected driver, the application obtains that driver's fastest available lap and telemetry coordinates. The slider selects a percentage of that lap's total distance. The displayed marker is placed at the nearest telemetry sample for that percentage.

The view compares positions at equivalent *normalised lap-distance progress*. It is not synchronised to a shared race clock and is not a substitute for a full-field race replay.

### 7.4 Tyre and stint analysis

Lap records are grouped by driver, stint and compound. The application reports stint lap ranges, lap counts, mean lap time and best lap time. These summaries support exploratory comparisons; they do not by themselves isolate tyre degradation from fuel load, traffic, track evolution, weather or driver pace.

## 8. Main application modules

- **Race Dashboard:** Three-panel motorsport control interface with winner spotlight and classification at left; event/circuit and multi-driver replay in the centre; lap-time chart, sector analysis, weather and tyre mix at right. The centre panel draws the circuit outline from recorded OpenF1 X/Y location samples and overlays up to four team-coloured, driver-labelled markers using the same raw coordinate system. The selected cars are synchronised by a shared UTC race clock, with position, gap, lap and event data attached to each timestamp. Play/Pause controls and a race-clock timeline are integrated into the dashboard rather than a separate tab. Replay is a historical reconstruction, not a live broadcast feed; it is limited to the selected drivers and uses approximate sampled position data.
- **Driver Comparison:** Lap-time, sector-time, intermediate-speed and speed-trap comparisons. Continuous speed/throttle/brake/gear traces are available only for FastF1 sessions where authenticated telemetry can be loaded.
- **Tyre Strategy:** Compound and stint summaries with lap-time scatter plots.
- **Engineering:** FastF1 telemetry-derived vehicle-dynamics views where continuous authenticated telemetry is available; OpenF1 mode uses lap-level performance indicators and checkpoint speeds.
- **Raw Data:** Driver filtering, lap table and CSV export.

## 9. Limitations

- OpenF1 is an independent, unofficial API. Its free historical coverage begins in 2023 and is subject to documented limits of 3 requests per second and 30 requests per minute; F1 RaceLab reserves headroom below that published limit.
- OpenF1's lap endpoint provides intermediate and speed-trap checkpoint speeds, not continuous car telemetry. The public dashboard avoids the failing high-frequency `car_data` endpoint. For race replay, it requests session-wide `location` samples for up to four selected drivers and aligns their approximate positions to a shared UTC timeline.
- FastF1 access to pre-2023 archive data requires an active F1 TV Access, Pro or Premium subscription.
- Data availability and fields vary by season and session.
- OpenF1 track-location samples are approximate and sampled at about 3.7 Hz; they do not provide precise GPS or lateral-position information.
- Race replay is limited to four user-selected drivers, not the complete 20-car field. Playback uses a capped frame count and is accelerated; frames may skip several seconds.
- The displayed elapsed clock starts at the earliest recorded location sample among selected drivers, not necessarily the official lights-out timestamp.
- Position and interval feeds are sparse snapshots; lap-start timestamps are approximate. Overtake events may include position changes resulting from pit stops or penalties and may be incomplete.
- Derived acceleration is sensitive to sampling and measurement noise.
- Tyre comparisons are descriptive and do not establish causation.
- This is an educational, unofficial project and is not affiliated with Formula 1 or its teams.

## 10. Future scope

- Sector-based braking-point and corner-entry comparisons if a reliable high-frequency telemetry source is available.
- Regression-based tyre performance analysis with controls for confounding variables.
- Pit-stop timing and undercut/overcut strategy analysis.
- Downloadable engineering report for a selected event and driver.
- User-selectable reference laps and more detailed driver overlays.

## 11. References

- [OpenF1 API documentation](https://openf1.org/docs/) — location endpoint, sampled position data, and historical-data access
- [FastF1 documentation](https://docs.fastf1.dev/)
- [FastF1 account authentication](https://docs.fastf1.dev/api_reference/accounts_auth.html)
- [Streamlit Community Cloud documentation](https://docs.streamlit.io/deploy/streamlit-community-cloud)
- [Original F1 Race Replay repository](https://github.com/IAmTomShaw/f1-race-replay)

## 12. Attribution

The original desktop replay code belongs to its upstream author, [Tom Shaw](https://github.com/IAmTomShaw). This fork adds the web analytics interface and this project documentation. Preserve the upstream project's licence and attribution when distributing or modifying its code.
