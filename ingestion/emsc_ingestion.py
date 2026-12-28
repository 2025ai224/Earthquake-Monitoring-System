import json

from config import get_settings
from ingestion.http_client import fetch_raw
from staging.batch_manager import create_batch


def ingest_emsc():
    """
    Download the newest EMSC earthquakes and save them, untouched, in raw staging.
    Returns the batch.
    """

    settings = get_settings()

    # What we ask the EMSC API for: JSON format, newest earthquakes first
    parameters = {
        "format": "json",
        "limit": settings.emsc_limit,
        "orderby": "time"
    }

    # Step 1: Download the original data
    content = fetch_raw(settings.emsc_url, parameters)

    # Step 2: Count the earthquakes (only to store the number, the data is not changed)
    data = json.loads(content)
    earthquake_count = len(data.get("features", []))

    # Step 3: Save the raw file and add a "pending" batch
    batch = create_batch("emsc", content, "json", earthquake_count)

    print(f"EMSC: {earthquake_count} earthquakes saved in batch {batch['batch_id']}")

    return batch
