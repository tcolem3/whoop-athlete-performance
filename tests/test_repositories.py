
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest
from pymongo import DESCENDING

from app.database.repositories import (
    ALLOWED_COLLECTIONS,
    MAX_QUERY_LIMIT,
    WhoopReadRepository,
    WhoopWriteRepository,
    validate_collection,
)


def make_recovery():
    return {
        "user_id": 12345,
        "cycle_id": 100,
        "sleep_id": "sleep-100",
        "created_at": "2026-12-20T08:00:00Z",
        "updated_at": "2026-12-20T09:00:00Z",
        "score_state": "SCORED",
        "score": {"recovery_score": 85},
    }


@pytest.fixture
def database():
    return MagicMock()


@pytest.fixture
def collection(database):
    return database.__getitem__.return_value


def make_update_result(
    inserted=False,
    matched=0,
    modified=0,
):
    result = MagicMock()
    result.upserted_id = "12345:100" if inserted else None
    result.matched_count = matched
    result.modified_count = modified

    return result


@pytest.mark.parametrize(
    "record_type",
    sorted(ALLOWED_COLLECTIONS),
)
def test_allowed_collections(record_type):
    assert validate_collection(record_type) == record_type


@pytest.mark.parametrize(
    "record_type",
    ["oauth_tokens", "sync_state", "clocktower", "unknown"],
)
def test_disallowed_collections(record_type):
    with pytest.raises(ValueError):
        validate_collection(record_type)


def test_write_repository_uses_sync_connection():
    with patch(
        "app.database.repositories.get_database"
    ) as mock_get_database:
        repository = WhoopWriteRepository()

        assert repository.database is mock_get_database.return_value
        mock_get_database.assert_called_once()


def test_read_repository_uses_mcp_connection():
    with patch(
        "app.database.repositories.get_mcp_database"
    ) as mock_get_database:
        repository = WhoopReadRepository()

        assert repository.database is mock_get_database.return_value
        mock_get_database.assert_called_once()


def test_upsert_record(database, collection):
    repository = WhoopWriteRepository(database)

    collection.update_one.return_value = make_update_result(
        inserted=True
    )

    result = repository.upsert_record(
        "recovery",
        make_recovery(),
    )

    args, kwargs = collection.update_one.call_args

    assert args[0] == {"_id": "12345:100"}
    assert kwargs["upsert"] is True

    pipeline = args[1]

    condition, replacement, fallback = (
        pipeline[0]["$replaceWith"]["$cond"]
    )

    incoming = replacement["$mergeObjects"][1]["$literal"]

    assert incoming["_id"] == "12345:100"
    assert incoming["whoop_id"] == 100
    assert fallback == "$$ROOT"

    assert condition["$or"][1]["$lte"] == [
        "$updated_at",
        {"$literal": incoming["updated_at"]},
    ]

    assert result.upserted_id == "12345:100"


def test_upsert_multiple_records(database, collection):
    repository = WhoopWriteRepository(database)

    collection.update_one.side_effect = [
        make_update_result(inserted=True),
        make_update_result(matched=1, modified=1),
        make_update_result(matched=1, modified=0),
    ]

    result = repository.upsert_records(
        "recovery",
        [make_recovery() for _ in range(3)],
    )

    assert result == {
        "processed": 3,
        "inserted": 1,
        "matched": 2,
        "modified": 1,
    }


def test_empty_upsert(database, collection):
    repository = WhoopWriteRepository(database)

    result = repository.upsert_records("recovery", [])

    assert result == {
        "processed": 0,
        "inserted": 0,
        "matched": 0,
        "modified": 0,
    }

    collection.update_one.assert_not_called()


def test_upsert_accepts_generator(database, collection):
    repository = WhoopWriteRepository(database)

    collection.update_one.return_value = make_update_result(
        inserted=True
    )

    records = (make_recovery() for _ in range(2))
    result = repository.upsert_records("recovery", records)

    assert result["processed"] == 2


def test_get_record(database, collection):
    repository = WhoopReadRepository(database)

    repository.get_record("recovery", 12345, 100)

    collection.find_one.assert_called_once_with(
        {"_id": "12345:100"},
        {"raw": 0},
    )


def test_get_missing_record(database, collection):
    repository = WhoopReadRepository(database)
    collection.find_one.return_value = None

    assert repository.get_record(
        "recovery", 12345, 100
    ) is None


def test_get_latest(database, collection):
    repository = WhoopReadRepository(database)

    repository.get_latest("recovery", 12345)

    collection.find_one.assert_called_once_with(
        {"user_id": 12345},
        {"raw": 0},
        sort=[
            ("created_at", DESCENDING),
            ("_id", DESCENDING),
        ],
    )


def test_get_records(database, collection):
    repository = WhoopReadRepository(database)

    cursor = collection.find.return_value
    sorted_cursor = cursor.sort.return_value
    sorted_cursor.limit.return_value = [{"user_id": 12345}]

    result = repository.get_records(
        "recovery",
        12345,
        limit=25,
    )

    collection.find.assert_called_once_with(
        {"user_id": 12345},
        {"raw": 0},
    )

    cursor.sort.assert_called_once_with([
        ("created_at", DESCENDING),
        ("_id", DESCENDING),
    ])

    sorted_cursor.limit.assert_called_once_with(25)

    assert result == [{"user_id": 12345}]


def test_get_records_date_range(database, collection):
    repository = WhoopReadRepository(database)

    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    end = datetime(2026, 12, 31, tzinfo=timezone.utc)

    repository.get_records(
        "recovery",
        12345,
        start=start,
        end=end,
    )

    collection.find.assert_called_once_with(
        {
            "user_id": 12345,
            "created_at": {
                "$gte": start,
                "$lt": end,
            },
        },
        {"raw": 0},
    )


@pytest.mark.parametrize("limit", [0, -1, MAX_QUERY_LIMIT + 1])
def test_invalid_query_limit(database, limit):
    repository = WhoopReadRepository(database)

    with pytest.raises(ValueError):
        repository.get_records(
            "recovery",
            12345,
            limit=limit,
        )


def test_invalid_date_range(database):
    repository = WhoopReadRepository(database)
    date = datetime.now(timezone.utc)

    with pytest.raises(ValueError):
        repository.get_records(
            "recovery",
            12345,
            start=date,
            end=date,
        )


def test_timezone_required(database):
    repository = WhoopReadRepository(database)

    with pytest.raises(ValueError):
        repository.get_records(
            "recovery",
            12345,
            start=datetime(2026, 12, 1),
        )


def test_read_repository_rejects_tokens(database):
    repository = WhoopReadRepository(database)

    with pytest.raises(ValueError):
        repository.get_latest("oauth_tokens", 12345)

    database.__getitem__.assert_not_called()


def test_write_repository_rejects_tokens(database):
    repository = WhoopWriteRepository(database)

    with pytest.raises(ValueError):
        repository.upsert_record("oauth_tokens", {})

    database.__getitem__.assert_not_called()


def test_read_repository_has_no_write_methods(database):
    repository = WhoopReadRepository(database)

    assert not hasattr(repository, "upsert_record")
    assert not hasattr(repository, "upsert_records")
    assert not hasattr(repository, "delete_record")
