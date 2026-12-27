import streamlit as st


def show_requirements_tab():

    st.write("The points from the project slides, and where we show each one.")

    st.subheader("Five qualities")
    st.table({
        "Sir wants to see": [
            "Scaling: 50 batches with 1 worker, then with 4",
            "Fault tolerance: stop a worker in the middle of a batch",
            "Idempotency: process a batch again",
            "Decoupling: stop the database, ingestion continues",
            "Observability: Grafana, and an alert when the queue is long",
        ],
        "How it works": [
            "All workers read one queue, `prefetch_count=1`", "Acknowledge after the database write",
            "Unique key and upsert", "Raw file on disk, and the message has everything the worker needs",
            "Prometheus rules in alerts.yml",
        ],
        "Show it on": ["Live Demo, test 1", "Live Demo, test 2", "Live Demo, test 3", "Live Demo, test 4", "Live Demo, test 5"],
    })

    st.subheader("The six stages")
    st.table({
        "Requirement": [
            "At least two APIs and a CSV inbox", "Ingestor in its own container, with cron, every 5 minutes",
            "Raw data saved exactly as received", "One message for each batch",
            "Batch status: pending, processing, done, failed", "Three or four identical workers",
            "Clean, check, convert, remove duplicates, add a new field", "Three failures, then dead-letter queue",
            "Redis and WebSocket push, not polling", "One command starts everything",
            "Number of workers is one setting", "Grafana dashboard loaded from files",
            "Prometheus finds new workers by itself", "Pushgateway for the ingestor",
        ],
        "Where": [
            "ingestion/", "docker-compose.yml, ingestor", "staging/batch_manager.py", "messaging/rabbitmq_producer.py",
            "database/schema.sql", "docker-compose.yml, worker", "workers/", "workers/worker.py",
            "realtime/ and backend/websocket.py", "docker compose up -d --build", "WORKER_COUNT in .env",
            "monitoring/grafana/", "monitoring/prometheus/prometheus.yml", "monitoring/metrics.py",
        ],
    })


def show_syllabus_tab():

    st.subheader("From our lectures, and used here")
    st.table({
        "Topic": [
            "API requests, JSON, timeout, params, headers", "try and except, trying again", "Pandas DataFrame",
            "NumPy arrays, masks, vectorized code", "Pydantic BaseModel and Field", "BaseSettings and .env",
            "@property", "@lru_cache", "Decorators",
        ],
        "Lecture": ["10", "10", "Pandas", "3", "9", "9", "12", "12", "12"],
        "Where we use it": [
            "ingestion/http_client.py", "ingestion/scheduler.py", "workers/transformation.py, dashboard/",
            "workers/deduplication.py", "workers/validation.py", "config.py",
            "config.py, for the folder paths", "config.py: the settings are read only once",
            "backend/routes.py: @router.get",
        ],
    })

    st.subheader("From our lectures, but not used here")
    st.table({
        "Topic": ["scikit-learn, PyTorch", "Optuna and MLflow", "dataclasses", "lambda, map, filter and reduce", "cached_property"],
        "Why not": [
            "This project moves and cleans data. It does not predict anything",
            "They are for training models, and we train none",
            "Pydantic does the same and also checks the values",
            "Pandas and simple loops do this work. One lambda is in dashboard/app.py",
            "The folder paths are cheap to build, so a normal property is enough",
        ],
    })

    st.subheader("New for this project")
    st.write("These tools are not in the lecture slides. The project slides ask for them.")
    st.table({
        "Tool": ["Docker and Compose", "RabbitMQ", "PostgreSQL", "Redis", "FastAPI and WebSocket", "Prometheus, Pushgateway, Grafana", "cron"],
        "One sentence": [
            "Packs every part in a container and starts all of them together", "Shares the batches between the workers",
            "Keeps the clean data", "Passes live messages to the API", "Gives the data to the dashboard",
            "Collect, keep and draw the health numbers", "Starts the ingestor every few minutes",
        ],
    })
