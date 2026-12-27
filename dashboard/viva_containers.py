import streamlit as st

from dashboard.viva_code import show_code, show_service

# Everything sir can ask about one container
CONTAINERS = {
    "ingestor": {
        "job": "Fetches earthquakes from USGS and EMSC and reads CSV files. It saves every answer exactly as it came, "
               "and sends one message per batch to RabbitMQ. It never cleans data.",
        "why": "Fetching has its own container, so a slow or broken API cannot stop the workers or the dashboard.",
        "stop": "No new earthquakes arrive. Batches that are already in the queue are still finished, and the dashboard "
                "still shows the old data. After 15 minutes the IngestorStale alert fires.",
        "back": "It runs one cycle at once, then cron continues. USGS sends the whole last day, so a short gap is filled again.",
        "other": "A loop with sleep. We use cron because it starts a new process each time, so one crash does not stop the next cycle.",
        "code": ("ingestion/scheduler.py", "# Step 1: USGS", 8),
    },
    "rabbitmq": {
        "job": "Keeps the queue `batches.raw`. The ingestor puts messages in, and each worker takes one at a time. "
               "Batches that fail 3 times go to `batches.raw.dead`.",
        "why": "The ingestor and the workers do not have to run at the same speed, or even at the same time.",
        "stop": "The workers get no new work and try to connect again every 5 seconds. The ingestor still saves raw files, "
                "and the batches stay `pending` in PostgreSQL. The dashboard still works. The RabbitMQDown alert fires.",
        "back": "The workers connect again by themselves. The next ingestion cycle sends the pending batches. "
                "Messages that were in the queue are still there, because the queue is durable and saved in a volume.",
        "other": "Redis lists or Kafka. RabbitMQ gives us acknowledgements and a dead-letter queue. Kafka is made for much bigger streams.",
        "code": ("messaging/rabbitmq_config.py", "# Main queue", 9),
    },
    "worker": {
        "job": "Takes one batch from the queue, reads the raw file, cleans it with Pandas, checks it with Pydantic, "
               "saves it in PostgreSQL, and links the same earthquake from the other source. Then it says \"done\" to RabbitMQ.",
        "why": "Cleaning is the heavy work, so we run three identical copies and can add more.",
        "stop": "**One worker stops:** the others take its work. If it had a batch in its hands, RabbitMQ gives that batch to another worker. "
                "It is only slower. **All workers stop:** batches wait in the queue, nothing is cleaned, and WorkerDown and QueueBacklog fire. "
                "The dashboard still shows the old data.",
        "back": "The workers connect to the queue and finish everything that is waiting. We do not send anything again.",
        "other": "One big program that does everything. We could not add more power to it, and one crash would stop it all.",
        "code": ("workers/worker.py", "with batch_seconds.time():", 10),
    },
    "postgres": {
        "job": "Keeps the data for ever, in two tables: `batches` (status of every batch) and `earthquakes` (clean rows).",
        "why": "We need a unique key, transactions and an upsert. The database gives us all three.",
        "stop": "The workers cannot save, so they give the batch back and try again. This does not count as a failure. "
                "The ingestor still saves files and sends messages. The dashboard cannot show saved data.",
        "back": "The workers finish the waiting batches. The data is still there, because it is in the volume `pgdata`.",
        "other": "SQLite is one file and not made for several containers that write together. CSV files have no unique key.",
        "code": ("database/schema.sql", "-- The same earthquake from the same source", 3),
    },
    "redis": {
        "job": "Carries live messages. A worker publishes new earthquakes to a channel, and the API listens to it.",
        "why": "The workers do not need to know the API. They only publish, and whoever listens gets the message.",
        "stop": "Only the live feed stops. The workers still save everything in PostgreSQL, and the charts still work.",
        "back": "The API connects again after 5 seconds. Messages sent during the stop are not repeated, because Pub/Sub keeps nothing. "
                "The data is in PostgreSQL.",
        "other": "Asking the database every second. That is polling, and it works for nothing when there is no news.",
        "code": ("realtime/redis_publisher.py", "message = json.dumps(", 2),
    },
    "backend": {
        "job": "The API, made with FastAPI. It reads PostgreSQL for the dashboard, pushes live earthquakes through a WebSocket, "
               "and shows the queue sizes to Prometheus on `/metrics`.",
        "why": "The dashboard does not need the database password or SQL. Another app could use the same API.",
        "stop": "The dashboard shows that the API is not answering. The ingestor, RabbitMQ and the workers continue, so data is still collected.",
        "back": "The dashboard shows data again by itself, and the WebSocket connects again.",
        "other": "The dashboard could read PostgreSQL directly. Then the page and the database would depend on each other.",
        "code": ("backend/websocket.py", "async for message in pubsub.listen():", 3),
    },
    "dashboard": {
        "job": "This page, made with Streamlit. It asks the API for data and shows it.",
        "why": "People should not need SQL to see earthquakes.",
        "stop": "Nobody can open this page. The pipeline continues without it.",
        "back": "The page opens again with all data, because the dashboard stores nothing itself.",
        "other": "React. We know Python and Streamlit from the first three projects.",
        "code": ("dashboard/components.py", "with connect(address) as websocket:", 4),
    },
    "prometheus": {
        "job": "Visits every worker, the API and the Pushgateway every few seconds, reads their numbers, keeps them with the time, "
               "and checks the alert rules.",
        "why": "We must see problems in the pipeline without reading logs.",
        "stop": "The pipeline continues. Grafana gets no new points, the alerts are not checked, and the worker list on this dashboard is empty.",
        "back": "It starts to collect again. The graphs have a gap for the time it was stopped.",
        "other": "Print lines and logs. A log shows one event, but not the speed or the queue size over time.",
        "code": ("monitoring/prometheus/prometheus.yml", "- job_name: workers", 6),
    },
    "pushgateway": {
        "job": "Keeps the last numbers of the ingestor, so Prometheus can read them later.",
        "why": "The ingestor runs for a second or two and exits. Prometheus would visit it and find nobody there.",
        "stop": "The ingestor prints a message and continues. Prometheus does not get new ingestion numbers.",
        "back": "The next cycle pushes the numbers again.",
        "other": "Let Prometheus visit the ingestor directly. This works only for programs that run all the time.",
        "code": ("monitoring/metrics.py", "push_to_gateway(settings", 1),
    },
    "grafana": {
        "job": "Draws the numbers from Prometheus: workers, queue depth, batches per minute, processing time and alerts.",
        "why": "This Streamlit page is about earthquakes. Grafana is about the health of the system.",
        "stop": "We cannot see the graphs. Prometheus still collects, and the pipeline continues.",
        "back": "The dashboard is there again, because Grafana loads it from our JSON file when it starts.",
        "other": "Draw everything in Streamlit. Grafana already has time ranges, limits and live refresh.",
        "code": ("monitoring/grafana/provisioning/datasources/prometheus.yml", "datasources:", 7),
    },
}

GROUP_QUESTIONS = [
    ("Stop everything. What is lost?", "`docker compose down`",
     "Nothing that was saved. The containers are deleted, but the volumes stay. After `docker compose up -d` the data is there again. "
     "`docker compose down -v` also deletes the volumes, and then the database is empty."),
    ("Run only one worker and stop the others", "`docker compose up -d --scale worker=1`",
     "The pipeline still works, but slower. WorkerDown fires, because we expect more workers."),
    ("Stop one worker, not all", "`docker stop earthquake-monitoring-system-worker-2`",
     "Two workers continue. The next message goes to a free worker."),
    ("Stop all workers", "`docker compose stop worker`",
     "Batches wait in RabbitMQ. The number of waiting batches grows."),
    ("Start all workers", "`docker compose start worker`",
     "They take the waiting batches at once, and the queue becomes empty."),
    ("A worker crashes by itself", "`docker compose exec worker sh -c \"kill -9 -1\"`",
     "Docker starts it again after about a second, because of `restart: unless-stopped`."),
    ("We kill a worker with docker kill", "`docker kill WORKER-ID`",
     "Docker does not start it again, because a person stopped it. Its batch goes to another worker. `docker compose up -d` brings it back."),
    ("The load is too high", "`docker compose up -d --scale worker=6`",
     "More workers empty the queue faster. If PostgreSQL becomes the slow part, more workers do not help. "
     "Then we need a stronger database or bigger batches."),
]


def show_containers_tab():

    st.write("Choose a container. Every question that starts with \"this container\" is answered here.")

    name = st.selectbox("Container", list(CONTAINERS), key="viva_container")
    container = CONTAINERS[name]

    left, right = st.columns(2, gap="large")

    with left:
        st.markdown(f"**What is this container doing?**\n\n{container['job']}")
        st.markdown(f"**Why do we have it?**\n\n{container['why']}")
        st.markdown(f"**What if I stop it?**\n\n{container['stop']}")
        st.markdown(f"**What happens when it starts again?**\n\n{container['back']}")
        st.markdown(f"**What else could we use?**\n\n{container['other']}")

    with right:
        show_code(*container["code"])
        show_service(name)

    st.subheader("Try it")
    first, second, third = st.columns(3)
    first.code(f"docker compose stop {name}", language="bash")
    second.code(f"docker compose logs --tail 20 {name}", language="bash")
    third.code(f"docker compose start {name}", language="bash")

    st.subheader("Stop this, start that")

    for question, command, answer in GROUP_QUESTIONS:
        with st.expander(question):
            st.markdown(f"{answer}\n\nCommand: {command}")
