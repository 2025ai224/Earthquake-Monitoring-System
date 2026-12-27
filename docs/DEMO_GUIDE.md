# Demo guide

For Abdullah Abuzar (2025-AI-224) and Zeeshan Mursaleen (2025-AI-201).

## 15 minutes before sir comes

1. Start Docker Desktop and wait until it says that it is running.
2. In the project folder: `docker compose up -d --build`
3. `docker compose ps` must show 12 containers. postgres, rabbitmq, redis and backend must say healthy.
4. Open these tabs: dashboard http://localhost:8501, Grafana http://localhost:3000, Prometheus http://localhost:9090/targets, RabbitMQ http://localhost:15672
5. Put the terminal and the dashboard side by side.
6. Do test 1 and test 2 once for practice, then press **Empty the dead-letter queue** if it is not 0.

## Say this first (one minute)

"Our system collects earthquakes from USGS and EMSC every five minutes. The ingestor saves the raw file and sends one message to RabbitMQ. Three identical workers take the messages, clean the data and save it in PostgreSQL. Redis and a WebSocket push new earthquakes to the dashboard. Prometheus collects numbers from all parts, and Grafana draws them. Every part is a Docker container, and one command starts all of them."

Then open the Pipeline page and point at each box.

## The tests

Choose the test on the Live Demo page. The first five are the ones in the project slides. If there is only a little time, show 1, 2 and 5.

### 1. Scaling: 1 worker, then 4

1. Keep only one worker: `docker compose up -d --scale worker=1`
2. Queue 50 batches and wait until they are done: press **Queue 50 batches**
3. Now run four workers: `docker compose up -d --scale worker=4`
4. Queue 50 batches again: press **Queue 50 batches**
5. Back to normal: `docker compose up -d --scale worker=3`

**You will see:** The table below shows both runs. Four workers finish more batches per minute. Each demo batch has a pause of half a second, so we can watch it.

**Say:** "All workers run the same code and read the same queue. I did not change any code. I only changed the number of containers, and the work was shared."

### 2. Fault tolerance: stop a worker in the middle of a batch

1. Send one long batch. It takes about 15 seconds: press **Send the long batch**
2. Find the busy worker in the table below and copy its ID. Then kill it: `docker kill PUT-THE-WORKER-ID-HERE`
3. Bring the worker back: `docker compose up -d`

**You will see:** In the batch table the attempts change from 1 to 2, and another worker ID appears. The batch ends as done.

**Say:** "The worker sends its acknowledgement only after the data is saved. It died before that, so RabbitMQ gave the message to another worker. Nothing was lost."

### 3. Idempotency: process the same batch two times

1. Send the last finished batch again: press **Send the last batch again**

**You will see:** The number of rows before and after is the same.

**Say:** "Every earthquake has a unique key: source and source_event_id. If it already exists, the row is updated and no new row is made."

### 4. Decoupling: stop the database

1. Stop PostgreSQL: `docker compose stop postgres`
2. Run one ingestion cycle: `docker compose restart ingestor`
3. Look at what the ingestor did: `docker compose logs --tail 12 ingestor`
4. Start PostgreSQL again: `docker compose start postgres`

**You will see:** The log says the raw file is saved and the batch is published, although the database is down. After the start, the workers finish these batches.

**Say:** "The ingestor does not need the database to continue. The file is on disk and the message is in RabbitMQ. The workers try again until PostgreSQL is back."

### 5. Observability: make an alert fire

1. Stop all workers: `docker compose stop worker`
2. Queue 50 batches: press **Queue 50 batches**
3. Open Grafana and wait a little more than one minute: open http://localhost:3000
4. Start the workers again: `docker compose start worker`

**You will see:** WorkerDown fires after 30 seconds and QueueBacklog after one minute. When the workers are back, the queue becomes empty and the alerts return to OK.

**Say:** "Prometheus reads the numbers every few seconds and checks our rules. Grafana only draws them. So we see a problem before a user complains."

### 6. Bad data: dead-letter queue

1. Send a file that is not JSON: press **Send a bad batch**
2. When you are finished, empty the dead-letter queue: press **Empty the dead-letter queue**

**You will see:** The batch is tried 3 times, becomes failed, and the dead-letter queue shows 1.

**Say:** "One bad file must not block the queue for ever. After three attempts it is moved to a second queue, so we can look at it later. The good batches continue."

### 7. RabbitMQ stops

1. Stop RabbitMQ: `docker compose stop rabbitmq`
2. Run one ingestion cycle: `docker compose restart ingestor`
3. Start RabbitMQ again: `docker compose start rabbitmq`
4. Wait 20 seconds, then run one more cycle: `docker compose restart ingestor`

**You will see:** While it is stopped, the new batches stay pending. After the start, they are sent and become done.

**Say:** "Without RabbitMQ no new work reaches the workers, but no data is lost. The raw file is on disk and the batch is pending in PostgreSQL. The next cycle sends it."

### 8. Redis stops

1. Stop Redis: `docker compose stop redis`
2. Send a batch: press **Send the last batch again**
3. Start Redis again: `docker compose start redis`

**You will see:** The batch still becomes done. Only the live feed on the Earthquakes page is paused.

**Say:** "Redis only carries live messages. The permanent copy is in PostgreSQL, so the pipeline continues."

## If sir gives his own order

| Sir says | Command |
|---|---|
| Stop one worker | `docker stop earthquake-monitoring-system-worker-2` |
| Stop all workers | `docker compose stop worker` |
| Start all workers | `docker compose start worker` |
| Run only one worker | `docker compose up -d --scale worker=1` |
| Stop any container | `docker compose stop NAME` |
| Start it again | `docker compose start NAME` |
| Everything back to normal | `docker compose up -d --scale worker=3` |
| Show what it is doing | `docker compose logs -f worker` |

The answer for every container is on the page Viva, tab Containers.

## If something goes wrong

| Problem | Do this |
|---|---|
| A page says the API is not answering | `docker compose up -d`, wait 30 seconds |
| "port is already allocated" | Another program uses the port. Close it, or stop old containers with `docker compose down` |
| No internet | The pipeline still works with the demo buttons. Only new USGS and EMSC data is missing |
| Everything is confusing | `docker compose down`, then `docker compose up -d`. The saved data stays |
