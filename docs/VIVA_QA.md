# Viva questions and short answers

## The big picture

**What does the project do?**
It collects earthquake data from USGS, EMSC and a CSV file, cleans and stores it in PostgreSQL, links the same earthquake from different sources, and shows it live on a dashboard. Grafana shows the health of the pipeline.

**Why RabbitMQ between ingestion and processing?**
It separates the two parts. The ingestor only fetches and stores the raw file; workers process at their own speed. If workers are slow or down, batches wait in the queue and nothing is lost. More workers can be added without changing the code.

**Why a `batches` table when RabbitMQ already has the messages?**
RabbitMQ only carries a small message: batch ID, source and the path of the raw file. The table is the permanent record: status, attempts, errors and the raw file path. If RabbitMQ is down, pending batches are still in PostgreSQL and are sent later.

**Why save the raw file first?**
So the original data is never lost. A failed batch can be processed again from the file, even after fixing a bug in the code.

## Reliability

**What is idempotency and how do you get it?**
Processing the same batch twice gives the same result. The table has `UNIQUE (source, source_event_id)` and the worker uses `INSERT ... ON CONFLICT DO UPDATE`, so a repeat updates or ignores rows instead of duplicating them.

**When does the worker acknowledge a message?**
Only after the data is written in PostgreSQL. If the worker crashes before that, RabbitMQ gives the message to another worker.

**What happens when a batch keeps failing?**
Each failure increases `attempts`. After 3 failures the worker rejects it without requeue and RabbitMQ moves it to the dead-letter queue `batches.raw.dead`. The batch is marked `failed` with the error text.

**Why is a PostgreSQL outage not counted as a failure?**
It is not the batch's fault. The message goes back to the queue, so a database restart does not send good batches to the dead-letter queue.

**What if Redis is down?**
The worker prints a message and continues. PostgreSQL is the permanent store, Redis only feeds the live view.

**Why is Redis Pub/Sub not enough as storage?**
Pub/Sub keeps nothing. Only programs listening at that moment get the message.

**What does `prefetch_count=1` do?**
A worker gets one batch at a time, so the work is shared fairly between workers.

## Data processing

**Where do you use Pydantic?**
`workers/validation.py`: the `Earthquake` model checks types and ranges (latitude -90..90, magnitude -3..10 ...). Invalid records are rejected and printed; valid ones continue.

**Where do you use Pandas and NumPy?**
Pandas: cleaning (`drop_duplicates`, `str.strip`, `sort_values`), reading the CSV. NumPy: the vectorised haversine distance in the matching.

**How do you match the same earthquake in USGS and EMSC?**
IDs differ, so I compare time (60 s), distance (100 km, haversine) and magnitude (0.5). All three must be close. Each record is matched once, closest in time first. The later row gets `duplicate_of`.

**What are the limits of this matching?**
It is approximate: aftershocks close together may be linked by mistake, and a real pair outside the tolerances is missed. The tolerances are settings in `.env`.

**Why do USGS and EMSC need different transform functions?**
Their JSON fields differ (USGS time is epoch milliseconds, EMSC is ISO text; EMSC depth is negative inside `geometry`, so I use `properties.depth`). Both produce the same flat record.

**How is the magnitude category decided?**
By our own rule: Minor below 3, Light 3-3.9, Moderate 4-4.9, Strong 5-5.9, Major 6-6.9, Great 7+.

**Why were 3 CSV rows rejected?**
They have no magnitude, so Pydantic rejects them. The other 10,678 rows were saved.

## Real-time part

**How does a new earthquake reach the dashboard?**
Worker -> Redis channel -> FastAPI listens (async) -> WebSocket `/ws/earthquakes` -> the dashboard's background thread -> the live table.

**Why is the Streamlit dashboard separate from FastAPI?**
Streamlit is only the screen. FastAPI owns the database access and the live channel, so other clients could use the same API.

**Why is the CSV not sent to the live feed?**
It is historical data, not news. Only API batches are published.

## Monitoring

**Why Pushgateway?**
The ingestor runs in short cycles; Prometheus may not scrape it at the right moment. So the ingestor pushes its result and Prometheus reads it from the Pushgateway.

**How does Prometheus find all workers?**
It asks Docker's DNS for the name `worker`, which returns one address per worker. New workers are found automatically.

**Which alerts exist?**
WorkerDown, QueueBacklog (more than 20 waiting), DeadLetterGrowing, RabbitMQDown, IngestorStale.

**How is the Grafana dashboard loaded at startup?**
Provisioning: the datasource and the dashboard JSON are mounted into the Grafana container.

## Docker

**What does `restart: unless-stopped` do?**
Docker restarts a container if it crashes or after a PC restart, but not after `docker kill` or `docker stop`. After a restart, Docker's DNS may be late, so the code retries connections instead of crashing.

**How do you scale workers?**
`docker compose up -d --scale worker=4`. All workers read the same queue.

**Why one image for several services?**
API, workers, ingestor and dashboard use the same code; only the start command differs. It builds once.

## Python concepts from the course

**Where do you use `@lru_cache`?**
On `get_settings()`, so the `.env` file is read only once.

**Where do you use dataclasses or type hints?**
Pydantic models use type hints for validation.

**Why `.env` and `.env.example`?**
`.env` holds the real settings and secrets and is not committed. `.env.example` shows the names without secrets.

## Suggested split (edit to match who did what)

- Member 1: ingestion, staging and `batches`, database and upsert, FastAPI routes.
- Member 2: RabbitMQ, workers, Redis and WebSocket, Streamlit dashboard.
- Both: Docker, monitoring, tests, README. Each member should be able to explain every file they pasted.
