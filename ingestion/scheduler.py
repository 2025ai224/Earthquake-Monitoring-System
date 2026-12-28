import time

from ingestion.csv_ingestion import ingest_csv_inbox
from ingestion.emsc_ingestion import ingest_emsc
from ingestion.usgs_ingestion import ingest_usgs
from messaging.rabbitmq_producer import publish_batches
from monitoring.metrics import push_ingestion_metrics


def run_ingestion():
    """
    Run one cycle: fetch the data, save it, send one message per batch to RabbitMQ.
    Every step has its own try/except, so one failure does not stop the others.
    The ingestor never cleans data. That is the job of the workers.
    """

    start_time = time.time()
    results = {}
    batches = []

    # Step 1: USGS
    try:
        batches.append(ingest_usgs())
        results["usgs"] = True
    except Exception as error:
        print(f"USGS ingestion failed: {error}")
        results["usgs"] = False

    # Step 2: EMSC
    try:
        batches.append(ingest_emsc())
        results["emsc"] = True
    except Exception as error:
        print(f"EMSC ingestion failed: {error}")
        results["emsc"] = False

    # Step 3: CSV files in the inbox folder
    try:
        batches.extend(ingest_csv_inbox())
        results["csv"] = True
    except Exception as error:
        print(f"CSV ingestion failed: {error}")
        results["csv"] = False

    # Step 4: send the batches to RabbitMQ
    # (if RabbitMQ is down, the batches stay pending and are sent in a later cycle)
    try:
        publish_batches(batches)
        results["publish"] = True
    except Exception as error:
        print(f"Publishing to RabbitMQ failed: {error or type(error).__name__}")
        results["publish"] = False

    # Step 5: report the result of this cycle to Prometheus (through the Pushgateway)
    push_ingestion_metrics(results, time.time() - start_time)


if __name__ == "__main__":
    # cron starts this file every few minutes. It runs one cycle and then exits
    run_ingestion()
    print("Ingestion cycle finished")
