# EAQI Daily Rolling Five-Day Forecast Refresh

**Implemented:** 11 December 2026
**Schedule:** Daily at 06:30 Cairo time, with retries every two hours through 14:30.

## What happens each day

1. Windows Task Scheduler starts the local publisher.
2. The publisher runs the existing NOAA GFS 0.25° → feature engineering → CatBoost PM2.5/PM10 → weighted daily AQI workflow.
3. It forecasts the next five Cairo-local dates (tomorrow through D+5).
4. It validates 26 governorates × 5 days, 130 daily records, 780 period/pollutant predictions, the run manifest SHA-256 and research release gates.
5. It exports CSV and Excel and atomically refreshes the stable dashboard directory:
   data/processed/current_research_forecasts/current/
6. Streamlit reads that stable directory through a read-only Docker mount. New page loads/reruns display the newest published batch.

## Task details

- Task name: EAQI Daily Five-Day Research Forecast
- User context: interactive current Windows user (MOHAMOSTA\\moham).
- Trigger: daily 06:30; repeat every 2 hours for 8 hours (06:30, 08:30, 10:30, 12:30, 14:30).
- The publisher skips duplicate runs once a valid batch for the next target date is published.
- A filesystem lock prevents concurrent publication.
- Logs: logs/eaqi_daily_forecast/daily_publish.log.
- Immutable model/raw outputs remain in individual timestamped batch directories; only dashboard-facing CSV/XLSX/manifest are replaced in current/.

## First immediate run

A manual task run at 00:16 Cairo on 11 December correctly refused to publish 12–16 December because the available UTC-date GFS cycles required a forecast lead beyond the trained model's 138-hour feature horizon. No invalid or partial data was published. The task remains enabled and will retry at 06:30 when the current-day 00Z cycle should cover the supported horizon; later retries provide additional opportunities if GFS publication is delayed.

## Important operating conditions

- The Windows machine must be powered on, awake, and the user must be logged in. The task is configured as Interactive only; it does not run while logged out.
- The task is local. It requires internet access to NOAA/NCEP NOMADS and the local Anaconda Python environment.
- The dashboard is local at http://localhost:18501; it is not public deployment.
- The forecast remains research-only: CAMS EAC4 modeled-reanalysis target semantics, not independent ground-station truth; GFS publication availability is not independently verified; AQI uses US EPA 2024 PM breakpoints, not an official Egyptian national AQI.
- If GFS is delayed or no supported complete cycle is available by 14:30, the last successful batch remains visible and the failure is recorded in the log. No stale batch is relabeled as current.
