from config import get_settings


def main():
    s = get_settings()

    # make sure the data folders exist
    for name in ("usgs", "emsc", "csv"):
        (s.raw_dir / name).mkdir(parents=True, exist_ok=True)
    s.inbox_dir.mkdir(parents=True, exist_ok=True)

    print("Earthquake Monitoring System - configuration OK")
    print("USGS url   :", s.usgs_url)
    print("EMSC url   :", s.emsc_url)
    print("Raw folder :", s.raw_dir)
    print("Database   :", f"{s.postgres_host}:{s.postgres_port}/{s.postgres_db}")
    print("RabbitMQ   :", f"{s.rabbitmq_host}:{s.rabbitmq_port}, queue = {s.rabbitmq_queue}")
    print("Redis      :", f"{s.redis_host}:{s.redis_port}")
    print("Workers    :", s.worker_count)


if __name__ == "__main__":
    main()