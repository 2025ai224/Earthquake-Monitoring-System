"""
Reliability tests: one test for each failure we promised to survive.

These tests use the real PostgreSQL (start it first: docker compose up -d postgres).
RabbitMQ and Redis are replaced with small fakes, so they do not need to be running.
Every test row starts with "test_" and is deleted again after each test.
"""

import json

import pika
import psycopg
import pytest
import redis

from config import get_settings
from database.connection import get_connection
from database.repository import save_earthquakes
from messaging import rabbitmq_producer
from realtime import redis_publisher
from staging import batch_manager
from staging.batch_manager import get_batch, mark_done
from workers import worker
from workers.deduplication import find_matches
from workers.transformation import get_magnitude_category, transform_csv, transform_usgs
from workers.validation import validate_earthquakes

settings = get_settings()


class FakeChannel:
    """Stands in for the RabbitMQ channel and remembers what the worker did with the message."""

    def __init__(self):
        self.acked = []
        self.nacked = []

    def basic_ack(self, delivery_tag):
        self.acked.append(delivery_tag)

    def basic_nack(self, delivery_tag, requeue):
        self.nacked.append((delivery_tag, requeue))


class FakeMethod:
    delivery_tag = 1


def make_batch(batch_id, raw_path="data/test_missing_file.json"):
    """Insert a pending batch row (the raw file does not exist unless a test creates it)."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO batches (batch_id, source, raw_path, record_count) VALUES (%s, 'usgs', %s, 0)",
            (batch_id, raw_path),
        )


def make_earthquake(event_id, source="usgs", event_time="2026-12-24T10:00:00Z",
                    latitude=10.0, longitude=20.0, magnitude=4.5):
    return {
        "source": source,
        "source_event_id": event_id,
        "event_time": event_time,
        "latitude": latitude,
        "longitude": longitude,
        "depth_km": 10.0,
        "magnitude": magnitude,
        "magnitude_type": "ml",
        "magnitude_category": get_magnitude_category(magnitude),
        "place": "Test place",
    }


def count_test_earthquakes():
    with get_connection() as conn:
        return conn.execute("SELECT COUNT(*) FROM earthquakes WHERE source_event_id LIKE 'test_%'").fetchone()[0]


@pytest.fixture(autouse=True)
def clean_test_rows(monkeypatch):
    """Remove test rows before and after every test, and skip the real waiting times."""
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)

    def clean():
        with get_connection() as conn:
            conn.execute("DELETE FROM earthquakes WHERE source_event_id LIKE 'test_%'")
            conn.execute("DELETE FROM batches WHERE batch_id LIKE 'test_%'")

    clean()
    yield
    clean()


# Scenario 1: the same data arrives twice -> no duplicate rows
def test_1_same_batch_twice_creates_no_duplicates():
    make_batch("test_batch_1")
    earthquakes = [make_earthquake(f"test_quake_{number}") for number in range(3)]

    first_time = save_earthquakes(earthquakes, "test_batch_1")
    second_time = save_earthquakes(earthquakes, "test_batch_1")

    assert len(first_time) == 3
    assert second_time == []
    assert count_test_earthquakes() == 3


# Scenario 2: RabbitMQ delivers a finished batch again -> skipped, acknowledged
def test_2_finished_batch_delivered_again_is_skipped(monkeypatch):
    make_batch("test_batch_2")
    mark_done("test_batch_2")

    def must_not_run(*arguments):
        raise AssertionError("A finished batch must not be processed again")

    monkeypatch.setattr(worker, "process_batch", must_not_run)

    channel = FakeChannel()
    worker.handle_message(channel, FakeMethod(), None, b"test_batch_2")

    assert channel.acked == [1]
    assert channel.nacked == []


# Scenario 3: the worker fails before saving -> the message is NOT acknowledged
def test_3_failure_before_saving_means_no_acknowledgement():
    make_batch("test_batch_3")

    channel = FakeChannel()
    worker.handle_message(channel, FakeMethod(), None, b"test_batch_3")

    assert channel.acked == []
    assert channel.nacked == [(1, True)]
    assert get_batch("test_batch_3")["status"] == "failed"


# Scenario 4: a batch fails MAX_RETRIES times -> dead-letter queue
def test_4_batch_failing_three_times_goes_to_dead_letter_queue():
    make_batch("test_batch_4")

    channel = FakeChannel()
    for attempt in range(settings.max_retries):
        worker.handle_message(channel, FakeMethod(), None, b"test_batch_4")

    expected = [(1, True)] * (settings.max_retries - 1) + [(1, False)]
    assert channel.nacked == expected
    assert channel.acked == []
    assert get_batch("test_batch_4")["attempts"] == settings.max_retries


# Scenario 5: PostgreSQL is down -> the batch is tried again and NOT counted as failed
def test_5_database_outage_is_not_counted_as_a_failure(monkeypatch):
    make_batch("test_batch_5")

    def database_down(batch_id, worker_name):
        raise psycopg.OperationalError("database is down")

    monkeypatch.setattr(worker, "start_processing", database_down)

    channel = FakeChannel()
    worker.handle_message(channel, FakeMethod(), None, b"test_batch_5")

    assert channel.nacked == [(1, True)]
    assert get_batch("test_batch_5")["status"] == "pending"
    assert get_batch("test_batch_5")["attempts"] == 0


# Scenario 6: RabbitMQ is down -> the batch stays pending, nothing is lost
def test_6_rabbitmq_outage_keeps_batches_pending(monkeypatch):
    make_batch("test_batch_6")

    def rabbitmq_down():
        raise pika.exceptions.AMQPConnectionError("RabbitMQ is down")

    monkeypatch.setattr(rabbitmq_producer, "open_channel", rabbitmq_down)

    with pytest.raises(pika.exceptions.AMQPConnectionError):
        rabbitmq_producer.publish_batches([])

    assert get_batch("test_batch_6")["status"] == "pending"


# Scenario 7: Redis is down -> publishing does not crash (PostgreSQL keeps the data)
def test_7_redis_outage_does_not_stop_the_pipeline(monkeypatch):
    def redis_down(channel, message):
        raise redis.ConnectionError("Redis is down")

    monkeypatch.setattr(redis_publisher.redis_client, "publish", redis_down)

    assert redis_publisher.publish_earthquakes([make_earthquake("test_quake_7")]) == 0


# Scenario 8: bad records are rejected, good records are kept
def test_8_invalid_records_are_rejected_and_valid_ones_kept():
    earthquakes = [
        make_earthquake("test_good"),
        make_earthquake("test_bad_latitude", latitude=200),
        make_earthquake("test_no_magnitude", magnitude=None),
        make_earthquake(None),
    ]

    validated_earthquakes = validate_earthquakes(earthquakes)

    assert [earthquake["source_event_id"] for earthquake in validated_earthquakes] == ["test_good"]


# Scenario 9: API data with blasts and empty fields does not break the transformation
def test_9_blasts_and_missing_fields_in_api_data():
    features = [
        {"id": "test_blast", "properties": {"type": "quarry blast", "mag": 2.0, "time": 1766570000000},
         "geometry": {"coordinates": [20.0, 10.0, 5.0]}},
        {"id": "test_no_magnitude", "properties": {"type": "earthquake", "mag": None, "time": 1766570000000, "place": "A"},
         "geometry": {"coordinates": [20.0, 10.0, 5.0]}},
        {"id": "test_normal", "properties": {"type": "earthquake", "mag": 3.2, "time": 1766570000000, "place": " B "},
         "geometry": {"coordinates": [20.0, 10.0, 5.0]}},
        {"id": "test_no_geometry", "properties": {"type": "earthquake", "mag": 3.0, "time": 1766570000000, "place": "C"}},
    ]

    earthquakes = transform_usgs(features)
    validated_earthquakes = validate_earthquakes(earthquakes)

    assert "test_blast" not in [earthquake["source_event_id"] for earthquake in earthquakes]
    assert [earthquake["source_event_id"] for earthquake in validated_earthquakes] == ["test_normal"]
    assert validated_earthquakes[0]["magnitude_category"] == "Light"
    assert validated_earthquakes[0]["place"] == "B"


# Scenario 10: the same earthquake from two sources is linked, different ones are not
def test_10_cross_source_matching():
    usgs = [make_earthquake("test_usgs_1", source="usgs")]
    emsc_same = make_earthquake("test_emsc_same", source="emsc", event_time="2026-12-24T10:00:20Z",
                                latitude=10.1, longitude=20.1, magnitude=4.7)
    emsc_other_time = make_earthquake("test_emsc_late", source="emsc", event_time="2026-12-24T10:10:00Z")
    emsc_other_place = make_earthquake("test_emsc_far", source="emsc", latitude=40.0, longitude=60.0)
    emsc_other_magnitude = make_earthquake("test_emsc_big", source="emsc", magnitude=6.5)

    # Same earthquake: matched
    assert len(find_matches([emsc_same], usgs)) == 1

    # Too far in time, distance or magnitude: not matched
    assert find_matches([emsc_other_time], usgs) == []
    assert find_matches([emsc_other_place], usgs) == []
    assert find_matches([emsc_other_magnitude], usgs) == []

    # One USGS earthquake is used only once, even if two EMSC records are close
    second_close = make_earthquake("test_emsc_second", source="emsc", event_time="2026-12-24T10:00:30Z")
    assert len(find_matches([emsc_same, second_close], usgs)) == 1


# Bonus: the magnitude categories follow the project definition
@pytest.mark.parametrize("magnitude, category", [
    (2.9, "Minor"), (3.0, "Light"), (4.9, "Moderate"), (5.0, "Strong"),
    (6.5, "Major"), (7.0, "Great"), (None, None),
])
def test_magnitude_categories(magnitude, category):
    assert get_magnitude_category(magnitude) == category


# Scenario 11: PostgreSQL is down during ingestion -> the raw file is kept and the batch still goes to the queue
def test_11_database_outage_does_not_stop_ingestion(monkeypatch, tmp_path):
    def database_down():
        raise psycopg.OperationalError("database is down")

    monkeypatch.setattr(batch_manager, "get_connection", database_down)
    monkeypatch.setattr(batch_manager, "save_raw_file", lambda *arguments: tmp_path / "raw.json")

    batch = batch_manager.create_batch("usgs", b"{}", "json", 0, "test_batch_11")

    assert batch["batch_id"] == "test_batch_11"
    assert batch["raw_path"] == str(tmp_path / "raw.json")


# Scenario 12: the worker adds the row that was missing because of the outage
def test_12_worker_adds_the_missing_row(tmp_path):
    raw_file = tmp_path / "raw.json"
    raw_file.write_text('{"features": []}')
    message = {"batch_id": "test_batch_12", "source": "usgs", "raw_path": str(raw_file), "record_count": 0}

    channel = FakeChannel()
    worker.handle_message(channel, FakeMethod(), None, json.dumps(message).encode())

    assert channel.acked == [1]
    assert get_batch("test_batch_12")["status"] == "done"


# Scenario 13: rows of a CSV file become the same kind of record as the API data
def test_13_csv_rows():
    rows = [
        {"id": "a1", "time": "2026-12-24T10:00:00Z", "latitude": 10, "longitude": 20, "depth": 5,
         "mag": 4.5, "magType": "mb", "place": " Test ", "type": "earthquake"},
        {"id": "a2", "time": "2026-12-24T10:00:00Z", "type": "quarry blast"},
    ]

    earthquakes = transform_csv(rows)

    assert len(earthquakes) == 1
    assert earthquakes[0]["source"] == "csv"
    assert earthquakes[0]["place"] == "Test"
    assert earthquakes[0]["magnitude_category"] == "Moderate"
