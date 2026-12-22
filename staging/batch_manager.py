import time

from config import get_settings
from database.connection import get_connection
from staging import batch_status

columns = "batch_id, source, raw_path, status, record_count, attempts, error, created_at, updated_at"


def row_to_dict(row):
    names = [name.strip() for name in columns.split(",")]
    return dict(zip(names, row))


def new_batch_id(source):
    """Example: usgs_20261220_101530_123 (source, date, time, milliseconds)"""
    stamp = time.strftime("%Y%m%d_%H%M%S", time.gmtime())
    milliseconds = int(time.time() * 1000) % 1000
    return f"{source}_{stamp}_{milliseconds:03d}"


def save_raw_file(source, batch_id, content, extension):
    """Save the original data exactly as received: data/raw/<source>/<date>/<batch_id>.<ext>"""
    day = time.strftime("%Y-%m-%d", time.gmtime())
    folder = get_settings().raw_folder / source / day
    folder.mkdir(parents=True, exist_ok=True)

    file_path = folder / f"{batch_id}.{extension}"

    with open(file_path, "wb") as file:
        file.write(content)

    return file_path


def create_batch(source, content, extension, record_count=None):
    """Save the raw file, add a 'pending' row to the batches table, return the batch_id."""
    batch_id = new_batch_id(source)
    file_path = save_raw_file(source, batch_id, content, extension)

    with get_connection() as conn:
        conn.execute(
            "INSERT INTO batches (batch_id, source, raw_path, record_count) VALUES (%s, %s, %s, %s)",
            (batch_id, source, str(file_path), record_count),
        )

    print(f"Created batch {batch_id} ({record_count} records)")
    return batch_id


def get_batch(batch_id):
    with get_connection() as conn:
        row = conn.execute(
            f"SELECT {columns} FROM batches WHERE batch_id = %s", (batch_id,)
        ).fetchone()
    return row_to_dict(row) if row else None


def start_processing(batch_id):
    """Set status to 'processing' and return the raw file path.
    Returns None if the batch is already done (a repeated message is then simply ignored)."""
    with get_connection() as conn:
        row = conn.execute(
            "UPDATE batches SET status = %s, attempts = attempts + 1, updated_at = now() "
            "WHERE batch_id = %s AND status <> %s RETURNING raw_path",
            (batch_status.PROCESSING, batch_id, batch_status.DONE),
        ).fetchone()
    return row[0] if row else None


def set_status(batch_id, new_status, error=None):
    with get_connection() as conn:
        conn.execute(
            "UPDATE batches SET status = %s, error = %s, updated_at = now() WHERE batch_id = %s",
            (new_status, error, batch_id),
        )


def mark_done(batch_id):
    set_status(batch_id, batch_status.DONE)


def mark_failed(batch_id, error):
    set_status(batch_id, batch_status.FAILED, error[:1000])


def list_batches(status=None, limit=100):
    sql = f"SELECT {columns} FROM batches"
    parameters = []

    if status:
        sql += " WHERE status = %s"
        parameters.append(status)

    sql += " ORDER BY created_at DESC LIMIT %s"
    parameters.append(limit)

    with get_connection() as conn:
        rows = conn.execute(sql, parameters).fetchall()
    return [row_to_dict(row) for row in rows]


def status_counts():
    """How many batches are in each status, e.g. {'pending': 2, 'done': 10, ...}"""
    with get_connection() as conn:
        rows = conn.execute("SELECT status, COUNT(*) FROM batches GROUP BY status").fetchall()

    counts = {status: 0 for status in batch_status.ALL_STATUSES}
    counts.update(dict(rows))
    return counts


def requeue_failed():
    """Recovery: put all failed batches back to 'pending'. The raw files are still on disk."""
    with get_connection() as conn:
        rows = conn.execute(
            "UPDATE batches SET status = %s, error = NULL, attempts = 0, updated_at = now() "
            "WHERE status = %s RETURNING batch_id",
            (batch_status.PENDING, batch_status.FAILED),
        ).fetchall()
    return [row[0] for row in rows]