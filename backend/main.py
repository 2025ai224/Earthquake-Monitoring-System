import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import psycopg
from fastapi import FastAPI, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from backend import services, websocket
from backend.routes import router
from config import get_settings
from database.connection import create_tables
from monitoring.metrics import queue_registry, service_up, update_queue_metrics


@asynccontextmanager
async def lifespan(app):
    """
    Prepare the tables, then start the Redis listener. Stop it when the API stops.
    """
    try:
        create_tables()
    except psycopg.OperationalError:
        print("Database not available, the tables are not checked")

    listener = asyncio.create_task(websocket.listen_to_redis())
    yield
    listener.cancel()


# docs_url=None: we make the docs page below, so it also opens without internet
app = FastAPI(title="Earthquake Monitoring System API", lifespan=lifespan, docs_url=None)

app.include_router(router)
app.include_router(websocket.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"))


@app.get("/docs", include_in_schema=False)
def docs():
    """The API docs page. Its design files are in backend/static."""
    return get_swagger_ui_html(
        openapi_url="/openapi.json",
        title="Earthquake Monitoring System API",
        swagger_js_url="/static/swagger-ui-bundle.js",
        swagger_css_url="/static/swagger-ui.css",
        swagger_favicon_url="/static/favicon.png",
    )


@app.get("/metrics")
def metrics():
    """Queue sizes, connected workers, and whether PostgreSQL and Redis answer. Read by Prometheus."""
    settings = get_settings()
    update_queue_metrics()
    service_up.labels("postgres").set(services.is_open(f"{settings.postgres_host}:{settings.postgres_port}"))
    service_up.labels("redis").set(services.is_open(f"{settings.redis_host}:{settings.redis_port}"))
    return Response(generate_latest(queue_registry), media_type=CONTENT_TYPE_LATEST)


@app.get("/")
def home():
    """Short description of the API and its endpoints."""
    return {
        "message": "Earthquake Monitoring System API",
        "docs": "/docs",
        "endpoints": [
            "/earthquakes",
            "/earthquakes/latest",
            "/statistics",
            "/magnitude-distribution",
            "/pipeline-status",
            "/batches",
            "/bursts",
            "/workers",
            "/containers",
            "/demo/{job}",
            "/metrics",
        ],
        "websocket": "/ws/earthquakes",
    }
