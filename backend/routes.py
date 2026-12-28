import pika
import psycopg
from fastapi import APIRouter, HTTPException, Query

from backend import services
from ingestion.demo import JOBS

router = APIRouter()


def run_query(function, *arguments):
    """
    Run one database query. If PostgreSQL is down, answer with a clear 503 message.
    """
    try:
        return function(*arguments)
    except psycopg.OperationalError:
        raise HTTPException(status_code=503, detail="Database is not available, try again later")


@router.get("/earthquakes")
def list_earthquakes(
    limit: int = Query(100, ge=1, le=1000),
    min_magnitude: float | None = Query(None, ge=-3, le=10),
    source: str | None = Query(None, pattern="^(usgs|emsc|csv)$"),
):
    """Newest earthquakes first. Filters: limit, min_magnitude, source."""
    return run_query(services.get_earthquakes, limit, min_magnitude, source)


@router.get("/earthquakes/latest")
def latest_earthquakes(limit: int = Query(10, ge=1, le=100)):
    """The most recent earthquakes."""
    return run_query(services.get_latest_earthquakes, limit)


@router.get("/statistics")
def statistics():
    """Summary numbers: total, average and maximum magnitude, average depth."""
    return run_query(services.get_statistics)


@router.get("/magnitude-distribution")
def magnitude_distribution():
    """How many earthquakes are in each magnitude category."""
    return run_query(services.get_magnitude_distribution)


@router.get("/pipeline-status")
def pipeline_status():
    """Batch counts by status (pending / processing / done / failed)."""
    return run_query(services.get_pipeline_status)


@router.get("/batches")
def batches(limit: int = Query(12, ge=1, le=100)):
    """The newest batches: status, attempts and the worker that took them."""
    return run_query(services.get_batches, limit)


@router.get("/bursts")
def bursts():
    """Speed of every demo burst: how many workers shared it and how long it took."""
    return run_query(services.get_bursts)


@router.get("/workers")
def workers():
    """The workers that Prometheus can reach right now, and the batches each one finished."""
    return run_query(services.get_workers)


@router.get("/containers")
def containers():
    """Which containers answer right now."""
    return services.get_containers()


@router.get("/alerts")
def alerts():
    """The alert rules of Prometheus and their state (inactive, pending, firing)."""
    return services.get_alerts()


@router.post("/demo/{job}")
def run_demo_job(job: str):
    """Start one demo job: burst, big, bad, replay or empty-dead-queue."""
    if job not in JOBS:
        raise HTTPException(status_code=404, detail=f"Choose one of: {', '.join(JOBS)}")

    try:
        return run_query(JOBS[job])
    except (pika.exceptions.AMQPError, OSError):
        raise HTTPException(
            status_code=503,
            detail="RabbitMQ is not available. The batches stay pending and are sent in the next ingestion cycle",
        )
