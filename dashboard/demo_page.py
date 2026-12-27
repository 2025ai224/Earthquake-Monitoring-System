import pandas as pd
import streamlit as st

from dashboard.components import fetch_api, run_demo_job
from dashboard.pipeline_page import show_alerts, show_batches, show_containers, show_queue_numbers, show_workers

# One entry for each test. "job" is a button that calls the API, "commands" are typed in the terminal.
TESTS = {
    "Scaling: 1 worker, then 4": {
        "steps": [
            ("Keep only one worker", "docker compose up -d --scale worker=1", None),
            ("Queue 50 batches and wait until they are done", None, "burst"),
            ("Now run four workers", "docker compose up -d --scale worker=4", None),
            ("Queue 50 batches again", None, "burst"),
            ("Back to normal", "docker compose up -d --scale worker=3", None),
        ],
        "see": "The table below shows both runs. Four workers finish more batches per minute. "
               "Each demo batch has a pause of half a second, so we can watch it.",
        "say": "All workers run the same code and read the same queue. I did not change any code. "
               "I only changed the number of containers, and the work was shared.",
    },
    "Fault tolerance: stop a worker in the middle of a batch": {
        "steps": [
            ("Send one long batch. It takes about 15 seconds", None, "big"),
            ("Find the busy worker in the table below and copy its ID. Then kill it",
             "docker kill PUT-THE-WORKER-ID-HERE", None),
            ("Bring the worker back", "docker compose up -d", None),
        ],
        "see": "In the batch table the attempts change from 1 to 2, and another worker ID appears. The batch ends as done.",
        "say": "The worker sends its acknowledgement only after the data is saved. It died before that, "
               "so RabbitMQ gave the message to another worker. Nothing was lost.",
    },
    "Idempotency: process the same batch two times": {
        "steps": [("Send the last finished batch again", None, "replay")],
        "see": "The number of rows before and after is the same.",
        "say": "Every earthquake has a unique key: source and source_event_id. "
               "If it already exists, the row is updated and no new row is made.",
    },
    "Decoupling: stop the database": {
        "steps": [
            ("Stop PostgreSQL", "docker compose stop postgres", None),
            ("Run one ingestion cycle", "docker compose restart ingestor", None),
            ("Look at what the ingestor did", "docker compose logs --tail 12 ingestor", None),
            ("Start PostgreSQL again", "docker compose start postgres", None),
        ],
        "see": "The log says the raw file is saved and the batch is published, although the database is down. "
               "After the start, the workers finish these batches.",
        "say": "The ingestor does not need the database to continue. The file is on disk and the message is in RabbitMQ. "
               "The workers try again until PostgreSQL is back.",
    },
    "Observability: make an alert fire": {
        "steps": [
            ("Stop all workers", "docker compose stop worker", None),
            ("Queue 50 batches", None, "burst"),
            ("Open Grafana and wait a little more than one minute", None, "grafana"),
            ("Start the workers again", "docker compose start worker", None),
        ],
        "see": "WorkerDown fires after 30 seconds and QueueBacklog after one minute. "
               "When the workers are back, the queue becomes empty and the alerts return to OK.",
        "say": "Prometheus reads the numbers every few seconds and checks our rules. Grafana only draws them. "
               "So we see a problem before a user complains.",
    },
    "Bad data: dead-letter queue": {
        "steps": [
            ("Send a file that is not JSON", None, "bad"),
            ("When you are finished, empty the dead-letter queue", None, "empty-dead-queue"),
        ],
        "see": "The batch is tried 3 times, becomes failed, and the dead-letter queue shows 1.",
        "say": "One bad file must not block the queue for ever. After three attempts it is moved to a second queue, "
               "so we can look at it later. The good batches continue.",
    },
    "RabbitMQ stops": {
        "steps": [
            ("Stop RabbitMQ", "docker compose stop rabbitmq", None),
            ("Run one ingestion cycle", "docker compose restart ingestor", None),
            ("Start RabbitMQ again", "docker compose start rabbitmq", None),
            ("Wait 20 seconds, then run one more cycle", "docker compose restart ingestor", None),
        ],
        "see": "While it is stopped, the new batches stay pending. After the start, they are sent and become done.",
        "say": "Without RabbitMQ no new work reaches the workers, but no data is lost. The raw file is on disk and "
               "the batch is pending in PostgreSQL. The next cycle sends it.",
    },
    "Redis stops": {
        "steps": [
            ("Stop Redis", "docker compose stop redis", None),
            ("Send a batch", None, "replay"),
            ("Start Redis again", "docker compose start redis", None),
        ],
        "see": "The batch still becomes done. Only the live feed on the Earthquakes page is paused.",
        "say": "Redis only carries live messages. The permanent copy is in PostgreSQL, so the pipeline continues.",
    },
}


def show_step(number, text, command, job):

    st.markdown(f"**{number}. {text}**")

    if command:
        st.code(command, language="bash")
        return

    if job == "grafana":
        st.link_button("Open Grafana", "http://localhost:3000")
        return

    labels = {
        "burst": "Queue 50 batches",
        "big": "Send the long batch",
        "replay": "Send the last batch again",
        "bad": "Send a bad batch",
        "empty-dead-queue": "Empty the dead-letter queue",
    }

    if st.button(labels[job], type="primary", key=f"step_{number}_{job}"):
        answer = run_demo_job(job)
        st.session_state.demo_answer = answer

        if "error" in answer:
            st.warning(answer["error"])
        else:
            st.success(answer["message"])


def show_bursts():

    bursts = fetch_api("/bursts")

    if not bursts:
        return

    st.subheader("Speed of the last bursts, newest first")
    st.dataframe(
        pd.DataFrame({
            "Workers": [burst["workers"] for burst in bursts],
            "Batches done": [f"{burst['done']} of {burst['batches']}" for burst in bursts],
            "Seconds": [burst["seconds"] for burst in bursts],
            "Batches per minute": [burst["batches_per_minute"] for burst in bursts],
        }),
        hide_index=True, width="stretch"
    )


def show_replay_result():
    """
    Compare the number of rows before and after the last batch was sent again.
    """
    answer = st.session_state.get("demo_answer") or {}

    if "rows_before" not in answer:
        return

    batches = fetch_api("/batches", {"limit": 100}) or []
    batch = next((batch for batch in batches if batch["batch_id"] == answer["batch_id"]), None)
    statistics = fetch_api("/statistics")

    if batch is None or statistics is None or batch["status"] != "done":
        st.info("The batch is still in the pipeline")
        return

    left, right = st.columns(2)
    left.metric("Rows before", f"{answer['rows_before']:,}", border=True)
    right.metric("Rows after", f"{sum(statistics['rows_by_source'].values()):,}", border=True)


@st.fragment(run_every=2)
def live_result(test):

    containers = fetch_api("/containers")

    if containers is None:
        st.error("The API (backend container) is not answering. Start it with: docker compose up -d")
        return

    show_queue_numbers(containers, fetch_api("/pipeline-status"))

    if test.startswith("Scaling"):
        show_bursts()

    if test.startswith("Idempotency"):
        show_replay_result()

    left, right = st.columns(2)

    with left:
        st.subheader("Workers")
        show_workers()
    with right:
        st.subheader("Alerts")
        show_alerts()

    st.subheader("Newest batches")
    show_batches(6)

    st.subheader("Containers")
    show_containers(containers)


def show_demo_page():

    test = st.selectbox("Which test do you want to show?", list(TESTS))
    details = TESTS[test]

    left, right = st.columns([1.2, 1], gap="large")

    with left:
        st.subheader("Do this")
        for number, (text, command, job) in enumerate(details["steps"], start=1):
            show_step(number, text, command, job)

    with right:
        st.subheader("What you will see")
        st.write(details["see"])
        st.subheader("Say this")
        st.html(f'<div class="say">{details["say"]}</div>')
        st.caption(
            "Type the commands in the project folder. This page cannot stop containers itself: "
            "it would need full control of Docker, and that is not safe for a web page."
        )

    st.html('<div class="line"></div>')
    live_result(test)
