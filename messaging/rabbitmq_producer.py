import pika

from config import get_settings
from messaging.rabbitmq_config import open_channel
from staging.batch_manager import list_batches
from staging.batch_status import PENDING

settings = get_settings()


def publish_pending_batches():
    """
    Send every pending batch to RabbitMQ. The message is only the batch_id;
    the worker finds the raw file path in the batches table.
    If RabbitMQ is down, nothing is lost: the batches stay pending in PostgreSQL
    and are sent the next time this function runs.
    """

    pending_batches = list_batches(status=PENDING, limit=1000)

    if not pending_batches:
        print("No pending batches to publish")
        return 0

    connection, channel = open_channel()

    try:
        # RabbitMQ confirms every message, so we know it really arrived
        channel.confirm_delivery()

        # list_batches gives the newest first, so send the oldest first
        for batch in reversed(pending_batches):
            channel.basic_publish(
                exchange="",
                routing_key=settings.rabbitmq_queue,
                body=batch["batch_id"].encode(),
                properties=pika.BasicProperties(delivery_mode=2),
            )
            print(f"Published batch {batch['batch_id']}")
    finally:
        connection.close()

    return len(pending_batches)