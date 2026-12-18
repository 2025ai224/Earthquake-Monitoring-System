from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Data sources
    usgs_url: str = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
    emsc_url: str = "https://www.seismicportal.eu/fdsnws/event/1/query"
    emsc_limit: int = 100
    request_timeout: int = 15
    ingest_interval_minutes: int = 5

    # Folders
    data_dir: Path = Path("data")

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

    # Workers
    worker_count: int = 3

    # Same earthquake in two sources: how close must they be?
    match_seconds: int = 60
    match_km: float = 100.0
    match_magnitude: float = 0.5

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def inbox_dir(self) -> Path:
        return self.data_dir / "inbox"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()