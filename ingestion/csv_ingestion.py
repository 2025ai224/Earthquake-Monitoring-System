import pandas as pd

from config import get_settings
from staging.batch_manager import create_batch


def ingest_csv_inbox():
    """
    Save every new CSV file from the inbox folder, untouched, in raw staging.
    Returns a list of batch_ids.
    """

    inbox_folder = get_settings().inbox_folder
    done_folder = inbox_folder / "ingested"

    batch_ids = []

    # Process one CSV file at a time
    for file_path in sorted(inbox_folder.glob("*.csv")):

        content = file_path.read_bytes()

        # Skip empty files
        if not content.strip():
            print(f"Skipped empty file: {file_path.name}")
            continue

        # Count the rows with Pandas (this also shows if the CSV is broken)
        try:
            row_count = len(pd.read_csv(file_path))
        except (pd.errors.EmptyDataError, pd.errors.ParserError) as error:
            print(f"Skipped invalid CSV file {file_path.name}: {error}")
            continue

        # Save the raw file and add a "pending" batch
        batch_id = create_batch("csv", content, "csv", row_count)
        batch_ids.append(batch_id)

        print(f"CSV: {row_count} rows from {file_path.name} saved in batch {batch_id}")

        # Move the file so it is not ingested again
        done_folder.mkdir(exist_ok=True)
        file_path.replace(done_folder / file_path.name)

    return batch_ids