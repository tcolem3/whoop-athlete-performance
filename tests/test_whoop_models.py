
from datetime import timezone

import pytest
from pydantic import ValidationError

from app.models.whoop_models import (
    RecoveryRecord,
    CycleRecord,
    SleepRecord,
    WorkoutRecord,
    RECORD_MODELS,
)


def make_base_record():
    return {
        "user_id": 12345,
        "created_at": "2026-12-20T08:00:00-05:00",
        "updated_at": "2026-12-20T09:00:00-05:00",
        "score_state": "SCORED",
        "score": {"example_metric": 75},
    }


def make_activity_record():
    return {
        **make_base_record(),
        "start": "2026-12-20T08:00:00-05:00",
        "end": "2026-12-20T09:00:00-05:00",
        "timezone_offset": "-05:00",
    }


def test_recovery_record():
    record = RecoveryRecord.model_validate({
        **make_base_record(),
        "cycle_id": 100,
        "sleep_id": "sleep-100",
    })

    assert record.cycle_id == 100
    assert record.sleep_id == "sleep-100"


def test_cycle_record():
    record = CycleRecord.model_validate({
        **make_activity_record(),
        "id": 100,
    })

    assert record.id == 100


def test_sleep_record():
    record = SleepRecord.model_validate({
        **make_activity_record(),
        "id": "sleep-100",
        "nap": False,
    })

    assert record.nap is False


def test_workout_record():
    record = WorkoutRecord.model_validate({
        **make_activity_record(),
        "id": "workout-100",
        "sport_id": 1,
        "sport_name": "Running",
    })

    assert record.sport_name == "Running"


def test_timestamps_normalized_to_utc():
    record = CycleRecord.model_validate({
        **make_activity_record(),
        "id": 100,
    })

    assert record.created_at.tzinfo == timezone.utc
    assert record.created_at.hour == 13
    assert record.start.hour == 13
    assert record.end.hour == 14


def test_timezone_required():
    payload = {
        **make_activity_record(),
        "id": 100,
        "created_at": "2026-12-20T08:00:00",
    }

    with pytest.raises(ValidationError):
        CycleRecord.model_validate(payload)


def test_invalid_activity_interval():
    payload = {
        **make_activity_record(),
        "id": 100,
        "end": "2026-12-20T07:00:00-05:00",
    }

    with pytest.raises(ValidationError):
        CycleRecord.model_validate(payload)


def test_unfinished_cycle():
    record = CycleRecord.model_validate({
        **make_activity_record(),
        "id": 100,
        "end": None,
    })

    assert record.end is None


def test_pending_score():
    record = CycleRecord.model_validate({
        **make_activity_record(),
        "id": 100,
        "score_state": "PENDING_SCORE",
        "score": None,
    })

    assert record.score is None


def test_additional_fields_preserved():
    record = CycleRecord.model_validate({
        **make_activity_record(),
        "id": 100,
        "future_metric": 42,
    })

    assert record.model_dump()["future_metric"] == 42


@pytest.mark.parametrize("user_id", ["12345", True, 1.5])
def test_invalid_user_id(user_id):
    payload = {
        **make_activity_record(),
        "id": 100,
        "user_id": user_id,
    }

    with pytest.raises(ValidationError):
        CycleRecord.model_validate(payload)


@pytest.mark.parametrize("identifier", [100, "sleep-100"])
def test_sleep_identifier_formats(identifier):
    record = SleepRecord.model_validate({
        **make_activity_record(),
        "id": identifier,
        "nap": False,
    })

    assert record.id == identifier


def test_missing_required_identifier():
    with pytest.raises(ValidationError):
        CycleRecord.model_validate(make_activity_record())


def test_record_model_registry():
    assert RECORD_MODELS == {
        "recovery": RecoveryRecord,
        "cycles": CycleRecord,
        "sleep": SleepRecord,
        "workouts": WorkoutRecord,
    }
