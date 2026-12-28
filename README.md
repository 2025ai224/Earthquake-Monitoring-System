# Earthquake Monitoring and Analysis System

A small data-engineering pipeline that collects earthquake data from **USGS**, **EMSC** and a **historical CSV file**, cleans and stores it in **PostgreSQL**, links the same earthquake reported by different sources, and shows it live on a **Streamlit dashboard**. A separate **Grafana** dashboard shows the health of the pipeline itself.

Everything starts with Docker Compose. No API keys, no accounts and no machine learning are needed.

## Architecture

```mermaid
flowchart LR
    USGS[USGS API] --> ING
    EMSC[EMSC API] --> ING
    CSV[CSV inbox folder] --> ING
    ING[Ingestor<br/>cron, every 5 minutes] -->|raw file| RAW[(Raw files<br/>data/raw)]
    ING -->|batch = pending| PG[(PostgreSQL)]
    ING -->|one message per batch| MQ{{RabbitMQ<br/>queue batches.raw}}
    MQ --> W1[Worker 1]
    MQ --> W2[Worker 2]
    MQ --> W3[Worker 3]
    MQ -.->|failed 3 times| DLQ{{Dead-letter queue}}
    W1 & W2 & W3 -->|upsert| PG
    W1 & W2 & W3 -->|new earthquakes| RD((Redis Pub/Sub))
    RD --> API[FastAPI<br/>REST + WebSocket]
    PG --> API
    API --> DASH[Streamlit dashboard]
    ING -->|push| PGW[Pushgateway]
    W1 & W2 & W3 -->|/metrics| PROM[Prometheus]
    API -->|/metrics| PROM
    PGW --> PROM
    PROM --> GRAF[Grafana]
```

## How the data flows

1. The **ingestor** downloads USGS and EMSC data (and picks up CSV files from `data/inbox`) and saves the **original response unchanged** in `data/raw`.
2. For every file it writes one row in the `batches` table (status `pending`) and sends one small message (batch ID, source, path of the raw file) to **RabbitMQ**.
3. Three identical **workers** take batches from the queue, one at a time each. A worker reads the raw file, **transforms** it (Pandas), **validates** it (Pydantic), **saves** it with an upsert and **links** it with the other source (NumPy).
4. Only after the database write does the worker **acknowledge** the message. After 3 failed attempts the batch goes to the **dead-letter queue**.
5. New earthquakes are published to **Redis Pub/Sub**. The **FastAPI** service forwards them over a **WebSocket** to the **Streamlit** dashboard.
6. Workers, API and ingestor report numbers to **Prometheus**; **Grafana** shows them.

Batch status: `pending` -> `processing` -> `done` (or `failed`).

## Quick start (Windows, Docker Desktop)

1. Install Docker Desktop and start it.
2. Copy the settings file and (optionally) change the passwords:
   ```
   copy .env.example .env
   ```
3. Build the image and start everything with one command:
   ```
   docker compose up -d --build
   ```
   The first build downloads packages and can take several minutes.
4. Check that everything is running:
   ```
   docker compose ps
   ```

| What | Address |
|---|---|
| Streamlit dashboard | http://localhost:8501 |
| FastAPI docs | http://localhost:8000/docs |
| Grafana (pipeline health) | http://localhost:3000 (login `admin` / `admin`) |
| Prometheus targets and alerts | http://localhost:9090/targets , http://localhost:9090/alerts |
| RabbitMQ management | http://localhost:15672 (user and password from `.env`) |

Stop everything: `docker compose down` (the data stays). Delete the data too: `docker compose down -v`.

### Loading the historical CSV

Put a USGS-style CSV (columns `time, latitude, longitude, depth, mag, magType, place, type, id ...`) into `data/inbox`. The next ingestor cycle picks it up (or run `docker compose restart ingestor`). A real file can be downloaded from  
`https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.csv`

## Live demo

Open the page **Live Demo** on the dashboard. It has eight tests with the commands, the buttons, what to see and what to say. The same steps are in `docs/DEMO_GUIDE.md`.

The demo buttons can also be started in the terminal:
```
docker compose exec backend python -m ingestion.demo burst
```
Other jobs: `big`, `bad`, `replay`, `empty-dead-queue`. Demo batches carry a short pause (0.5 or 15 seconds), so people can watch them. Real batches have no pause.

## Reliability design

| Problem | What the system does |
|---|---|
| The same data arrives twice | `UNIQUE (source, source_event_id)` and an upsert: no duplicate rows, and unchanged rows are not reported as new |
| A worker crashes while working | The message is not acknowledged, so RabbitMQ gives it to another worker |
| A batch keeps failing | It is retried until `MAX_RETRIES` (3), then moved to the dead-letter queue |
| PostgreSQL is down | Ingestion continues: the raw file is saved and the message is sent. The workers put the batch back until the database answers, and it is **not** counted as a failure |
| RabbitMQ is down | Batches stay `pending` in PostgreSQL and are sent in the next cycle |
| Redis is down | The batch still finishes (PostgreSQL has the data); only the live feed pauses |
| Bad records (null magnitude, wrong latitude, ...) | Rejected by Pydantic and counted; good records of the same file are kept |
| API returns blasts or empty fields | Non-earthquakes are skipped, missing values become `None` |
| A worker crashes or the PC restarts | `restart: unless-stopped` starts it again. After `docker kill` or `docker stop` it stays stopped, because a person stopped it: use `docker compose up -d` |

## Matching the same earthquake in different sources

USGS and EMSC use different IDs, so IDs are **not** used. Two records are treated as the same earthquake when **all three** are close:

| Rule | Default (`.env`) |
|---|---|
| Time difference | 60 seconds (`MATCH_SECONDS`) |
| Distance (haversine) | 100 km (`MATCH_KM`) |
| Magnitude difference | 0.5 (`MATCH_MAGNITUDE`) |

Each record is matched at most once (closest in time wins). Both rows are kept; the later one gets `duplicate_of` pointing to the original (USGS is the original). The dashboard hides the duplicates.

**Limitations:** this is approximate. Two real earthquakes close together (for example an aftershock) can be linked by mistake, and a real pair can be missed when the sources differ by more than the tolerances.

## Magnitude categories (project-defined)

Minor (below 3), Light (3 to 3.9), Moderate (4 to 4.9), Strong (5 to 5.9), Major (6 to 6.9), Great (7 and above).

## Tests

With the containers running:
```
docker compose exec backend python -m pytest -q
```
The 20 tests cover the reliability scenarios (duplicate data, redelivery, failure before acknowledgement, dead-letter after 3 failures, database outage, RabbitMQ outage, Redis outage, invalid records, bad API data, cross-source matching, CSV rows, ingestion without the database) and the magnitude categories. They only touch rows whose id starts with `test_` and remove them afterwards.

## Configuration

All settings are in `.env` (see `.env.example`). Important ones:

| Setting | Meaning |
|---|---|
| `INGEST_INTERVAL_MINUTES` | How often the ingestor runs |
| `WORKER_COUNT` | Number of workers started by Compose |
| `MAX_RETRIES` | Attempts before a batch goes to the dead-letter queue |
| `MATCH_SECONDS`, `MATCH_KM`, `MATCH_MAGNITUDE` | Matching tolerances |
| `POSTGRES_PASSWORD`, `RABBITMQ_PASSWORD` | Change them from `change_me` |

Secrets stay in `.env`, which is not committed.

## Project structure

```
ingestion/    USGS, EMSC and CSV ingestion, scheduler, demo jobs
staging/      batch table helpers (pending, processing, done, failed)
messaging/    RabbitMQ queues and producer
workers/      worker, transformation, validation, matching
database/     schema.sql, connection, repository (upsert)
realtime/     Redis publisher
backend/      FastAPI: REST, WebSocket, /metrics
dashboard/    Streamlit pages, charts, Viva questions
monitoring/   metrics code, Prometheus and Grafana configuration
docker/       Dockerfile
tests/        reliability tests
data/         raw files and CSV inbox (not committed), demo/ has one month of USGS data
```

## Known limitations

- Redis Pub/Sub keeps nothing: a dashboard that is closed misses live messages. It reads the history from PostgreSQL when it opens.
- The CSV reader expects USGS-style column names.
- No authentication and no HTTPS: the system is meant for local use.
- Grafana allows anonymous viewing for the demo.
- Matching is approximate (see above).
- Tested on Windows with Docker Desktop only.

## Data sources

- USGS: `https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson`
- EMSC: `https://www.seismicportal.eu/fdsnws/event/1/query` (`format=json&limit=100&orderby=time`)
- Historical CSV: USGS CSV download (see above)

## Team

- Abdullah Abuzar: 2025-AI-224
- Zeeshan Mursaleen: 2025-AI-201
