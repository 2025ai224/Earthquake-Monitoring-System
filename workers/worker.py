import json
import time

import pandas as pd
import pika
import psycopg

from config import get_settings
from database.repository import get_matching_candidates, mark_duplicate, save_earthquakes
from messaging.rabbitmq_config import open_channel
from monitoring.metrics import (
    batch_seconds,
    batches_failed,
    batches_processed,
    rows_written,
    start_metrics_server,
    worker_busy,
    worker_name,
)
from realtime.redis_publisher import publish_earthquakes
from staging.batch_manager import get_batch, mark_done, mark_failed, register_batch, start_processing
from workers.deduplication import find_matches
from workers.transformation import transform_csv, transform_emsc, transform_usgs
from workers.validation import validate_earthquakes

settings = get_settings()


def match_with_other_source(source, earthquakes):
    """
    Link earthquakes that the other source also reported.
    USGS is the original; the EMSC (or CSV) record points to it.
    """

    if not earthquakes:
        return

    other_source = "emsc" if source == "usgs" else "usgs"

    # Only look at the other source's earthquakes near the times of this batch
    times = pd.to_datetime([earthquake["event_time"] for earthquake in earthquakes], utc=True)
    start_time = times.min() - pd.Timedelta(settings.match_seconds, unit="s")
    end_time = times.max() + pd.Timedelta(settings.match_seconds, unit="s")
    candidates = get_matching_candidates(other_source, start_time, end_time)

    # find_matches always gives (duplicate, original) pairs
    if source == "usgs":
        pairs = find_matches(candidates, earthquakes)
    else:
        pairs = find_matches(earthquakes, candidates)

    for duplicate, original in pairs:
        mark_duplicate(duplicate, original)

    print(f"Matched {len(pairs)} earthquakes with {other_source.upper()}")


def process_batch(batch_id, source, raw_path):
    """
    Read the raw file, clean it, save it in PostgreSQL and match it with the other source.
    """

    # Step 1: read the raw file (JSON from the APIs, CSV from the inbox)
    if source == "csv":
        # sep=None lets Pandas find out if the file uses commas or tabs
        csv_df = pd.read_csv(raw_path, sep=None, engine="python")
        rows = csv_df.astype(object).where(csv_df.notna(), None).to_dict("records")
    else:
        with open(raw_path, "rb") as file:
            features = json.loads(file.read()).get("features", [])

    # Step 2: transform into flat records
    if source == "usgs":
        earthquakes = transform_usgs(features)
    elif source == "emsc":
        earthquakes = transform_emsc(features)
    elif source == "csv":
        earthquakes = transform_csv(rows)
    else:
        raise ValueError(f"Cannot process source: {source}")

    # Step 3: validate (invalid records are skipped)
    validated_earthquakes = validate_earthquakes(earthquakes)

    # Step 4: save in PostgreSQL (upsert, so repeating a batch is safe)
    new_earthquakes = save_earthquakes(validated_earthquakes, batch_id)
    rows_written.labels(source=source).inc(len(new_earthquakes))

    # Step 5: find the same earthquake in the other source
    match_with_other_source(source, validated_earthquakes)

    # Step 6: tell the live dashboard about the new earthquakes (only after the data is saved)
    # A CSV file is historical data, not live news, so it is not sent to the live feed
    if source != "csv":
        publish_earthquakes(new_earthquakes)


def handle_failure(channel, method, batch_id, error):
    """
    A batch failed: try again until MAX_RETRIES, then send it to the dead-letter queue.
    """

    try:
        mark_failed(batch_id, str(error))
        attempts = get_batch(batch_id)["attempts"]
    except Exception:
        # PostgreSQL is not available, so the failure cannot be recorded: try again later
        print("Database not available, the batch will be tried again")
        time.sleep(5)
        channel.basic_nack(method.delivery_tag, requeue=True)
        return

    if attempts >= settings.max_retries:
        print(f"Batch {batch_id} failed {attempts} times, sent to the dead-letter queue")
        channel.basic_nack(method.delivery_tag, requeue=False)
    else:
        print(f"Batch {batch_id} will be tried again (attempt {attempts}/{settings.max_retries})")
        time.sleep(2)
        channel.basic_nack(method.delivery_tag, requeue=True)


def read_message(body):
    """
    Turn the message back into a batch. A message that is not JSON is read as a plain batch_id.
    """
    text = body.decode()

    try:
        return json.loads(text)
    except ValueError:
        return {"batch_id": text}


def handle_message(channel, method, properties, body):
    """
    Called for every message (one message = one batch).
    The message is acknowledged ONLY after the data is saved in PostgreSQL.
    """

    message = read_message(body)
    batch_id = message["batch_id"]
    worker_busy.set(1)

    try:
        # The row is missing when PostgreSQL was down during ingestion, so add it now
        if "raw_path" in message:
            register_batch(message)

        raw_path = start_processing(batch_id, worker_name)

        # None means: the batch is already done, or it does not exist
        if raw_path is None:
            if get_batch(batch_id) is None:
                print(f"Unknown batch {batch_id}, sent to the dead-letter queue")
                channel.basic_nack(method.delivery_tag, requeue=False)
            else:
                print(f"Batch {batch_id} is already done, skipped")
                channel.basic_ack(method.delivery_tag)
            return

        batch = get_batch(batch_id)
        print(f"Processing batch {batch_id} ({batch['source']})")

        with batch_seconds.time():
            # Demo batches carry a short pause, so people can watch them. Real batches have none
            time.sleep(message.get("pause", 0))
            process_batch(batch_id, batch["source"], raw_path)

        mark_done(batch_id)
        batches_processed.inc()
        channel.basic_ack(method.delivery_tag)
        print(f"Batch {batch_id} done")

    except psycopg.OperationalError:
        # PostgreSQL is down: this is not the batch's fault, so it is NOT counted as a failure
        print("Database not available, the batch will be tried again")
        time.sleep(5)
        channel.basic_nack(method.delivery_tag, requeue=True)

    except Exception as error:
        print(f"Batch {batch_id} failed: {error}")
        batches_failed.inc()
        handle_failure(channel, method, batch_id, error)

    finally:
        worker_busy.set(0)


def consume_batches():
    """
    Connect to RabbitMQ and process batches until the connection stops.
    """

    connection, channel = open_channel()

    # One batch at a time per worker, so several workers share the work fairly
    channel.basic_qos(prefetch_count=1)
    channel.basic_consume(queue=settings.rabbitmq_queue, on_message_callback=handle_message)

    print(f"Worker {worker_name} is waiting for batches")

    try:
        channel.start_consuming()
    finally:
        connection.close()


if __name__ == "__main__":
    start_metrics_server(8001)

    try:
        while True:
            try:
                consume_batches()
            except (pika.exceptions.AMQPError, OSError) as error:
                print(f"Lost the RabbitMQ connection ({error or type(error).__name__}). Trying again in 5 seconds...")
                time.sleep(5)
    except KeyboardInterrupt:
        print("Worker stopped.")
