import json

import redis

from config import get_settings

settings = get_settings()

# The connection is opened when the first message is sent
redis_client = redis.Redis(
    host=settings.redis_host,
    port=settings.redis_port,
    socket_connect_timeout=2,
    socket_timeout=2,
)


def publish_earthquakes(earthquakes):
    """
    Send new earthquakes to the Redis channel, so the live dashboard can show them.
    Redis Pub/Sub keeps nothing: only the programs listening right now get the message.
    PostgreSQL is the permanent store, so if Redis is down we only print a message
    and carry on (no data is lost).
    """

    if not earthquakes:
        return 0

    try:
        message = json.dumps({"count": len(earthquakes), "earthquakes": earthquakes})
        listeners = redis_client.publish(settings.redis_channel, message)
        print(f"Published {len(earthquakes)} new earthquakes to Redis ({listeners} listening)")
        return len(earthquakes)
    except redis.RedisError as error:
        print(f"Redis publish failed (the data is safe in PostgreSQL): {error}")
        return 0