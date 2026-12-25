import json

import pika
import psycopg

from config import get_settings
from messaging.rabbitmq_config import open_channel
from staging.batch_manager import list_batches
from staging.batch_status import PENDING

settings = get_settings()


def send_batch(channel, batch):
    """
    Send one message to the queue. The message is small: it only says which raw file to process.
    """
    message = {
        "batch_id": batch["batch_id"],
        "source": batch["source"],
        "raw_path": batch["raw_path"],
        "record_count": batch["record_count"],
        "pause": batch.get("pause", 0),
    }

    channel.basic_publish(
        exchange="",
        routing_key=settings.rabbitmq_queue,
        body=json.dumps(message).encode(),
        # delivery_mode 2 = RabbitMQ writes the message to disk
        properties=pika.BasicProperties(delivery_mode=2),
    )
    print(f"Published batch {batch['batch_id']}")


def publish_batches(new_batches):
    """
    Send the new batches to RabbitMQ, one message per batch.
    If RabbitMQ was down earlier, the old batches are still 'pending' in PostgreSQL.
    They are sent again, but only when the queue is empty. Otherwise the same batch
    would wait in the queue two times.
    """

    connection, channel = open_channel()

    try:
        # RabbitMQ confirms every message, so we know it really arrived
        channel.confirm_delivery()

        queue = channel.queue_declare(queue=settings.rabbitmq_queue, passive=True)
        queue_was_empty = queue.method.message_count == 0

        for batch in new_batches:
            send_batch(channel, batch)

        if queue_was_empty:
            publish_old_batches(channel, new_batches)
    finally:
        connection.close()


def publish_old_batches(channel, new_batches):
    """
    Send batches that are still 'pending' from an earlier cycle.
    """
    new_ids = [batch["batch_id"] for batch in new_batches]

    try:
        pending_batches = list_batches(status=PENDING, limit=1000)
    except psycopg.OperationalError:
        print("Database not available, old pending batches are checked in the next cycle")
        return

    # list_batches gives the newest first, so send the oldest first
    for batch in reversed(pending_batches):
        if batch["batch_id"] not in new_ids:
            send_batch(channel, batch)
