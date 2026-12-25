import time

import pika

from config import get_settings

settings = get_settings()

# Messages that fail too many times are moved to this queue (dead-letter queue)
dead_queue = settings.rabbitmq_queue + ".dead"


def connect_rabbitmq():
    """
    Connect to RabbitMQ. RabbitMQ may still be starting, so try 3 times.
    """
    credentials = pika.PlainCredentials(settings.rabbitmq_user, settings.rabbitmq_password)
    parameters = pika.ConnectionParameters(
        host=settings.rabbitmq_host,
        port=settings.rabbitmq_port,
        credentials=credentials,
    )

    for attempt in range(3):
        try:
            return pika.BlockingConnection(parameters)
        except (pika.exceptions.AMQPConnectionError, OSError):
            if attempt == 2:
                raise
            print(f"RabbitMQ not ready, trying again (attempt {attempt + 1}/3)")
            time.sleep(2)


def declare_queues(channel):
    """
    Create the queues if they do not exist yet.
    Producer and workers both call this, so the settings stay the same everywhere.
    """
    # Dead-letter queue first (durable = survives a RabbitMQ restart)
    channel.queue_declare(queue=dead_queue, durable=True)

    # Main queue: a message that is rejected without requeue goes to the dead-letter queue
    channel.queue_declare(
        queue=settings.rabbitmq_queue,
        durable=True,
        arguments={
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": dead_queue,
        },
    )


def open_channel():
    """
    Connect, create the queues and return (connection, channel).
    """
    connection = connect_rabbitmq()
    channel = connection.channel()
    declare_queues(channel)

    return connection, channel