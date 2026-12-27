
from unittest.mock import MagicMock, patch

import pytest
from pymongo import ASCENDING, DESCENDING

from app.database.indexes import ensure_indexes
from app.database.repositories import ALLOWED_COLLECTIONS


@pytest.fixture
def database():
    db = MagicMock()

    collections = {
        name: MagicMock()
        for name in ALLOWED_COLLECTIONS
    }

    db.__getitem__.side_effect = collections.__getitem__

    for collection in collections.values():
        collection.create_index.side_effect = (
            lambda keys, **kwargs: kwargs["name"]
        )

    return db, collections


def test_all_collections_indexed(database):
    db, collections = database
    results = ensure_indexes(db)

    assert set(results) == ALLOWED_COLLECTIONS

    for name in collections:
        assert collections[name].create_index.called


def test_recovery_index_count(database):
    db, collections = database
    results = ensure_indexes(db)

    assert len(results["recovery"]) == 3
    assert collections["recovery"].create_index.call_count == 3


@pytest.mark.parametrize(
    "record_type",
    ["cycles", "sleep", "workouts"],
)
def test_activity_index_count(database, record_type):
    db, collections = database
    results = ensure_indexes(db)

    assert len(results[record_type]) == 4
    assert collections[record_type].create_index.call_count == 4


def test_created_at_index(database):
    db, collections = database
    ensure_indexes(db)

    collections["recovery"].create_index.assert_any_call(
        [
            ("user_id", ASCENDING),
            ("created_at", DESCENDING),
            ("_id", DESCENDING),
        ],
        name="user_created_at_idx",
    )


def test_updated_at_index(database):
    db, collections = database
    ensure_indexes(db)

    collections["recovery"].create_index.assert_any_call(
        [
            ("user_id", ASCENDING),
            ("updated_at", DESCENDING),
        ],
        name="user_updated_at_idx",
    )


def test_unique_whoop_identifier_index(database):
    db, collections = database
    ensure_indexes(db)

    collections["recovery"].create_index.assert_any_call(
        [
            ("user_id", ASCENDING),
            ("whoop_id", ASCENDING),
        ],
        name="user_whoop_id_idx",
        unique=True,
    )


def test_activity_start_index(database):
    db, collections = database
    ensure_indexes(db)

    collections["workouts"].create_index.assert_any_call(
        [
            ("user_id", ASCENDING),
            ("start", DESCENDING),
        ],
        name="user_activity_start_idx",
    )


def test_recovery_has_no_activity_start_index(database):
    db, collections = database
    results = ensure_indexes(db)

    assert "user_activity_start_idx" not in results["recovery"]


def test_index_creation_uses_sync_connection(database):
    db, _ = database

    with patch(
        "app.database.indexes.get_database",
        return_value=db,
    ) as mock_get_database:
        ensure_indexes()

        mock_get_database.assert_called_once()


def test_sensitive_collections_not_indexed(database):
    db, _ = database
    ensure_indexes(db)

    accessed = {
        call.args[0]
        for call in db.__getitem__.call_args_list
    }

    assert "oauth_tokens" not in accessed
    assert "sync_state" not in accessed
    assert accessed == ALLOWED_COLLECTIONS
