import time

from config import get_settings
from ingestion.csv_ingestion import ingest_csv_inbox
from ingestion.emsc_ingestion import ingest_emsc
from ingestion.usgs_ingestion import ingest_usgs
from messaging.rabbitmq_producer import publish_pending_batches

settings = get_settings()


def run_ingestion():
    """
    Run one cycle: fetch the data, then send the pending batches to RabbitMQ.
    Every step has its own try/except, so one failure does not stop the others.
    """

    # Step 1: USGS
    try:
        ingest_usgs()
    except Exception as error:
        print(f"USGS ingestion failed: {error}")

    # Step 2: EMSC
    try:
        ingest_emsc()
    except Exception as error:
        print(f"EMSC ingestion failed: {error}")

    # Step 3: CSV files in the inbox folder
    try:
        ingest_csv_inbox()
    except Exception as error:
        print(f"CSV ingestion failed: {error}")

    # Step 4: send every pending batch to RabbitMQ
    # (if RabbitMQ is down, the batches stay pending and are sent next time)
    try:
        publish_pending_batches()
    except Exception as error:
        print(f"Publishing to RabbitMQ failed: {error}")


if __name__ == "__main__":
    try:
        while True:
            run_ingestion()
            print(f"Waiting {settings.ingest_interval_minutes} minutes...")
            time.sleep(settings.ingest_interval_minutes * 60)
    except KeyboardInterrupt:
        print("Scheduler stopped.")