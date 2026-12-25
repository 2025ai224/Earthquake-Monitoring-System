from config import get_settings


def main():
    settings = get_settings()

    # Create the data folders if they do not exist
    for source in ["usgs", "emsc", "csv"]:
        (settings.raw_folder / source).mkdir(parents=True, exist_ok=True)

    settings.inbox_folder.mkdir(parents=True, exist_ok=True)
    settings.processed_folder.mkdir(parents=True, exist_ok=True)

    print("Earthquake Monitoring System - configuration OK")
    print("USGS url   :", settings.usgs_url)
    print("EMSC url   :", settings.emsc_url)
    print("Raw folder :", settings.raw_folder)
    print("Database   :", f"{settings.postgres_host}:{settings.postgres_port}/{settings.postgres_db}")
    print("RabbitMQ   :", f"{settings.rabbitmq_host}:{settings.rabbitmq_port}, queue = {settings.rabbitmq_queue}")
    print("Redis      :", f"{settings.redis_host}:{settings.redis_port}")
    print("Workers    :", settings.worker_count)


if __name__ == "__main__":
    main()