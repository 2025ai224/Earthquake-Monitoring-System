import socket

import requests

from config import get_settings
from database.connection import get_connection
from messaging.rabbitmq_config import dead_queue
from monitoring.metrics import queue_consumers, queue_messages, update_queue_metrics
from staging.batch_manager import list_batches, status_counts

settings = get_settings()

earthquake_columns = (
    "id, source, source_event_id, event_time, latitude, longitude, depth_km, "
    "magnitude, magnitude_type, magnitude_category, place"
)

category_order = ["Minor", "Light", "Moderate", "Strong", "Major", "Great"]


def row_to_dict(row):
    """
    Turn one database row into a dictionary.
    """
    keys = [column.strip() for column in earthquake_columns.split(",")]
    return dict(zip(keys, row))


def get_earthquakes(limit=100, min_magnitude=None, source=None):
    """
    Newest earthquakes first. An earthquake reported by both USGS and EMSC
    is shown once (the duplicate row is hidden).
    """
    sql = f"SELECT {earthquake_columns} FROM earthquakes WHERE duplicate_of IS NULL"
    parameters = []

    if min_magnitude is not None:
        sql += " AND magnitude >= %s"
        parameters.append(min_magnitude)

    if source:
        sql += " AND source = %s"
        parameters.append(source)

    sql += " ORDER BY event_time DESC LIMIT %s"
    parameters.append(limit)

    with get_connection() as conn:
        rows = conn.execute(sql, parameters).fetchall()

    return [row_to_dict(row) for row in rows]


def get_latest_earthquakes(limit=10):
    """
    The most recent earthquakes.
    """
    return get_earthquakes(limit=limit)


def get_statistics():
    """
    Summary numbers for the dashboard (each real earthquake is counted once).
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COUNT(*), AVG(magnitude), MAX(magnitude), AVG(depth_km), MAX(event_time) "
            "FROM earthquakes WHERE duplicate_of IS NULL"
        ).fetchone()
        matched = conn.execute(
            "SELECT COUNT(*) FROM earthquakes WHERE duplicate_of IS NOT NULL"
        ).fetchone()[0]
        by_source = conn.execute(
            "SELECT source, COUNT(*) FROM earthquakes GROUP BY source ORDER BY source"
        ).fetchall()

    return {
        "total_earthquakes": row[0],
        "average_magnitude": round(row[1], 2) if row[1] is not None else None,
        "maximum_magnitude": row[2],
        "average_depth_km": round(row[3], 1) if row[3] is not None else None,
        "latest_event_time": row[4],
        "matched_across_sources": matched,
        "rows_by_source": {source: number for source, number in by_source},
    }


def get_magnitude_distribution():
    """
    How many earthquakes are in each magnitude category.
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT magnitude_category, COUNT(*) FROM earthquakes "
            "WHERE duplicate_of IS NULL AND magnitude_category IS NOT NULL "
            "GROUP BY magnitude_category"
        ).fetchall()

    counts = {category: 0 for category in category_order}
    counts.update({category: number for category, number in rows})

    return counts


def get_pipeline_status():
    """
    Batch counts by status (pending / processing / done / failed).
    """
    counts = status_counts()
    counts["total_batches"] = sum(counts.values())

    return counts


def get_batches(limit=12):
    """
    The newest batches, without the path of the raw file.
    """
    batches = list_batches(limit=limit)

    for batch in batches:
        del batch["raw_path"]

    return batches


def get_bursts():
    """
    Speed of every demo burst. The time starts with the first batch a worker took
    and stops with the last batch that was finished.
    """
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT split_part(batch_id, '_', 1), COUNT(*), COUNT(*) FILTER (WHERE status = 'done'), "
            "COUNT(DISTINCT worker), "
            "EXTRACT(EPOCH FROM MAX(updated_at) - MIN(started_at)) "
            "FROM batches WHERE batch_id LIKE 'burst%' "
            "GROUP BY 1 ORDER BY MIN(created_at) DESC LIMIT 6"
        ).fetchall()

    bursts = []

    for name, batches, done, workers, seconds in rows:
        finished = batches == done and seconds
        bursts.append({
            "burst": name,
            "batches": batches,
            "done": done,
            "workers": workers,
            "seconds": round(float(seconds), 1) if finished else None,
            "batches_per_minute": round(done / float(seconds) * 60) if finished else None,
        })

    return bursts


def ask_prometheus(query):
    """
    Send one PromQL question to Prometheus. Returns None if Prometheus does not answer.
    """
    try:
        response = requests.get(
            settings.prometheus_url + "/api/v1/query", params={"query": query}, timeout=3
        )
        response.raise_for_status()
        return response.json()["data"]["result"]
    except requests.RequestException as error:
        print(f"Prometheus did not answer: {error}")
        return None


def get_workers():
    """
    Running workers (from Prometheus) with the number of batches each one finished (from PostgreSQL).
    """
    answer = ask_prometheus("worker_busy")

    if answer is None:
        return None

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT worker, COUNT(*) FROM batches WHERE status = 'done' GROUP BY worker"
        ).fetchall()

    finished = dict(rows)
    workers = []

    for series in answer:
        name = series["metric"]["worker"]
        workers.append({
            "worker": name,
            "busy": series["value"][1] == "1",
            "batches_done": finished.get(name, 0),
        })

    return sorted(workers, key=lambda worker: worker["worker"])


def is_open(address):
    """
    True if something answers at this address, for example "postgres:5432".
    """
    host, port = address.replace("http://", "").split(":")

    try:
        with socket.create_connection((host, int(port)), timeout=1):
            return True
    except OSError:
        return False


def get_containers():
    """
    Which containers answer right now, and the size of the two queues.
    """
    addresses = {
        "postgres": f"{settings.postgres_host}:{settings.postgres_port}",
        "rabbitmq": f"{settings.rabbitmq_host}:{settings.rabbitmq_port}",
        "redis": f"{settings.redis_host}:{settings.redis_port}",
        "prometheus": settings.prometheus_url,
        "pushgateway": settings.pushgateway_url,
        "grafana": settings.grafana_url,
    }
    answers = {name: is_open(address) for name, address in addresses.items()}

    # RabbitMQ knows how many workers are connected and how many batches wait
    waiting = dead = workers = None

    if answers["rabbitmq"]:
        update_queue_metrics()
        waiting = read_gauge(queue_messages, settings.rabbitmq_queue)
        dead = read_gauge(queue_messages, dead_queue)
        workers = read_gauge(queue_consumers, settings.rabbitmq_queue)

    # The ingestor reports the time of its last cycle through the Pushgateway
    last_run = ask_prometheus("time() - ingest_last_run_timestamp") if answers["prometheus"] else None

    return {
        "up": answers,
        "workers_connected": workers,
        "workers_expected": settings.worker_count,
        "batches_waiting": waiting,
        "dead_letter": dead,
        "seconds_since_ingestion": round(float(last_run[0]["value"][1])) if last_run else None,
    }


def read_gauge(gauge, queue):
    """
    The current value of one Prometheus gauge for one queue.
    """
    for metric in gauge.collect():
        for sample in metric.samples:
            if sample.labels.get("queue") == queue:
                return int(sample.value)

    return None


def get_alerts():
    """
    The alert rules of Prometheus and their state.
    """
    try:
        response = requests.get(settings.prometheus_url + "/api/v1/rules", timeout=3)
        response.raise_for_status()
        rules = response.json()["data"]["groups"][0]["rules"]
    except (requests.RequestException, LookupError) as error:
        print(f"Prometheus did not answer: {error}")
        return None

    return [
        {"alert": rule["name"], "state": rule["state"], "rule": rule["query"],
         "meaning": rule["annotations"]["summary"]}
        for rule in rules
    ]
