from unittest.mock import MagicMock, Mock

import pytest

from pymongo.errors import DuplicateKeyError

from app.database.sync_lock import (
    SyncLease,
    COLLECTION_NAME,
)


@pytest.mark.parametrize("duration", [0, -1])
def test_invalid_lease_duration(duration):
    with pytest.raises(ValueError):
        SyncLease(
            database=MagicMock(),
            lease_seconds=duration,
        )


def test_duplicate_key_means_lock_occupied():
    database = MagicMock()
    collection = database[COLLECTION_NAME]

    collection.find_one_and_update.side_effect = (
        DuplicateKeyError("Synthetic lock contention")
    )

    lease = SyncLease(database)

    assert lease.acquire() is False
    assert lease.acquired is False

    collection.delete_one.assert_not_called()


def test_context_manager_releases_on_failure(monkeypatch):
    lease = SyncLease(MagicMock())

    acquire = Mock(return_value=True)
    release = Mock(return_value=True)

    monkeypatch.setattr(lease, "acquire", acquire)
    monkeypatch.setattr(lease, "release", release)

    with pytest.raises(RuntimeError, match="Synthetic failure"):
        with lease:
            raise RuntimeError("Synthetic failure")

    acquire.assert_called_once()
    release.assert_called_once()