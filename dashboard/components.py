import json
import threading
import time
from collections import deque

import pandas as pd
import requests
import streamlit as st
from websockets.sync.client import connect

from config import get_settings

settings = get_settings()


def fetch_api(path, parameters=None):
    """
    Read data from the FastAPI server. Returns None if the API is not available.
    """
    try:
        response = requests.get(settings.api_url + path, params=parameters, timeout=settings.request_timeout)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as error:
        print(f"API request {path} failed: {error}")
        return None


def run_demo_job(job):
    """
    Ask the API to start one demo job. Returns the answer, or a message that says what went wrong.
    """
    try:
        response = requests.post(settings.api_url + "/demo/" + job, timeout=60)
        answer = response.json()
    except (requests.RequestException, ValueError):
        return {"error": "The API did not answer. Is the backend container running?"}

    if response.status_code != 200:
        return {"error": answer["detail"]}

    return answer


def listen_forever(live_state):
    """
    Keep a WebSocket connection to the API open and store every new earthquake.
    If the connection is lost, wait 5 seconds and connect again.
    """
    address = settings.api_url.replace("http", "ws", 1) + "/ws/earthquakes"

    while True:
        try:
            with connect(address) as websocket:
                live_state["connected"] = True

                for message in websocket:
                    try:
                        data = json.loads(message)
                    except ValueError:
                        continue

                    # The newest earthquake goes to the front of the list
                    for earthquake in data.get("earthquakes", []):
                        live_state["earthquakes"].appendleft(earthquake)

                    live_state["total_received"] += len(data.get("earthquakes", []))
                    live_state["last_message"] = time.strftime("%H:%M:%S")
        except Exception as error:
            print(f"Live connection lost ({error}). Trying again in 5 seconds...")

        live_state["connected"] = False
        time.sleep(5)


@st.cache_resource
def start_live_listener():
    """
    Start the background listener once. Streamlit re-runs the page often,
    but cache_resource keeps this same listener alive.
    """
    live_state = {
        "connected": False,
        "earthquakes": deque(maxlen=50),
        "total_received": 0,
        "last_message": None,
    }

    thread = threading.Thread(target=listen_forever, args=(live_state,), daemon=True)
    thread.start()

    return live_state


def show_live_feed(live_state):
    """
    Show the connection status and the newest earthquakes received live.
    """
    if live_state["connected"]:
        st.success("Live connection: connected")
    else:
        st.warning("Live connection: not connected (trying again...)")

    st.caption(
        f"Received live since the dashboard started: {live_state['total_received']} | "
        f"Last message: {live_state['last_message'] or 'none yet'}"
    )

    live_earthquakes = list(live_state["earthquakes"])

    if not live_earthquakes:
        st.info("Waiting for new earthquakes...")
        return

    live_df = pd.DataFrame(live_earthquakes)
    columns = ["event_time", "magnitude", "magnitude_category", "place", "source"]
    st.dataframe(live_df[columns], hide_index=True)
