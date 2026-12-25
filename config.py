from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Find the main project folder
project_folder = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=project_folder / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Data sources
    usgs_url: str = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    emsc_url: str = "https://www.seismicportal.eu/fdsnws/event/1/query"
    emsc_limit: int = 100
    request_timeout: int = 15
    ingest_interval_minutes: int = 5

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "earthquakes"
    postgres_user: str = "quake_user"
    postgres_password: str = "change_me"

    # RabbitMQ
    rabbitmq_host: str = "localhost"
    rabbitmq_port: int = 5672
    rabbitmq_user: str = "quake_user"
    rabbitmq_password: str = "change_me"
    rabbitmq_queue: str = "batches.raw"
    max_retries: int = 3

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_channel: str = "earthquake_updates"

    # FastAPI (the dashboard reads the earthquakes from here)
    api_url: str = "http://localhost:8000"

    # Monitoring
    pushgateway_url: str = "localhost:9091"
    prometheus_url: str = "http://localhost:9090"
    grafana_url: str = "http://localhost:3000"

    # Workers
    worker_count: int = 3

    # Same earthquake in two sources: how close must they be?
    match_seconds: int = 60
    match_km: float = 100.0
    match_magnitude: float = 0.5

    @property
    def raw_folder(self) -> Path:
        return project_folder / "data" / "raw"

    @property
    def inbox_folder(self) -> Path:
        return project_folder / "data" / "inbox"

    @property
    def processed_folder(self) -> Path:
        return project_folder / "data" / "processed"

    @property
    def demo_file(self) -> Path:
        return project_folder / "data" / "demo" / "all_month.csv"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
