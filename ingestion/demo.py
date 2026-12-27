"""
Small jobs for the live demo. They use the same functions as the real pipeline.

    docker compose exec backend python -m ingestion.demo burst
    docker compose exec backend python -m ingestion.demo big
    docker compose exec backend python -m ingestion.demo bad
    docker compose exec backend python -m ingestion.demo replay
"""

import sys
import time

import pandas as pd

from config import get_settings
from database.connection import get_connection
from messaging.rabbitmq_config import dead_queue, open_channel
from messaging.rabbitmq_producer import publish_batches
from staging.batch_manager import create_batch, last_done_batch, set_status
from staging.batch_status import PENDING

# A real batch takes a fraction of a second. These pauses make the demo slow enough to watch
BURST_PAUSE = 0.5
BIG_PAUSE = 15


def send_burst(count=50):
    """
    Cut one month of real USGS data into many small files and queue them all at once.
    Every batch has different earthquakes, so the workers never wait for each other.
    """
    month_df = pd.read_csv(get_settings().demo_file, dtype=str, keep_default_na=False)
    burst_name = "burst" + time.strftime("%m%d%H%M%S", time.gmtime())
    batches = []

    for number in range(count):
        # Rows number, number + count, number + 2 * count ...
        part_df = month_df.iloc[number::count]
        content = part_df.to_csv(index=False).encode()
        batch_id = f"{burst_name}_{number + 1:02d}"
        batch = create_batch("csv", content, "csv", len(part_df), batch_id)
        batch["pause"] = BURST_PAUSE
        batches.append(batch)

    publish_batches(batches)

    return {"message": f"{count} batches are in the queue", "burst": burst_name}


def send_big_batch():
    """
    Queue the whole month as one batch with a longer pause,
    so there is time to stop the worker in the middle of its work.
    """
    file_path = get_settings().demo_file
    batch = create_batch("csv", file_path.read_bytes(), "csv", len(pd.read_csv(file_path)))
    batch["pause"] = BIG_PAUSE
    publish_batches([batch])

    return {"message": f"Big batch sent ({batch['record_count']} rows)", "batch_id": batch["batch_id"]}


def send_bad_batch():
    """
    Queue a file that is not JSON. The workers cannot read it, so it fails 3 times.
    """
    batch = create_batch("usgs", b"this is not JSON", "json", 0)
    publish_batches([batch])

    return {"message": "Bad batch sent", "batch_id": batch["batch_id"]}


def count_earthquakes():
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM earthquakes").fetchone()[0]


def replay_batch():
    """
    Process the last finished batch one more time. The number of rows must stay the same.
    """
    batch = last_done_batch()

    if batch is None:
        return {"message": "No finished batch yet", "batch_id": None}

    rows_before = count_earthquakes()
    set_status(batch["batch_id"], PENDING)
    publish_batches([batch])

    return {
        "message": f"Batch {batch['batch_id']} is in the queue again",
        "batch_id": batch["batch_id"],
        "rows_before": rows_before,
    }


def empty_dead_queue():
    """
    Remove the messages from the dead-letter queue. The raw files stay on disk.
    """
    connection, channel = open_channel()
    channel.queue_purge(dead_queue)
    connection.close()

    return {"message": "The dead-letter queue is empty"}


JOBS = {
    "burst": send_burst,
    "big": send_big_batch,
    "bad": send_bad_batch,
    "replay": replay_batch,
    "empty-dead-queue": empty_dead_queue,
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in JOBS:
        print("Choose one job:", ", ".join(JOBS))
    else:
        print(JOBS[sys.argv[1]]())
