import psycopg

from config import get_settings


def get_connection():
    """Open a new PostgreSQL connection."""
    settings = get_settings()
    return psycopg.connect(settings.database_url, connect_timeout=5)