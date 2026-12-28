from database.connection import get_connection

candidate_columns = ["source", "source_event_id", "event_time", "latitude", "longitude", "magnitude"]


def save_earthquakes(earthquakes, batch_id):
    """
    Save earthquakes in PostgreSQL. If the same earthquake (source + source_event_id)
    already exists, it is updated only when something changed (upsert), so processing
    the same batch twice never creates duplicates.
    All records are saved in one transaction: either all of them or none.
    Returns the earthquakes that were new or changed (the live dashboard needs only these).
    Database errors are not caught here; the worker decides what to do.
    """

    if not earthquakes:
        return []

    rows = []
    for earthquake in earthquakes:
        rows.append((
            earthquake["source"],
            earthquake["source_event_id"],
            earthquake["event_time"],
            earthquake["latitude"],
            earthquake["longitude"],
            earthquake["depth_km"],
            earthquake["magnitude"],
            earthquake.get("magnitude_type"),
            earthquake.get("magnitude_category"),
            earthquake.get("place"),
            batch_id,
        ))

    # RETURNING gives back a row only when the earthquake was inserted or updated
    changed_keys = set()

    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.executemany(
                "INSERT INTO earthquakes (source, source_event_id, event_time, latitude, longitude, "
                "depth_km, magnitude, magnitude_type, magnitude_category, place, batch_id) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (source, source_event_id) DO UPDATE SET "
                "event_time = EXCLUDED.event_time, latitude = EXCLUDED.latitude, "
                "longitude = EXCLUDED.longitude, depth_km = EXCLUDED.depth_km, "
                "magnitude = EXCLUDED.magnitude, magnitude_type = EXCLUDED.magnitude_type, "
                "magnitude_category = EXCLUDED.magnitude_category, place = EXCLUDED.place, "
                "batch_id = EXCLUDED.batch_id, updated_at = now() "
                "WHERE (earthquakes.event_time, earthquakes.latitude, earthquakes.longitude, "
                "earthquakes.depth_km, earthquakes.magnitude, earthquakes.magnitude_type, "
                "earthquakes.magnitude_category, earthquakes.place) "
                "IS DISTINCT FROM (EXCLUDED.event_time, EXCLUDED.latitude, EXCLUDED.longitude, "
                "EXCLUDED.depth_km, EXCLUDED.magnitude, EXCLUDED.magnitude_type, "
                "EXCLUDED.magnitude_category, EXCLUDED.place) "
                "RETURNING source, source_event_id",
                rows,
                returning=True,
            )

            # One result set for every record: it is empty when nothing changed
            while True:
                row = cursor.fetchone()
                if row:
                    changed_keys.add(row)
                if not cursor.nextset():
                    break

    changed_earthquakes = [
        earthquake for earthquake in earthquakes
        if (earthquake["source"], earthquake["source_event_id"]) in changed_keys
    ]

    print(f"Saved {len(rows)} earthquakes, {len(changed_earthquakes)} new or changed (batch {batch_id})")
    return changed_earthquakes


def get_matching_candidates(source, start_time, end_time):
    """
    Earthquakes of one source between two times that are not matched yet.
    These are the records we compare with a new batch from the other source.
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT source, source_event_id, event_time, latitude, longitude, magnitude "
            "FROM earthquakes e "
            "WHERE source = %s AND event_time BETWEEN %s AND %s "
            "AND duplicate_of IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM earthquakes d WHERE d.duplicate_of = e.id)",
            (source, start_time, end_time),
        ).fetchall()

    return [dict(zip(candidate_columns, row)) for row in rows]


def mark_duplicate(duplicate, original):
    """
    Link two records that are the same earthquake.
    The duplicate row points to the original row (both rows are kept).
    """
    with get_connection() as conn:
        conn.execute(
            "UPDATE earthquakes SET updated_at = now(), "
            "duplicate_of = (SELECT id FROM earthquakes WHERE source = %s AND source_event_id = %s) "
            "WHERE source = %s AND source_event_id = %s",
            (original["source"], original["source_event_id"], duplicate["source"], duplicate["source_event_id"]),
        )