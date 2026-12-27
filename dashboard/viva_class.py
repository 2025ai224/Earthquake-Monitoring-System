import streamlit as st

from config import get_settings
from dashboard.components import fetch_api
from dashboard.viva_code import show_code


def get_values():
    """
    Numbers for the answers. They come from the settings and from the running system.
    """
    settings = get_settings()
    status = fetch_api("/pipeline-status") or {}
    statistics = fetch_api("/statistics") or {}

    return {
        "retries": settings.max_retries,
        "minutes": settings.ingest_interval_minutes,
        "workers": settings.worker_count,
        "timeout": settings.request_timeout,
        "queue": settings.rabbitmq_queue,
        "seconds": settings.match_seconds,
        "km": f"{settings.match_km:.0f}",
        "gap": settings.match_magnitude,
        "batches": f"{status['total_batches']:,}" if status else "?",
        "rows": f"{statistics['total_earthquakes']:,}" if statistics else "?",
        "matched": statistics.get("matched_across_sources", "?"),
    }


# (question, another way to ask it, answer, file, text to find in the file, number of lines)
# The names in { } are filled with the values above.
CLASS_QUESTIONS = {
    "Docker": [
        ("What is Docker, and why did you use it?", "Your project runs on your laptop. Will it run on mine?",
         "Docker packs a program with everything it needs. This project needs Python, PostgreSQL, RabbitMQ, Redis, Prometheus and Grafana. "
         "With Docker you do not install them one by one. One command starts all of them, on any computer that has Docker.",
         "docker-compose.yml", "services:", 3),
        ("What is the difference between an image and a container?", "You have three workers. How many images is that?",
         "An image is the ready package. A container is a running copy of it. One image makes our three workers, "
         "and also the ingestor, the API and the dashboard. Only the start command is different.",
         "docker-compose.yml", '    command: ["python", "-m", "workers.worker"]', 1),
        ("How do you start the whole project?", "Close everything and show me from zero.",
         "Open Docker Desktop, go to the project folder and run `docker compose up -d --build`. `up` starts, `-d` means in the background, "
         "`--build` builds our image first.",
         "docker-compose.yml", "    build:", 4),
        ("How does a worker find the database?", "Where did you write the IP address of PostgreSQL?",
         "We never write an IP address. Compose makes a network, and the service name is the address. The worker connects to `postgres`.",
         "docker-compose.yml", "  POSTGRES_HOST: postgres", 1),
        ("What does each line of your Dockerfile do?", "Why do you copy requirements.txt before the rest of the code?",
         "`FROM` takes a small Python image. `WORKDIR` chooses the folder. `COPY` and `RUN pip install` install the packages. "
         "`COPY . .` copies the code. `CMD` is the default start command. The packages come first, because Docker keeps finished steps. "
         "A change in the code then does not install everything again.",
         "docker/Dockerfile", "COPY requirements.txt .", 5),
        ("Where is your data when a container is deleted?", "I delete the PostgreSQL container now. Is your data gone?",
         "No. The data is in the volume `pgdata`, outside the container. A new container uses the same volume. "
         "Only `docker compose down -v` deletes it.",
         "docker-compose.yml", "      - pgdata:/var/lib/postgresql/data", 1),
        ("What is the difference between depends_on and healthcheck?", "PostgreSQL has started but is not ready. What does your worker do?",
         "`healthcheck` asks a container again and again if it is ready. `depends_on` with `service_healthy` makes the worker wait for a yes. "
         "Without it the worker would start too early and fail to connect.",
         "docker-compose.yml", "      test: [\"CMD-SHELL\", \"pg_isready", 4),
        ("What does restart: unless-stopped mean?", "A worker crashes at night. Who starts it again?",
         "Docker starts the container again after a crash. If a person stops it, Docker leaves it stopped.",
         "docker-compose.yml", "    restart: unless-stopped", 1),
        ("What does 8501:8501 mean?", "Why can I open the dashboard but not the workers in my browser?",
         "The left number is the port on the laptop, the right number is the port in the container. "
         "The workers have no such line, because nobody outside needs them.",
         "docker-compose.yml", '      - "8501:8501"', 1),
        ("Where are your passwords?", "Can I see your password on GitHub?",
         "In the file `.env`, which is not on GitHub. `.gitignore` and `.dockerignore` both leave it out. "
         "`.env.example` only shows which names are needed.",
         ".gitignore", ".env", 1),
    ],
    "Workers": [
        ("What is a worker?", "What does this container do all day?",
         "A Python program that waits for a message, does the work and waits for the next one. The work is: read the raw file, transform it, "
         "check it, save it, and then acknowledge the message.",
         "workers/worker.py", "def consume_batches():", 14),
        ("Is worker 1 different from worker 2?", "Which worker cleans USGS and which one cleans EMSC?",
         "They are identical. Any worker can take any batch. The message says which source it is, and the worker chooses the correct function.",
         "workers/worker.py", '    # Step 2: transform into flat records', 7),
        ("I stop one worker. What happens to the others?", "Will the other workers fail too?",
         "Nothing bad happens to them. They do not know each other, they only know the queue. They get more batches, so each one has more work.",
         "workers/worker.py", "channel.basic_consume(", 1),
        ("I stop a worker in the middle of a batch. Is the batch lost?", "Half of the file is processed. Do you have half of the data twice?",
         "No. RabbitMQ did not get the acknowledgement, so it gives the batch to another worker. All rows of one batch are saved in one transaction, "
         "so half a batch is never saved. If the rows were already saved, the upsert only updates them.",
         "workers/worker.py", "        mark_done(batch_id)", 3),
        ("I stop all workers. What happens?", "Does the ingestor also stop?",
         "The ingestor continues and the queue grows. The dashboard shows only the old data. When the workers start, they finish everything that waited.",
         "messaging/rabbitmq_producer.py", "        for batch in new_batches:", 2),
        ("Who decides which worker gets the next batch?", "Two workers want the same batch. Who wins?",
         "RabbitMQ decides. It gives each message to one worker only. With `prefetch_count=1` a worker gets a new batch only after it has finished the old one, "
         "so a free worker is always used first.",
         "workers/worker.py", "channel.basic_qos(", 1),
        ("How many workers do you have, and where do you set it?", "Change the number of workers for me.",
         "{workers} in the settings. It is one value, `WORKER_COUNT` in `.env`. For a quick change: `docker compose up -d --scale worker=4`.",
         "docker-compose.yml", "      replicas:", 1),
        ("How do you know which worker processed a batch?", "Prove that all workers are working.",
         "Each worker writes its container ID in the `batches` table and in its metrics. The Pipeline page shows it.",
         "monitoring/metrics.py", "worker_name = ", 1),
    ],
    "High load": [
        ("The load becomes very high. What is your solution?", "One million earthquakes arrive now. What do you do?",
         "First, nothing breaks: the batches wait in the queue. Then we add workers with one command. No code changes. "
         "Grafana shows if the queue becomes shorter.",
         "monitoring/prometheus/alerts.yml", "- alert: QueueBacklog", 3),
        ("Are 100 workers 100 times faster?", "Why not simply start 50 workers?",
         "No. All workers write to one PostgreSQL and share the same processor and memory. At some point these are the slow part. "
         "Then we need a stronger database, or more computers.",
         "docker-compose.yml", "    mem_limit: 512m", 1),
        ("Do the workers increase by themselves?", "Who adds a worker at 3 in the night?",
         "No, a person must do it. The QueueBacklog alert tells us when. Automatic scaling needs a bigger tool like Kubernetes.",
         "monitoring/prometheus/alerts.yml", 'summary: "More than 20 batches are waiting"', 1),
        ("What happens if the queue becomes very long?", "Where are 1000 waiting messages kept?",
         "RabbitMQ keeps them on disk. A message is small, because it has only the name and the path of the raw file, not the data.",
         "messaging/rabbitmq_producer.py", "    message = {", 7),
    ],
    "RabbitMQ": [
        ("Why do you need RabbitMQ?", "Why does the ingestor not give the file to the worker directly?",
         "Then both would have to run at the same time, and the ingestor would have to know every worker. "
         "With a queue the ingestor puts the message in and is finished.",
         "messaging/rabbitmq_producer.py", "    channel.basic_publish(", 7),
        ("What is in one message?", "Do you send all earthquakes through RabbitMQ?",
         "No. The message has the batch ID, the source, the path of the raw file and the number of records. The data itself is in the raw file. "
         "Small messages keep the queue fast.",
         "messaging/rabbitmq_producer.py", "    message = {", 7),
        ("RabbitMQ has a problem. What happens to your pipeline?", "I stop RabbitMQ. Do you lose data?",
         "No data is lost. The raw file is saved and the batch is `pending` in PostgreSQL. The workers try to connect every 5 seconds. "
         "When RabbitMQ is back, the next cycle sends the pending batches.",
         "messaging/rabbitmq_producer.py", "    # list_batches gives the newest first", 4),
        ("What is an acknowledgement, and when do you send it?", "What if you send it at the start?",
         "It tells RabbitMQ that the work is finished and the message can be deleted. We send it only after the data is saved. "
         "If we sent it at the start and the worker crashed, the batch would be lost.",
         "workers/worker.py", "        mark_done(batch_id)", 3),
        ("What is a dead-letter queue?", "One file is broken. Does it block your queue for ever?",
         "A second queue for batches that failed {retries} times. The broken batch goes there, so the others can continue, and we can look at it later.",
         "workers/worker.py", "    if attempts >= settings.max_retries:", 6),
        ("RabbitMQ restarts. Are the messages gone?", "What does durable mean?",
         "They stay. `durable=True` keeps the queue, `delivery_mode=2` writes each message to disk, and the disk is a Docker volume.",
         "messaging/rabbitmq_producer.py", "# delivery_mode 2", 2),
        ("Can the same batch be processed two times?", "RabbitMQ delivers a message twice. What do you do?",
         "Yes, it can come twice. If the batch is already `done`, the worker skips it. If not, the upsert makes sure that no row is saved twice.",
         "workers/worker.py", 'print(f"Batch {batch_id} is already done, skipped")', 2),
    ],
    "Fetching": [
        ("Where does your data come from?", "Is this data real?",
         "From two public APIs, USGS and EMSC, and from CSV files of USGS. It is real, and no key is needed.",
         "config.py", "    usgs_url: str", 2),
        ("How often do you fetch?", "Why not every second?",
         "Every {minutes} minutes, with cron. The agencies do not change their lists every second, and too many requests would load their servers for nothing.",
         "docker-compose.yml", '        echo "*/$$INGEST', 1),
        ("The API does not answer. What does your code do?", "Turn off the internet. Does your system crash?",
         "It waits at most {timeout} seconds and tries 3 times. If USGS still fails, EMSC and the CSV step run anyway, because every step has its own try and except. "
         "The next cycle tries again.",
         "ingestion/http_client.py", "        except (requests.Timeout", 9),
        ("Why do you save the raw file before cleaning?", "You clean it anyway. Why keep the original?",
         "If our cleaning code has a mistake, we can correct it and process the original again. We do not need the API for that.",
         "staging/batch_manager.py", "    folder = get_settings().raw_folder", 7),
        ("Does the ingestor clean the data?", "Why not clean it at once and save time?",
         "No. It only saves and sends. Cleaning is slow, and workers can share it. The ingestor stays short and simple.",
         "ingestion/usgs_ingestion.py", "    # Step 1: Download", 9),
        ("What is a batch?", "How many rows go into one batch?",
         "One downloaded file is one batch. The database has {batches} batches now. The status goes from pending to processing, and then to done or failed.",
         "staging/batch_status.py", "PENDING", 4),
        ("What does raise_for_status do?", "The server sends an error page. Do you save it?",
         "It raises an error when the answer is an error like 404. So we never save an error page as data. We also check that the answer is valid JSON.",
         "ingestion/http_client.py", "response.raise_for_status()", 5),
    ],
    "Cleaning and database": [
        ("What does a worker change in the data?", "Show me the difference between raw and clean.",
         "It changes all times to one UTC format, takes the values out of the nested JSON, removes explosions and repeated rows, "
         "and adds a magnitude category.",
         "workers/transformation.py", "        # USGS also lists quarry blasts", 3),
        ("How do you check the data?", "The latitude is 500. What happens?",
         "Pydantic checks every row. Latitude must be between -90 and 90. A wrong row is rejected and printed in the log, and the good rows of the same file are saved.",
         "workers/validation.py", "    latitude: float", 5),
        ("The same data arrives every {minutes} minutes. Why is it not saved many times?", "How many duplicates are in your table?",
         "None from the same source. `UNIQUE (source, source_event_id)` allows each earthquake once. The upsert inserts a new one and updates an old one.",
         "database/repository.py", '"ON CONFLICT (source, source_event_id)', 3),
        ("What is idempotency?", "Process the same batch again in front of me.",
         "Doing the same thing two times gives the same result as doing it once. The Live Demo page sends a finished batch again, and the number of rows stays the same.",
         "database/schema.sql", "    UNIQUE (source, source_event_id)", 1),
        ("USGS and EMSC report the same earthquake. How do you know?", "Their IDs are different. How do you compare them?",
         "We compare three things: at most {seconds} seconds apart, at most {km} km apart, and at most {gap} difference in magnitude. "
         "NumPy compares one earthquake with all others at once. Now {matched} rows are linked, and {rows} real earthquakes are left.",
         "workers/deduplication.py", "        close_enough = (", 6),
        ("The database stops. Is that a failed batch?", "After three tries it goes to the dead-letter queue, correct?",
         "No. The batch is good, only the database is away. We catch this error separately, wait 5 seconds and put the batch back, without counting it.",
         "workers/worker.py", "    except psycopg.OperationalError:", 5),
        ("Can somebody attack your SQL?", "Why do you write %s and not the value?",
         "With `%s` the values are sent apart from the SQL text, so a value can never become a command.",
         "backend/services.py", '        sql += " AND magnitude >= %s"', 2),
    ],
    "Redis and WebSocket": [
        ("What is Redis doing here?", "You already have PostgreSQL. Why Redis too?",
         "PostgreSQL keeps the data. Redis only tells the API that something new is there, at the same moment. It stores nothing for us.",
         "realtime/redis_publisher.py", "        message = json.dumps(", 2),
        ("What is the difference between a WebSocket and a normal request?", "Does your page ask every second if there is news?",
         "In a normal request the page asks and the server answers. A WebSocket stays open, so the server can send news by itself. "
         "Our live feed uses the WebSocket. The charts ask the API every 30 seconds.",
         "backend/websocket.py", '@router.websocket("/ws/earthquakes")', 8),
        ("What is an API, and which ones do you have?", "Show me the data without your dashboard.",
         "An API is an address where a program gets data. Open http://localhost:8000/docs to see all of ours, for example `/earthquakes`.",
         "backend/routes.py", '@router.get("/earthquakes/latest")', 4),
        ("A worker saves an earthquake. How does it reach the screen?", "Follow one earthquake from USGS to your page.",
         "USGS, ingestor, raw file, RabbitMQ, worker, PostgreSQL. Then the worker publishes it to Redis, the API gets it and sends it through the WebSocket to this page.",
         "backend/websocket.py", "async for message in pubsub.listen():", 3),
    ],
    "Prometheus and Grafana": [
        ("What is the difference between Prometheus and Grafana?", "I delete Grafana. Do you lose your numbers?",
         "Prometheus collects, stores and checks. Grafana only draws. Without Grafana the numbers and the alerts are still in Prometheus.",
         "monitoring/grafana/provisioning/datasources/prometheus.yml", "    url:", 1),
        ("How does Prometheus get its numbers?", "Do the workers send their numbers to Prometheus?",
         "No, Prometheus visits them. Every worker has a small page, `/metrics`, on port 8001. Prometheus reads it every 5 seconds. This is called scraping.",
         "monitoring/prometheus/prometheus.yml", "  scrape_interval: 5s", 1),
        ("I add a worker. How does Prometheus know?", "You did not write the new address anywhere, or did you?",
         "It asks Docker DNS for the name `worker` every 5 seconds and gets the address of every running worker.",
         "monitoring/prometheus/prometheus.yml", "    dns_sd_configs:", 5),
        ("Why does the ingestor need a Pushgateway?", "The workers do not use it. Why does the ingestor?",
         "The ingestor runs for a short time and exits, so Prometheus would miss it. It leaves its numbers at the Pushgateway.",
         "monitoring/metrics.py", "push_to_gateway(settings", 1),
        ("When does an alert fire?", "How do you know that a worker is dead?",
         "WorkerDown fires when fewer workers are connected than expected for 30 seconds. We also have rules for a long queue, failed batches, "
         "RabbitMQ and the ingestor.",
         "monitoring/prometheus/alerts.yml", "- alert: WorkerDown", 3),
        ("What is the 95th percentile?", "Why not show the average time?",
         "95 of 100 batches are faster than this value. An average can hide a few very slow batches.",
         "monitoring/metrics.py", "batch_seconds = Histogram", 1),
        ("Prometheus stops. Does the pipeline stop?", "Is monitoring a part of the pipeline?",
         "No. It only watches. The data still moves, but we are blind until it is back.",
         "docker-compose.yml", "  prometheus:", 2),
    ],
}


def show_class_questions():

    values = get_values()

    left, right = st.columns([2, 1], vertical_alignment="bottom")
    topic = left.selectbox("Topic", list(CLASS_QUESTIONS), key="class_topic")
    practice = right.toggle("Hide the answers", key="class_practice")

    for question, ask, answer, file_name, code, lines in CLASS_QUESTIONS[topic]:

        with st.expander(question.format(**values)):
            st.markdown(f"**He can also ask:** {ask}")

            if practice:
                st.write("Say your answer first, then turn the switch off.")
                continue

            st.markdown(answer.format(**values))
            show_code(file_name, code, lines)
