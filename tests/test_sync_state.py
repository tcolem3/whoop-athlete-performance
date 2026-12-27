from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest

from app.database.sync_state import (
    SyncStateRepository,
    utc_datetime,
)


START = datetime(2026, 12, 1, tzinfo=timezone.utc)
END = datetime(2026, 12, 2, tzinfo=timezone.utc)

KEY = "whoop:incremental:default:recovery"


@pytest.fixture
def database():
    return MagicMock()


@pytest.fixture
def collection(database):
    return database.__getitem__.return_value


@pytest.fixture
def repository(database):
    return SyncStateRepository(database)


def test_utc_datetime_conversion():
    value = datetime(
        2026, 12, 1, 8,
        tzinfo=timezone(timedelta(hours=-5)),
    )

    result = utc_datetime(value)

    assert result.hour == 13
    assert result.tzinfo == timezone.utc


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        utc_datetime(datetime(2026, 12, 1))


@pytest.mark.parametrize(
    "document",
    [None, {}, {"_id": KEY}],
)
def test_missing_checkpoint(repository, collection, document):
    collection.find_one.return_value = document

    assert repository.get_checkpoint(
        "incremental", "recovery"
    ) is None


@pytest.mark.parametrize(
    "checkpoint",
    [
        START.replace(tzinfo=None),
        START.astimezone(timezone(timedelta(hours=-5))),
    ],
)
def test_checkpoint_timezone(
    repository, collection, checkpoint
):
    collection.find_one.return_value = {
        "completed_through": checkpoint,
    }

    result = repository.get_checkpoint(
        "incremental", "recovery"
    )

    assert result == START
    assert result.tzinfo == timezone.utc

    collection.find_one.assert_called_once_with(
        {"_id": KEY},
        {"completed_through": 1},
    )


@pytest.mark.parametrize(
    "mode, record_type, scope",
    [
        ("unknown", "recovery", "default"),
        ("incremental", "oauth_tokens", "default"),
        ("incremental", "recovery", ""),
    ],
)
def test_invalid_checkpoint_key(
    repository, database, mode, record_type, scope
):
    with pytest.raises(ValueError):
        repository.get_checkpoint(
            mode, record_type, scope
        )

    database.__getitem__.assert_not_called()


def test_mark_started(repository, collection):
    repository.mark_started(
        "incremental",
        "recovery",
        "default",
        START,
        END,
    )

    args, kwargs = collection.update_one.call_args

    assert args[0] == {"_id": KEY}
    assert kwargs["upsert"] is True

    fields = args[1]["$set"]

    assert fields["status"] == "running"
    assert fields["provider"] == "whoop"
    assert fields["window_start"] == START
    assert fields["window_end"] == END
    assert fields["last_error"] is None

    assert "completed_through" not in fields


def test_mark_success(repository, collection):
    summary = {
        "processed": 5,
        "inserted": 3,
        "matched": 2,
        "modified": 2,
    }

    repository.mark_success(
        "incremental",
        "recovery",
        "default",
        END,
        summary,
    )

    args, kwargs = collection.update_one.call_args

    assert args[0] == {"_id": KEY}
    assert kwargs["upsert"] is True

    update = args[1]

    assert update["$max"]["completed_through"] == END
    assert update["$set"]["status"] == "success"
    assert update["$set"]["last_summary"] == summary
    assert update["$set"]["last_error"] is None


def test_mark_failed(repository, collection):
    repository.mark_failed(
        "incremental",
        "recovery",
        "default",
        "WhoopConnectionError",
    )

    args, kwargs = collection.update_one.call_args

    assert args[0] == {"_id": KEY}
    assert kwargs["upsert"] is True

    update = args[1]

    assert update["$set"]["status"] == "failed"
    assert update["$set"]["last_error"] == (
        "WhoopConnectionError"
    )

    # Failure must not advance the previous checkpoint.
    assert "$max" not in update
    assert "completed_through" not in update["$set"]