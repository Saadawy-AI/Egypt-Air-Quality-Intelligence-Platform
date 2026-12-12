from __future__ import annotations

import json
import os
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import pandas as pd
import psycopg
import streamlit as st
import plotly.express as px
from psycopg.conninfo import make_conninfo

from monitoring.oltp_repository import (
    fetch_alerts,
    fetch_control_actions,
    fetch_db_diagnostics,
    fetch_deliveries,
    fetch_delivery_attempts,
    fetch_delivery_summary,
    fetch_migrations,
    fetch_notifications,
    fetch_overview,
    fetch_preferences,
    fetch_recipients,
    fetch_service_history,
    fetch_services,
    fetch_table_stats,
    queue_test_notification,
    resolve_notification,
    suppress_alert,
    update_preferences,
)
from ui import apply_branding, reset_filters_button

TZ = ZoneInfo(os.getenv("PROJECT_TIMEZONE", "Africa/Cairo"))
FRESHNESS_MINUTES = int(os.getenv("OLTP_SERVICE_FRESHNESS_MINUTES", "5"))

st.set_page_config(
    page_title="Platform Operations Center | EAQI",
    page_icon="🛠️",
    layout="wide",
)
apply_branding()

st.title("Platform Operations Center")
st.caption(
    "Operational PostgreSQL (OLTP) • Docker service telemetry • Airflow orchestration • "
    "Anomaly and notification lifecycle • Africa/Cairo reporting time"
)
st.info(
    "This application reads and manages operational records only. "
    "Analytics facts and ML datasets remain in their separate Delta/Parquet domains. "
    "Infrastructure start/stop controls are intentionally not exposed here."
)


def db():
    return psycopg.connect(
        make_conninfo(
            host=os.environ["PGHOST"],
            port=os.getenv("PGPORT", "5432"),
            dbname=os.environ["PGDATABASE"],
            user=os.environ["PGUSER"],
            password=os.environ["PGPASSWORD"],
            connect_timeout=5,
            application_name="platform-operations-dashboard",
        )
    )


def read_db(function, *args, **kwargs):
    with db() as conn:
        return function(conn, *args, **kwargs)


def cairo_frame(rows, columns):
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    for column in columns:
        if column in frame.columns:
            values = pd.to_datetime(frame[column], errors="coerce", utc=True)
            frame[column] = values.dt.tz_convert(TZ)
    return frame


def show_table(rows, timestamp_columns=(), rename=None, height=360):
    frame = cairo_frame(rows, timestamp_columns)
    if rename:
        frame = frame.rename(columns=rename)
    if frame.empty:
        st.info("No records match the current filters.")
    else:
        st.dataframe(frame, width="stretch", hide_index=True, height=height)


def fmt_bytes(value):
    if value is None:
        return "—"
    value = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{value:,.1f} {unit}"
        value /= 1024
    return "—"


def airflow_snapshot(api_url, username, password):
    """Read Airflow DAG state only; never trigger or mutate DAGs."""
    api_url = (api_url or "").rstrip("/")
    if not api_url or not username or not password:
        return {"error": "Airflow API credentials are not configured.", "dags": []}
    root = api_url.removesuffix("/api/v2")
    try:
        auth_request = Request(
            root + "/auth/token",
            data=json.dumps({"username": username, "password": password}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(auth_request, timeout=8) as response:
            token = json.loads(response.read()).get("access_token")
        if not token:
            return {"error": "Airflow did not issue an access token.", "dags": []}
        headers = {"Authorization": "Bearer " + token}
        with urlopen(
            Request(api_url + "/dags?limit=100", headers=headers), timeout=8
        ) as response:
            dags = json.loads(response.read()).get("dags", [])
        rows = []
        for dag in dags:
            dag_id = dag.get("dag_id")
            if not dag_id:
                continue
            endpoint = (
                api_url
                + "/dags/"
                + quote(dag_id, safe="")
                + "/dagRuns?limit=1&order_by=-start_date"
            )
            try:
                with urlopen(Request(endpoint, headers=headers), timeout=6) as response:
                    runs = json.loads(response.read()).get("dag_runs", [])
                latest = runs[0] if runs else {}
                run_error = None
            except (HTTPError, URLError, TimeoutError) as exc:
                latest = {}
                run_error = type(exc).__name__
            rows.append(
                {
                    "DAG": dag_id,
                    "Paused": bool(dag.get("is_paused")),
                    "Latest state": latest.get("state", "no runs"),
                    "Run ID": latest.get("dag_run_id"),
                    "Start (UTC)": latest.get("start_date"),
                    "End (UTC)": latest.get("end_date"),
                    "Run lookup": run_error or "ok",
                }
            )
        return {"error": None, "dags": rows}
    except (HTTPError, URLError, TimeoutError, ValueError, KeyError) as exc:
        return {"error": f"Airflow API unavailable ({type(exc).__name__}).", "dags": []}


# Database connection and read models are loaded once per Streamlit rerun.
if st.button("Refresh live operational data", type="secondary"):
    st.rerun()

try:
    with db() as conn:
        overview = fetch_overview(conn, FRESHNESS_MINUTES)
        services = fetch_services(conn, freshness_minutes=FRESHNESS_MINUTES)
        all_services = fetch_services(
            conn, include_disabled=True, freshness_minutes=FRESHNESS_MINUTES
        )
        delivery_summary = fetch_delivery_summary(conn)
        recipients = fetch_recipients(conn)
        migrations = fetch_migrations(conn)
        db_diagnostics = fetch_db_diagnostics(conn)
        table_stats = fetch_table_stats(conn)
        control_actions = fetch_control_actions(conn, limit=100)
except Exception as exc:
    st.error(f"Operational database is unavailable ({type(exc).__name__}).")
    st.caption(
        "Check the PostgreSQL OLTP service, migration runner and private database network."
    )
    st.stop()

# Top-level operational status
m = st.columns(6)
m[0].metric("Monitored services", overview["monitored_services"])
m[1].metric("Running", overview["running_services"])
m[2].metric("Healthy", overview["healthy_services"])
m[3].metric("Unhealthy", overview["unhealthy_services"])
m[4].metric("Stale telemetry", overview["stale_services"])
m[5].metric("Open notifications", overview["open_notifications"])

sub = st.columns(4)
sub[0].metric("Unsent deliveries", overview["pending_deliveries"])
sub[1].metric("Failed deliveries", overview["failed_deliveries"])
sub[2].metric("Unresolved anomaly records", overview["unsuppressed_alerts"])
sub[3].metric("Control actions · 24h", overview["control_actions_24h"])

tabs = st.tabs(
    [
        "Overview",
        "Services",
        "Anomaly records",
        "Notifications",
        "Airflow",
        "Database & audit",
    ]
)

with tabs[0]:
    st.subheader("Operational health overview")
    status_counts = (
        pd.DataFrame(services)["dashboard_status"]
        .value_counts()
        .rename_axis("Status")
        .reset_index(name="Services")
        if services
        else pd.DataFrame(columns=["Status", "Services"])
    )
    left, right = st.columns([1.1, 1])
    with left:
        st.markdown("**Service status distribution**")
        if not status_counts.empty:
            status_fig = px.bar(
                status_counts,
                x="Services",
                y="Status",
                orientation="h",
                labels={"Services": "Services", "Status": "Status"},
            )
            status_fig.update_layout(height=280, template="plotly_white")
            st.plotly_chart(status_fig, width="stretch")
        else:
            st.info("No enabled services are registered.")
    with right:
        st.markdown("**Operational database**")
        st.metric("Database", db_diagnostics["database"])
        st.metric("Database size", db_diagnostics["database_size"])
        st.metric(
            "Last migration",
            migrations[-1]["version"] if migrations else "Not recorded",
        )
        st.caption(f"Connected as the non-superuser role: {db_diagnostics['role']}")
    st.divider()
    st.markdown("**Most recent service samples**")
    show_table(
        services[:12],
        timestamp_columns=("observed_at",),
        rename={
            "service_code": "Service",
            "service_name": "Name",
            "service_category": "Category",
            "dashboard_status": "Status",
            "observed_at": "Last sample (Cairo)",
            "restart_count": "Restarts",
            "cpu_percent": "CPU %",
        },
        height=330,
    )
    st.caption(
        f"Freshness threshold: {FRESHNESS_MINUTES} minutes. "
        "A running service without a Docker healthcheck is shown as running · no healthcheck, not failed."
    )
    st.divider()
    st.markdown("**Notification delivery distribution**")
    if delivery_summary:
        ds = pd.DataFrame(delivery_summary)
        st.dataframe(ds, width="stretch", hide_index=True)
    else:
        st.info("No notification deliveries have been recorded yet.")

with tabs[1]:
    st.subheader("Service inventory and telemetry")
    c1, c2, c3 = st.columns([2, 1.4, 1])
    st.session_state.setdefault("operations_service_search", "")
    st.session_state.setdefault("operations_service_category", "All")
    st.session_state.setdefault("operations_include_disabled", False)
    with c1:
        search = st.text_input(
            "Search services",
            placeholder="Name or service code",
            key="operations_service_search",
        )
    categories = sorted({row["service_category"] for row in all_services})
    with c2:
        category = st.selectbox(
            "Category", ["All"] + categories, key="operations_service_category"
        )
    with c3:
        include_disabled = st.toggle(
            "Include disabled", value=False, key="operations_include_disabled"
        )
    reset_filters_button(
        {
            "operations_service_search": "",
            "operations_service_category": "All",
            "operations_include_disabled": False,
        },
        key="reset_operations_service_filters",
    )
    filtered_services = read_db(
        fetch_services,
        search=search,
        category=None if category == "All" else category,
        include_disabled=include_disabled,
        freshness_minutes=FRESHNESS_MINUTES,
    )
    show_table(
        filtered_services,
        timestamp_columns=("observed_at",),
        rename={
            "service_code": "Service",
            "service_name": "Name",
            "service_category": "Category",
            "dashboard_status": "Status",
            "is_enabled": "Monitoring enabled",
            "observed_at": "Last sample (Cairo)",
            "restart_count": "Restarts",
            "cpu_percent": "CPU %",
            "memory_bytes": "Memory (bytes)",
        },
        height=390,
    )
    if filtered_services:
        options = {
            f"{row['service_name']} ({row['service_code']})": row["service_key"]
            for row in filtered_services
        }
        selected_label = st.selectbox("Service telemetry history", list(options))
        selected_key = options[selected_label]
        history = read_db(fetch_service_history, selected_key, hours=24)
        if history:
            hist = cairo_frame(history, ("observed_at",))
            hist = hist.set_index("observed_at")
            cpu = (
                pd.to_numeric(hist["cpu_percent"], errors="coerce")
                if "cpu_percent" in hist
                else pd.Series(dtype=float)
            )
            memory = (
                pd.to_numeric(hist["memory_bytes"], errors="coerce") / (1024**3)
                if "memory_bytes" in hist
                else pd.Series(dtype=float)
            )
            h1, h2 = st.columns(2)
            with h1:
                st.markdown("**CPU utilization**")
                if cpu.notna().any():
                    cpu_frame = cpu.dropna().rename("CPU %").reset_index()
                    cpu_fig = px.line(
                        cpu_frame, x="observed_at", y="CPU %", markers=True
                    )
                    cpu_fig.update_layout(height=260, template="plotly_white")
                    st.plotly_chart(cpu_fig, width="stretch")
                else:
                    st.info("CPU samples are not available for this service.")
            with h2:
                st.markdown("**Memory usage**")
                if memory.notna().any():
                    memory_frame = memory.dropna().rename("Memory (GB)").reset_index()
                    memory_fig = px.line(
                        memory_frame, x="observed_at", y="Memory (GB)", markers=True
                    )
                    memory_fig.update_layout(height=260, template="plotly_white")
                    st.plotly_chart(memory_fig, width="stretch")
                else:
                    st.info("Memory samples are not available for this service.")
            with st.expander("Raw service event history"):
                show_table(
                    history[-100:], timestamp_columns=("observed_at",), height=280
                )
        else:
            st.info("No service history was recorded in the last 24 hours.")
    st.caption(
        "The dashboard is observational only. It does not stop, start, restart, remove, or reconfigure containers."
    )

with tabs[2]:
    st.subheader("Anomaly record review")
    st.info(
        "The hourly anomaly detector is currently parked. Records shown here are persisted historical OLTP events; "
        "this page does not imply that new pollutant anomaly scoring is running."
    )
    alert_severity = st.selectbox(
        "Severity filter", ["All", "critical", "warning"], key="alert_severity"
    )
    include_suppressed_alerts = st.toggle("Include suppressed records", value=False)
    alert_rows = read_db(
        fetch_alerts,
        include_suppressed=include_suppressed_alerts,
        severity=None if alert_severity == "All" else alert_severity,
        limit=200,
    )
    show_table(
        alert_rows,
        timestamp_columns=(
            "window_start",
            "created_at",
            "telegram_sent_at",
            "suppressed_at",
        ),
        rename={
            "alert_id": "Alert ID",
            "source_name": "Source",
            "governorate_name": "Governorate",
            "metric_name": "Metric",
            "observed_value": "Observed",
            "baseline_median": "Baseline median",
            "deviation_score": "Deviation score",
            "severity": "Severity",
            "created_at": "Created (Cairo)",
            "suppression_reason": "Suppression reason",
        },
        height=390,
    )
    unsuppressed = [row for row in alert_rows if row["suppressed_at"] is None]
    if unsuppressed:
        with st.form("suppress_alert_form"):
            ids = {
                f"#{row['alert_id']} · {row['governorate_name']} · {row['metric_name']}": row[
                    "alert_id"
                ]
                for row in unsuppressed
            }
            chosen = st.selectbox("Select an alert to suppress", list(ids))
            reason = st.text_input("Suppression reason", max_chars=500)
            confirm = st.form_submit_button("Record suppression")
        if confirm:
            if not reason.strip():
                st.error("Enter a reason before recording suppression.")
            else:
                try:
                    with db() as c:
                        result = suppress_alert(c, ids[chosen], reason)
                    st.success(
                        "Alert suppression recorded."
                        if result
                        else "Alert was already suppressed."
                    )
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not update the alert ({type(exc).__name__}).")

with tabs[3]:
    st.subheader("Notification event and delivery center")
    f1, f2, f3 = st.columns(3)
    with f1:
        event_status = st.selectbox(
            "Event status",
            ["All", "open", "resolved", "suppressed"],
            key="event_status",
        )
    with f2:
        event_severity = st.selectbox(
            "Severity", ["All", "critical", "warning", "info"], key="event_severity"
        )
    with f3:
        event_search = st.text_input(
            "Find an event",
            key="event_search",
            placeholder="Title, message or event key",
        )
    event_rows = read_db(
        fetch_notifications,
        status=None if event_status == "All" else event_status,
        severity=None if event_severity == "All" else event_severity,
        search=event_search,
        limit=150,
    )
    show_table(
        event_rows,
        timestamp_columns=("first_seen_at", "last_seen_at", "resolved_at"),
        rename={
            "notification_id": "ID",
            "category": "Category",
            "severity": "Severity",
            "title": "Event",
            "status": "Status",
            "first_seen_at": "First seen (Cairo)",
            "last_seen_at": "Last seen (Cairo)",
            "delivery_states": "Delivery states",
            "delivery_count": "Deliveries",
        },
        height=360,
    )
    open_events = [row for row in event_rows if row["status"] == "open"]
    if open_events:
        labels = {
            f"#{row['notification_id']} · {row['category']} · {row['title']}": row[
                "notification_id"
            ]
            for row in open_events
        }
        with st.form("resolve_notification_form"):
            chosen_event = st.selectbox("Resolve an open event", list(labels))
            submitted = st.form_submit_button("Mark event as resolved")
        if submitted:
            with db() as c:
                changed = resolve_notification(c, labels[chosen_event])
            st.success("Event resolved." if changed else "Event is no longer open.")
            st.rerun()

    st.divider()
    st.markdown("**Delivery queue and retry history**")
    delivery_status = st.selectbox(
        "Delivery status",
        ["All", "pending", "sent", "failed", "suppressed"],
        key="delivery_status",
    )
    delivery_rows = read_db(
        fetch_deliveries,
        status=None if delivery_status == "All" else delivery_status,
        limit=100,
    )
    show_table(
        delivery_rows,
        timestamp_columns=("attempted_at", "sent_at"),
        rename={
            "delivery_id": "Delivery ID",
            "category": "Category",
            "severity": "Severity",
            "title": "Event",
            "status": "Status",
            "attempt_count": "Attempts",
            "attempted_at": "Last attempt (Cairo)",
            "sent_at": "Sent (Cairo)",
            "last_error": "Last error type",
            "recipient_suffix": "Recipient · last 4",
        },
        height=300,
    )
    if delivery_rows:
        delivery_options = {
            f"#{row['delivery_id']} · {row['status']} · {row['title']}": row[
                "delivery_id"
            ]
            for row in delivery_rows
        }
        chosen_delivery = st.selectbox(
            "Delivery attempt details", list(delivery_options)
        )
        attempts = read_db(fetch_delivery_attempts, delivery_options[chosen_delivery])
        show_table(attempts, timestamp_columns=("attempted_at",), height=220)

    st.divider()
    st.markdown("**Telegram preferences**")
    if recipients:
        recipient_options = {
            f"{row['display_name'] or row['channel']} · ****{row['recipient_suffix']}": row[
                "recipient_id"
            ]
            for row in recipients
        }
        selected_recipient = st.selectbox("Recipient", list(recipient_options))
        preference_rows = read_db(
            fetch_preferences, recipient_options[selected_recipient]
        )
        if preference_rows:
            with st.form("notification_preferences_form"):
                submitted_values = []
                for row in preference_rows:
                    a, b, c = st.columns([1.8, 1, 1.5])
                    a.write(row["category"].replace("_", " ").title())
                    enabled = b.toggle(
                        "Enabled",
                        value=row["enabled"],
                        key=f"enabled_{row['preference_id']}",
                    )
                    severities = ["critical", "warning", "info", "off"]
                    severity = c.selectbox(
                        "Minimum severity",
                        severities,
                        index=severities.index(row["min_severity"])
                        if row["min_severity"] in severities
                        else 1,
                        key=f"severity_{row['preference_id']}",
                    )
                    cooldown = st.number_input(
                        f"Cooldown minutes · {row['category']}",
                        min_value=0,
                        max_value=10080,
                        value=int(row["cooldown_seconds"] // 60),
                        step=5,
                        key=f"cooldown_{row['preference_id']}",
                    )
                    submitted_values.append(
                        {
                            "preference_id": row["preference_id"],
                            "enabled": enabled,
                            "min_severity": severity,
                            "cooldown_seconds": int(cooldown * 60),
                        }
                    )
                save_preferences = st.form_submit_button(
                    "Save notification preferences"
                )
            if save_preferences:
                try:
                    with db() as c:
                        updated = update_preferences(
                            c, recipient_options[selected_recipient], submitted_values
                        )
                    st.success(f"Saved {updated} preference records.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"Could not save preferences ({type(exc).__name__}).")
        else:
            st.info("No notification preferences are configured for this recipient.")
    else:
        st.info(
            "No Telegram recipients are registered. Configure the worker's recipient in the ignored environment file."
        )

    with st.expander("Queue a Telegram test event"):
        st.info(
            "Queueing this event can send an external Telegram message if worker credentials and an active recipient are configured."
        )
        confirmed = st.checkbox("I understand this may send an external test message.")
        if st.button("Queue test event", disabled=not confirmed):
            event_key = "operations-test:" + datetime.now(TZ).strftime(
                "%Y%m%dT%H%M%S%z"
            )
            with db() as c:
                queued = queue_test_notification(c, event_key)
            st.success(
                "Test event queued for the notification worker."
                if queued
                else "Test event already exists."
            )

with tabs[4]:
    st.subheader("Airflow orchestration monitoring")
    st.caption(
        "Read-only DAG and latest-run visibility. Task logs and manual operations remain in Airflow."
    )
    api_url = os.getenv("AIRFLOW_API_URL", "")
    airflow_user = os.getenv("AIRFLOW_API_USER", "")
    airflow_password = os.getenv("AIRFLOW_API_PASSWORD", "")
    with st.spinner("Reading Airflow DAG state..."):
        airflow = airflow_snapshot(api_url, airflow_user, airflow_password)
    if airflow["error"]:
        st.info(airflow["error"])
    elif airflow["dags"]:
        dags = cairo_frame(airflow["dags"], ("Start (UTC)", "End (UTC)"))
        dags = dags.rename(
            columns={"Start (UTC)": "Start (Cairo)", "End (UTC)": "End (Cairo)"}
        )
        st.dataframe(dags, width="stretch", hide_index=True, height=420)
        running = sum(row["Latest state"] == "running" for row in airflow["dags"])
        failed = sum(row["Latest state"] == "failed" for row in airflow["dags"])
        paused = sum(row["Paused"] for row in airflow["dags"])
        a, b, c = st.columns(3)
        a.metric("Visible DAGs", len(airflow["dags"]))
        b.metric("Latest failed", failed)
        c.metric("Paused", paused)
        if running:
            st.caption(f"{running} latest DAG run(s) currently marked running.")
    else:
        st.info("Airflow returned no DAG records.")
    link = os.getenv("AIRFLOW_UI_URL", "http://localhost:8082")
    st.link_button("Open Airflow UI", link)

with tabs[5]:
    st.subheader("Operational database diagnostics")
    d1, d2, d3 = st.columns(3)
    d1.metric("Database", db_diagnostics["database"])
    d2.metric("Size", db_diagnostics["database_size"])
    d3.metric("Migration versions", len(migrations))
    st.caption(
        f"PostgreSQL role: {db_diagnostics['role']} • Server started: {db_diagnostics['server_started_at']}"
    )
    with st.expander("PostgreSQL version"):
        st.code(db_diagnostics["version"], language="text")

    st.markdown("**Applied OLTP migrations**")
    show_table(migrations, timestamp_columns=("applied_at",), height=220)
    st.markdown("**Table sizes and estimated row counts**")
    show_table(
        table_stats, timestamp_columns=("last_analyze", "last_autoanalyze"), height=300
    )

    st.divider()
    st.markdown("**Recent control-action audit**")
    show_table(
        control_actions,
        timestamp_columns=("requested_at", "completed_at"),
        rename={
            "action_id": "Action ID",
            "actor": "Actor",
            "service_code": "Service",
            "action": "Action",
            "result": "Result",
            "request_id": "Request ID",
            "details": "Details",
        },
        height=280,
    )
    st.caption(
        "The OLTP database is an application-operations store. It does not contain the Analytics DWH, ML feature dataset, or Airflow metadata database."
    )

st.divider()
st.caption(
    "EAQI OLTP • PostgreSQL 16 • least-privilege non-superuser application role • "
    "read-only infrastructure telemetry • notification lifecycle and audit • all display times in Africa/Cairo"
)
