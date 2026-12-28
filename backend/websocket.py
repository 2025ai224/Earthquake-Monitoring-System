import asyncio

import redis.asyncio as aioredis
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config import get_settings

settings = get_settings()

router = APIRouter()

# Every browser that is connected right now
connected_clients = []


async def send_to_all(message):
    """
    Send one message to every connected browser.
    A browser that has gone away is removed from the list.
    """
    for client in list(connected_clients):
        try:
            await client.send_text(message)
        except Exception:
            if client in connected_clients:
                connected_clients.remove(client)


@router.websocket("/ws/earthquakes")
async def earthquake_socket(websocket: WebSocket):
    """
    A browser connects here and then receives every new earthquake message.
    """
    await websocket.accept()
    connected_clients.append(websocket)
    print(f"Browser connected ({len(connected_clients)} connected)")

    try:
        # We only send; this loop keeps the connection open and notices when the browser leaves
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        if websocket in connected_clients:
            connected_clients.remove(websocket)
        print(f"Browser left ({len(connected_clients)} connected)")


async def listen_to_redis():
    """
    Listen to the Redis channel and pass every message to the connected browsers.
    If Redis is not available, wait 5 seconds and try again.
    """
    while True:
        client = aioredis.Redis(host=settings.redis_host, port=settings.redis_port)

        try:
            pubsub = client.pubsub()
            await pubsub.subscribe(settings.redis_channel)
            print(f"Listening to Redis channel {settings.redis_channel}")

            async for message in pubsub.listen():
                if message["type"] == "message":
                    await send_to_all(message["data"].decode())

        except asyncio.CancelledError:
            raise
        except Exception as error:
            print(f"Redis listener stopped ({error}). Trying again in 5 seconds...")
            await asyncio.sleep(5)
        finally:
            await client.aclose()