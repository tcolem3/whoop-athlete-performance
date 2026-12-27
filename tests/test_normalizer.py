
from copy import deepcopy
from datetime import datetime, timezone

import pytest

from app.sync.normalizer import (
    normalize_record,
    SCHEMA_VERSION,
)
from app.sync.whoop_exceptions import WhoopResponseError


def make_recovery():
    return {
        "user_id": 12345,
        "cycle_id": 100,
        "sleep_id": "sleep-100",
        "created_at": "2026-12-20T08:00:00Z",
        "updated_at": "2026-12-20T09:00:00Z",
        "score_state": "SCORED",
        "score": {
            "recovery_score": 85,
            "resting_heart_rate": 58,
            "hrv_rmssd_milli": 52.5,
        },
    }


def make_activity(record_type):
    payload = {
        "user_id": 12345,
        "id": 100,
        "created_at": "2026-12-20T08:00:00Z",
        "updated_at": "2026-12-20T09:00:00Z",
        "start": "2026-12-20T07:00:00Z",
        "end": "2026-12-20T08:00:00Z",
        "timezone_offset": "+00:00",
        "score_state": "SCORED",
        "score": {},
    }

    if record_type == "sleep":
        payload["id"] = "sleep-100"
        payload["nap"] = False

    if record_type == "workouts":
        payload["id"] = "workout-100"
        payload["sport_name"] = "Running"

    return payload


def test_normalize_recovery():
    payload = make_recovery()
    document = normalize_record("recovery", payload)

    assert document["_id"] == "12345:100"
    assert document["whoop_id"] == 100
    assert document["user_id"] == 12345
    assert document["record_type"] == "recovery"
    assert document["score"]["recovery_score"] == 85
    assert document["start"] is None
    assert document["end"] is None


@pytest.mark.parametrize(
    "record_type,identifier",
    [
        ("cycles", 100),
        ("sleep", "sleep-100"),
        ("workouts", "workout-100"),
    ],
)
def test_normalize_activity(record_type, identifier):
    document = normalize_record(
        record_type,
        make_activity(record_type),
    )

    assert document["_id"] == f"12345:{identifier}"
    assert document["whoop_id"] == identifier
    assert document["record_type"] == record_type
    assert isinstance(document["start"], datetime)
    assert isinstance(document["end"], datetime)


def test_raw_payload_preserved():
    payload = make_recovery()
    document = normalize_record("recovery", payload)

    assert document["raw"] == payload
    assert document["raw"] is not payload


def test_original_payload_not_modified():
    payload = make_recovery()
    original = deepcopy(payload)

    normalize_record("recovery", payload)

    assert payload == original


def test_raw_payload_independent():
    payload = make_recovery()
    document = normalize_record("recovery", payload)

    payload["score"]["recovery_score"] = 10

    assert document["raw"]["score"]["recovery_score"] == 85


def test_normalized_timestamps():
    document = normalize_record("recovery", make_recovery())

    assert isinstance(document["created_at"], datetime)
    assert isinstance(document["updated_at"], datetime)
    assert document["created_at"].tzinfo == timezone.utc


def test_sync_metadata():
    before = datetime.now(timezone.utc)
    document = normalize_record("recovery", make_recovery())
    after = datetime.now(timezone.utc)

    assert document["schema_version"] == SCHEMA_VERSION
    assert before <= document["synced_at"] <= after


def test_unsupported_record_type():
    with pytest.raises(ValueError):
        normalize_record("unknown", {})


def test_invalid_record():
    with pytest.raises(WhoopResponseError):
        normalize_record("recovery", {})


def test_additional_metrics_preserved():
    payload = make_recovery()
    payload["future_metric"] = {"value": 42}

    document = normalize_record("recovery", payload)

    assert document["data"]["future_metric"] == {"value": 42}
    assert document["raw"]["future_metric"] == {"value": 42}


def test_composite_identifier_is_user_specific():
    first = make_recovery()
    second = make_recovery()
    second["user_id"] = 54321

    first_document = normalize_record("recovery", first)
    second_document = normalize_record("recovery", second)

    assert first_document["_id"] != second_document["_id"]
