import time

import requests

from config import get_settings

headers = {"User-Agent": "earthquake-monitoring-student-project/1.0"}


def fetch_raw(url, parameters=None):
    """
    Download a URL and return the response exactly as received (bytes).
    Temporary problems are retried, maximum 3 attempts.
    """

    timeout = get_settings().request_timeout

    # Try the request maximum 3 times
    for attempt in range(3):

        try:
            response = requests.get(
                url,
                headers=headers,
                params=parameters,
                timeout=timeout
            )

        except (requests.Timeout, requests.ConnectionError):

            # The server did not answer: retry, or stop after the last attempt
            if attempt < 2:
                print("No answer from the server. Retrying...")
                time.sleep(2)
                continue

            raise

        # Retry temporary server errors
        if response.status_code in [500, 502, 503, 504]:

            if attempt < 2:
                print("Server error. Retrying...")
                time.sleep(2)
                continue

        # Raise error if request failed (for example 404 or 429)
        response.raise_for_status()
        break

    # Check that the answer is valid JSON (an empty or broken answer raises an error)
    response.json()

    return response.content