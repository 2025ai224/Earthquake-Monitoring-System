import socket
import time

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, push_to_gateway, start_http_server

from config import get_settings
from messaging.rabbitmq_config import dead_queue, open_channel

settings = get_settings()


# Inside Docker the host name is the container ID, so every worker has its own name
worker_name = socket.gethostname()


# ---------- Worker metrics (each worker shows them on its own /metrics page) ----------

batches_processed = Counter("batches_processed_total", "Batches saved successfully", ["worker"]).labels(worker_name)
batches_failed = Counter("batches_failed_total", "Batch attempts that failed", ["worker"]).labels(worker_name)
batch_seconds = Histogram("batch_processing_seconds", "Time taken to process one batch", ["worker"]).labels(worker_name)
rows_written = Counter("rows_written_total", "New or changed earthquakes saved", ["source"])
worker_busy = Gauge("worker_busy", "1 while the worker is processing a batch, 0 when it is waiting", ["worker"]).labels(worker_name)


def start_metrics_server(port=8001):
    """
    Open a small web page (/metrics) that Prometheus reads every few seconds.
    """
    try:
        start_http_server(port)
        print(f"Metrics available on port {port}")
    except OSError:
        # Happens when several workers run on one computer (the port is already used)
        print(f"Metrics port {port} is already in use, metrics are switched off for this worker")


# ---------- Queue metrics (the API shows them, because RabbitMQ knows the queue sizes) ----------

queue_registry = CollectorRegistry()
rabbitmq_up = Gauge("rabbitmq_up", "1 if RabbitMQ answered", registry=queue_registry)
queue_messages = Gauge("queue_messages", "Messages waiting in a queue", ["queue"], registry=queue_registry)
queue_consumers = Gauge("queue_consumers", "Workers connected to a queue", ["queue"], registry=queue_registry)
workers_expected = Gauge("workers_expected", "Workers that should run (WORKER_COUNT)", registry=queue_registry)
workers_expected.set(settings.worker_count)
service_up = Gauge("service_up", "1 if the service answered", ["service"], registry=queue_registry)


def update_queue_metrics():
    """
    Ask RabbitMQ how many messages wait in each queue and how many workers are connected.
    """
    try:
        connection, channel = open_channel()
        for queue in [settings.rabbitmq_queue, dead_queue]:
            info = channel.queue_declare(queue=queue, passive=True)
            queue_messages.labels(queue=queue).set(info.method.message_count)
            queue_consumers.labels(queue=queue).set(info.method.consumer_count)
        connection.close()
        rabbitmq_up.set(1)
    except Exception as error:
        print(f"Could not read the queues: {error or type(error).__name__}")
        rabbitmq_up.set(0)
        # Without RabbitMQ no worker can be connected
        queue_consumers.labels(queue=settings.rabbitmq_queue).set(0)


# ---------- Ingestor metrics (the ingestor is short-lived, so it PUSHES to the Pushgateway) ----------

def push_ingestion_metrics(results, seconds):
    """
    results = {"usgs": True, "emsc": False, ...}  (True = the step worked)
    """
    registry = CollectorRegistry()
    step_ok = Gauge("ingest_step_ok", "1 if the step worked in the last cycle", ["step"], registry=registry)
    last_run = Gauge("ingest_last_run_timestamp", "Time of the last ingestion cycle", registry=registry)
    cycle_seconds = Gauge("ingest_cycle_seconds", "Duration of the last ingestion cycle", registry=registry)

    for step, worked in results.items():
        step_ok.labels(step=step).set(1 if worked else 0)
    last_run.set(time.time())
    cycle_seconds.set(seconds)

    try:
        push_to_gateway(settings.pushgateway_url, job="ingestor", registry=registry, timeout=5)
    except Exception as error:
        print(f"Pushgateway not available: {error}")
