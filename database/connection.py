import psycopg

from config import get_settings, project_folder


def get_connection():
    """Open a new PostgreSQL connection."""
    settings = get_settings()
    return psycopg.connect(settings.database_url, connect_timeout=5)


def create_tables():
    """Run schema.sql. Every command in it says IF NOT EXISTS, so running it again is safe."""
    with get_connection() as conn:
        conn.execute((project_folder / "database" / "schema.sql").read_text(encoding="utf-8"))
