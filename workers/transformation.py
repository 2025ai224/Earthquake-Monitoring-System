import pandas as pd


def convert_time(value, unit=None):
    """
    Convert a time value to one UTC text format, e.g. 2026-12-19T19:22:16Z.
    USGS sends milliseconds (unit="ms"), EMSC sends text (no unit).
    """
    if value is None:
        return None

    if unit:
        result = pd.to_datetime(value, unit=unit, utc=True, errors="coerce")
    else:
        result = pd.to_datetime(value, utc=True, format="ISO8601", errors="coerce")

    if pd.isna(result):
        return None

    return result.strftime("%Y-%m-%dT%H:%M:%SZ")


def get_magnitude_category(magnitude):
    """
    Project-defined magnitude category:
    Minor (below 3), Light (3-3.9), Moderate (4-4.9), Strong (5-5.9),
    Major (6-6.9), Great (7 and above). No magnitude gives no category (None).
    """
    if magnitude is None:
        return None
    if magnitude < 3:
        return "Minor"
    if magnitude < 4:
        return "Light"
    if magnitude < 5:
        return "Moderate"
    if magnitude < 6:
        return "Strong"
    if magnitude < 7:
        return "Major"
    return "Great"


def clean_earthquakes(earthquakes):
    """
    Clean the flat earthquake records with Pandas.
    """

    if not earthquakes:
        return []

    earthquakes_df = pd.DataFrame(earthquakes)

    # Remove repeated earthquakes and extra spaces in the place name
    earthquakes_df = earthquakes_df.drop_duplicates(subset=["source", "source_event_id"])
    earthquakes_df["place"] = earthquakes_df["place"].str.strip()

    # Oldest earthquake first (source_event_id breaks ties, so every run gives the same order)
    earthquakes_df = earthquakes_df.sort_values(["event_time", "source_event_id"])

    # Pandas uses NaN for empty values; Pydantic expects None
    earthquakes_df = earthquakes_df.astype(object).where(earthquakes_df.notna(), None)

    return earthquakes_df.to_dict("records")


def transform_usgs(features):
    """
    Convert USGS GeoJSON features into simple, clean records.
    """

    transformed_earthquakes = []

    # Process one earthquake at a time
    for feature in features:

        # Get the nested information
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates") or [None, None, None]

        # USGS also lists quarry blasts and explosions; keep only earthquakes
        if properties.get("type") != "earthquake":
            continue

        # Create a flat record for this earthquake
        earthquake_record = {
            "source": "usgs",
            "source_event_id": feature.get("id"),
            "event_time": convert_time(properties.get("time"), unit="ms"),
            "latitude": coordinates[1],
            "longitude": coordinates[0],
            "depth_km": coordinates[2],
            "magnitude": properties.get("mag"),
            "magnitude_type": properties.get("magType"),
            "magnitude_category": get_magnitude_category(properties.get("mag")),
            "place": properties.get("place")
        }

        transformed_earthquakes.append(earthquake_record)

    return clean_earthquakes(transformed_earthquakes)


def transform_emsc(features):
    """
    Convert EMSC GeoJSON features into simple, clean records.
    """

    transformed_earthquakes = []

    # Process one earthquake at a time
    for feature in features:

        # Get the nested information
        properties = feature.get("properties") or {}

        # Create a flat record for this earthquake
        # (EMSC depth inside "geometry" is negative, so we use properties["depth"])
        earthquake_record = {
            "source": "emsc",
            "source_event_id": properties.get("unid") or feature.get("id"),
            "event_time": convert_time(properties.get("time")),
            "latitude": properties.get("lat"),
            "longitude": properties.get("lon"),
            "depth_km": properties.get("depth"),
            "magnitude": properties.get("mag"),
            "magnitude_type": properties.get("magtype"),
            "magnitude_category": get_magnitude_category(properties.get("mag")),
            "place": properties.get("flynn_region")
        }

        transformed_earthquakes.append(earthquake_record)

    return clean_earthquakes(transformed_earthquakes)




def transform_csv(rows):
    """
    Convert rows of a USGS-style CSV file (one dictionary per row) into simple, clean records.
    """

    transformed_earthquakes = []

    # Process one row at a time
    for row in rows:

        # The CSV can also list quarry blasts and explosions; keep only earthquakes
        # (if the file has no "type" column, every row is kept)
        if row.get("type") not in (None, "earthquake"):
            continue

        # The id can be read as a number, but we store it as text
        event_id = row.get("id")

        # Create a flat record for this earthquake
        earthquake_record = {
            "source": "csv",
            "source_event_id": str(event_id) if event_id is not None else None,
            "event_time": convert_time(row.get("time")),
            "latitude": row.get("latitude"),
            "longitude": row.get("longitude"),
            "depth_km": row.get("depth"),
            "magnitude": row.get("mag"),
            "magnitude_type": row.get("magType"),
            "magnitude_category": get_magnitude_category(row.get("mag")),
            "place": row.get("place")
        }

        transformed_earthquakes.append(earthquake_record)

    return clean_earthquakes(transformed_earthquakes)