import numpy as np
import pandas as pd

from config import get_settings

settings = get_settings()


def calculate_distance_km(latitude, longitude, other_latitudes, other_longitudes):
    """
    Distance in km between one point and many points (haversine formula).
    """
    earth_radius_km = 6371

    latitude = np.radians(latitude)
    longitude = np.radians(longitude)
    other_latitudes = np.radians(other_latitudes)
    other_longitudes = np.radians(other_longitudes)

    latitude_gap = other_latitudes - latitude
    longitude_gap = other_longitudes - longitude

    a = np.sin(latitude_gap / 2) ** 2 + np.cos(latitude) * np.cos(other_latitudes) * np.sin(longitude_gap / 2) ** 2

    return 2 * earth_radius_km * np.arcsin(np.sqrt(a))


def find_matches(earthquakes, other_earthquakes):
    """
    Find the same earthquake reported by two different sources.

    Two records match when ALL three are close enough:
    - time (MATCH_SECONDS), distance (MATCH_KM) and magnitude (MATCH_MAGNITUDE).
    Each earthquake gets at most one match (the closest in time), and each
    other earthquake is used only once. Returns a list of (earthquake, other) pairs.
    """

    if not earthquakes or not other_earthquakes:
        return []

    others_df = pd.DataFrame(other_earthquakes)
    other_times = pd.to_datetime(others_df["event_time"], utc=True)
    other_latitudes = others_df["latitude"].to_numpy(dtype=float)
    other_longitudes = others_df["longitude"].to_numpy(dtype=float)
    other_magnitudes = others_df["magnitude"].to_numpy(dtype=float)

    # True when an other earthquake is already matched
    already_used = np.zeros(len(other_earthquakes), dtype=bool)

    matches = []

    for earthquake in earthquakes:

        # Compare this earthquake with ALL other earthquakes at once (NumPy)
        time_gap = (other_times - pd.to_datetime(earthquake["event_time"], utc=True)).abs().dt.total_seconds().to_numpy()
        distance_gap = calculate_distance_km(earthquake["latitude"], earthquake["longitude"], other_latitudes, other_longitudes)
        magnitude_gap = np.abs(other_magnitudes - earthquake["magnitude"])

        close_enough = (
            (time_gap <= settings.match_seconds)
            & (distance_gap <= settings.match_km)
            & (magnitude_gap <= settings.match_magnitude)
            & ~already_used
        )

        if close_enough.any():
            # Of the matching candidates, take the one closest in time
            candidates = np.where(close_enough)[0]
            best = candidates[np.argmin(time_gap[candidates])]

            already_used[best] = True
            matches.append((earthquake, other_earthquakes[best]))

    return matches