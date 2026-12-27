import pandas as pd
import streamlit as st

from dashboard.components import fetch_api

# Container name and its job in a few words, in the order the data moves
JOBS = {
    "ingestor": "Fetches the data every few minutes",
    "rabbitmq": "Keeps the queue of batches",
    "worker": "Clean and save the batches",
    "postgres": "Keeps the data for ever",
    "redis": "Passes on new earthquakes",
    "backend": "The API, answers this page",
    "dashboard": "This page",
    "prometheus": "Collects numbers and checks alerts",
    "pushgateway": "Keeps the ingestor's numbers",
    "grafana": "Draws the numbers",
}


def show_containers(containers):
    """
    One box for each container, with its state right now.
    """
    boxes = ""

    for name, job in JOBS.items():

        if name in containers["up"]:
            running = containers["up"][name]
        elif name == "worker":
            running = None if containers["workers_connected"] is None else containers["workers_connected"] > 0
        elif name == "ingestor":
            seconds = containers["seconds_since_ingestion"]
            running = None if seconds is None else seconds < 900
        else:
            # The API answered and this page is open, so both are running
            running = True

        state = {True: "up", False: "down", None: "unknown"}[running]
        text = {True: "Running", False: "Stopped", None: "Not known"}[running]

        if name == "worker" and running is not None:
            text = f"{containers['workers_connected']} of {containers['workers_expected']}"

        if name == "ingestor" and running:
            text = f"{seconds // 60} min {seconds % 60} s ago"

        boxes += f'<div class="box {state}"><i>{text}</i><b>{name}</b><span>{job}</span></div>'

    st.html(f'<div class="flow">{boxes}</div>')


def show_queue_numbers(containers, status):

    def text(value):
        return "?" if value is None else value

    columns = st.columns(5)
    columns[0].metric("Workers connected", text(containers["workers_connected"]), border=True)
    columns[1].metric("Batches waiting", text(containers["batches_waiting"]), border=True)
    columns[2].metric("Being processed", text(status and status["processing"]), border=True)
    columns[3].metric("Batches done", text(status and status["done"]), border=True)
    columns[4].metric("Dead-letter queue", text(containers["dead_letter"]), border=True)


def show_workers():

    workers = fetch_api("/workers")

    if workers is None:
        st.info("The worker list comes from Prometheus and PostgreSQL. One of them is not answering.")
        return

    if not workers:
        st.warning("No worker is running")
        return

    st.dataframe(
        pd.DataFrame({
            "Worker (container ID)": [worker["worker"] for worker in workers],
            "Now": ["Busy" if worker["busy"] else "Waiting" for worker in workers],
            "Batches done": [worker["batches_done"] for worker in workers],
        }),
        hide_index=True, width="stretch"
    )


def show_batches(limit=10):

    batches = fetch_api("/batches", {"limit": limit})

    if not batches:
        st.info("No batches to show")
        return

    batches_df = pd.DataFrame(batches)
    columns = ["batch_id", "status", "attempts", "worker", "record_count", "error"]
    st.dataframe(batches_df[columns], hide_index=True, width="stretch")


def show_alerts():

    alerts = fetch_api("/alerts")

    if alerts is None:
        st.info("Prometheus is not answering, so the alerts are not known")
        return

    signs = {"inactive": "🟢 OK", "pending": "🟠 Waiting", "firing": "🔴 FIRING"}

    st.dataframe(
        pd.DataFrame({
            "Alert": [alert["alert"] for alert in alerts],
            "State": [signs[alert["state"]] for alert in alerts],
            "Meaning": [alert["meaning"] for alert in alerts],
        }),
        hide_index=True, width="stretch"
    )


@st.fragment(run_every=3)
def live_status():
    """
    Everything in this part is asked again every 3 seconds.
    """
    containers = fetch_api("/containers")

    if containers is None:
        st.error("The API (backend container) is not answering. Start it with: docker compose up -d")
        return

    show_containers(containers)
    show_queue_numbers(containers, fetch_api("/pipeline-status"))

    left, right = st.columns(2)

    with left:
        st.subheader("Workers")
        show_workers()
    with right:
        st.subheader("Alerts")
        show_alerts()

    st.subheader("Newest batches")
    show_batches()


def show_pipeline_page():

    live_status()

    st.subheader("Open the other tools")
    columns = st.columns(4)
    columns[0].link_button("Grafana", "http://localhost:3000", width="stretch")
    columns[1].link_button("Prometheus targets", "http://localhost:9090/targets", width="stretch")
    columns[2].link_button("RabbitMQ", "http://localhost:15672", width="stretch")
    columns[3].link_button("API docs", "http://localhost:8000/docs", width="stretch")
