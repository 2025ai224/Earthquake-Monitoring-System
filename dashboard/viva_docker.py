import streamlit as st

from dashboard.viva_code import show_code


def show_docker_tab():

    st.subheader("Four words to know")
    st.table({
        "Word": ["Dockerfile", "Image", "Container", "Docker Compose"],
        "Meaning": [
            "The recipe: which Python, which packages, which code",
            "The result of the recipe. It is like a class: it does not run",
            "A running copy of an image. It is like an object: we can make many from one image",
            "One file that describes all containers and starts them together",
        ],
        "In our project": [
            "docker/Dockerfile", "earthquake-monitoring-app",
            "ingestor, worker (3 copies), backend and dashboard all come from that one image",
            "docker-compose.yml, with 10 services",
        ],
    })

    st.subheader("The commands")
    st.table({
        "Command": [
            "docker compose up -d --build", "docker compose ps", "docker compose logs -f worker",
            "docker compose up -d --scale worker=4", "docker compose stop worker", "docker compose start worker",
            "docker compose restart ingestor", "docker compose exec backend python -m pytest -q",
            "docker compose down", "docker compose down -v",
        ],
        "What it does": [
            "Builds our image and starts everything in the background", "Shows every container and its state",
            "Shows what the workers print, live. Ctrl+C closes the log only", "Runs four workers",
            "Stops all workers, but does not delete them", "Starts the stopped workers",
            "Starts the ingestor again, so it runs one cycle now", "Runs our tests inside the container",
            "Stops and deletes the containers. The data stays", "Also deletes the volumes, so all data is gone",
        ],
    })

    st.subheader("How the image is built")
    show_code("docker/Dockerfile", "FROM python", 23)
    st.write(
        "Docker keeps every step. The packages are installed before the code is copied. "
        "So when only the code changes, Docker does not install the packages again."
    )

    st.subheader("How containers find each other")
    show_code("docker-compose.yml", "x-app-environment: &app-environment", 6)
    st.write(
        "Compose makes one network. Inside it, the name of a service is its address, so the workers connect to "
        "`postgres` and not to `localhost`. Inside a container, localhost means the container itself."
    )

    st.subheader("Who waits for whom")
    show_code("docker-compose.yml", "      # The API prepares the tables", 3)
    st.write("`healthcheck` tests if a service is really ready. `depends_on` makes the worker wait for that.")

    st.subheader("Where the data stays")
    show_code("docker-compose.yml", "  pgdata:", 2)
    st.write("A container can be deleted at any time. A volume is a place outside the container, so the data stays.")


def show_monitoring_tab():

    st.write("Prometheus collects and keeps the numbers. Grafana only draws them.")

    st.subheader("1. A worker counts its own work")
    show_code("monitoring/metrics.py", "batches_processed = Counter", 5)
    st.table({
        "Type": ["Counter", "Gauge", "Histogram"],
        "Meaning": [
            "Only goes up", "Goes up and down", "Puts every time into groups, so we can ask how fast most batches are",
        ],
        "Example": ["batches_processed_total", "worker_busy, queue_messages", "batch_processing_seconds"],
    })

    st.subheader("2. Prometheus finds the workers and reads the numbers")
    show_code("monitoring/prometheus/prometheus.yml", "- job_name: workers", 6)
    st.write(
        "The number of workers changes, so we do not write their addresses. We ask Docker for the name `worker`, "
        "and it returns one address for each running worker."
    )

    st.subheader("3. Prometheus checks the rules")
    show_code("monitoring/prometheus/alerts.yml", "- alert: QueueBacklog", 5)
    st.write(
        "Pending means the rule is true but not long enough yet. Firing means it was true for the whole time in `for`. "
        "So one short peak does not wake anybody up."
    )

    st.subheader("4. The ingestor pushes its numbers")
    show_code("monitoring/metrics.py", "last_run.set(time.time())", 5)

    st.subheader("5. Grafana loads our dashboard from files")
    show_code("docker-compose.yml", "./monitoring/grafana/provisioning", 2)
    st.write("Nobody has to click the panels together. A new computer gets the same dashboard at the first start.")

    st.subheader("Questions we ask Prometheus")
    st.table({
        "Panel": ["Workers up", "Queue depth", "Batches per minute", "Processing time per worker", "Dead-letter batches"],
        "PromQL": [
            'queue_consumers{queue="batches.raw"}', 'queue_messages{queue="batches.raw"}',
            "sum(rate(batches_processed_total[1m])) * 60",
            "histogram_quantile(0.95, sum by (worker, le) (rate(batch_processing_seconds_bucket[5m])))",
            'queue_messages{queue="batches.raw.dead"}',
        ],
        "In words": [
            "How many workers are connected", "How many batches wait",
            "How fast the counter grows in the last minute", "95 of 100 batches are faster than this",
            "How many batches failed 3 times",
        ],
    })
