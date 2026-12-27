from app.database.sync_lock import SyncLease
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.database.mongodb import get_database
from app.database.repositories import WhoopWriteRepository
from app.database.sync_state import SyncStateRepository
from app.sync.sync_service import SyncService
from app.sync.whoop_exceptions import WhoopResponseError


START = datetime(2026, 12, 1, tzinfo=timezone.utc)
END = START + timedelta(days=1)
NEXT_END = END + timedelta(days=1)


class IsolatedDatabase:
    """Redirect database operations to temporary test collections."""

    def __init__(self, database):
        self.database = database
        self.prefix = f"batch4_test_{uuid4().hex}_"
        self.collections = set()

    def __getitem__(self, name):
        test_name = f"{self.prefix}{name}"
        self.collections.add(test_name)

        return self.database[test_name]

    def cleanup(self):
        for name in self.collections:
            self.database[name].drop()


@pytest.fixture
def database():
    isolated = IsolatedDatabase(get_database())

    try:
        yield isolated

    finally:
        isolated.cleanup()


@pytest.fixture
def service(database):
    return SyncService(
        endpoints=Mock(),
        repository=WhoopWriteRepository(database),
        state=SyncStateRepository(database),
    )


def make_recovery(cycle_id=100, score=85):
    timestamp = START + timedelta(days=cycle_id - 100)

    return {
        "user_id": 12345,
        "cycle_id": cycle_id,
        "sleep_id": f"synthetic-sleep-{cycle_id}",
        "created_at": timestamp.isoformat(),
        "updated_at": (
            timestamp + timedelta(hours=1)
        ).isoformat(),
        "score_state": "SCORED",
        "score": {
            "recovery_score": score,
            "resting_heart_rate": 58,
            "hrv_rmssd_milli": 52.5,
        },
    }


def test_sync_and_replay(service, database):
    collection = database["recovery"]

    service.endpoints.iter_recovery.return_value = iter([
        make_recovery(),
    ])

    first = service.sync_window(
        "recovery",
        START,
        END,
        "incremental",
    )

    assert first["processed"] == 1
    assert first["inserted"] == 1
    assert collection.count_documents({}) == 1

    assert service.state.get_checkpoint(
        "incremental", "recovery"
    ) == END

    # Replay the same record with a revised recovery score.
    revised = make_recovery(score=90)

    revised["updated_at"] = (
        START + timedelta(hours=2)
    ).isoformat()

    service.endpoints.iter_recovery.return_value = iter([
        revised,
    ])

    second = service.sync_window(
        "recovery",
        START,
        END,
        "incremental",
    )

    assert second["processed"] == 1
    assert second["inserted"] == 0
    assert second["matched"] == 1
    assert collection.count_documents({}) == 1

    stored = collection.find_one({"_id": "12345:100"})

    assert stored["score"]["recovery_score"] == 90

    # Reconciliation state must remain independent.
    assert service.state.get_checkpoint(
        "reconciliation", "recovery"
    ) is None


def test_partial_failure_and_retry(service, database):
    collection = database["recovery"]

    service.endpoints.iter_recovery.return_value = iter([
        make_recovery(),
    ])

    service.sync_window(
        "recovery",
        START,
        END,
        "incremental",
    )

    def interrupted_records():
        yield make_recovery(cycle_id=101)
        raise WhoopResponseError("Synthetic pagination failure")

    service.endpoints.iter_recovery.return_value = (
        interrupted_records()
    )

    with pytest.raises(WhoopResponseError):
        service.sync_window(
            "recovery",
            END,
            NEXT_END,
            "incremental",
        )

    # Successfully written data remains available.
    assert collection.count_documents({}) == 2

    # The failed window must not advance the checkpoint.
    assert service.state.get_checkpoint(
        "incremental", "recovery"
    ) == END

    state = database["sync_state"].find_one({
        "_id": "whoop:incremental:default:recovery",
    })

    assert state["status"] == "failed"
    assert state["last_error"] == "WhoopResponseError"

    # Retry the interrupted window.
    service.endpoints.iter_recovery.return_value = iter([
        make_recovery(cycle_id=101),
    ])

    result = service.sync_window(
        "recovery",
        END,
        NEXT_END,
        "incremental",
    )

    assert result["inserted"] == 0
    assert result["matched"] == 1
    assert collection.count_documents({}) == 2

    assert service.state.get_checkpoint(
        "incremental", "recovery"
    ) == NEXT_END

    state = database["sync_state"].find_one({
        "_id": "whoop:incremental:default:recovery",
    })

    assert state["status"] == "success"
    assert state["last_error"] is None

def test_stale_record_cannot_overwrite_newer_record(
    service, database
):
    newer = make_recovery(score=90)

    newer["updated_at"] = (
        START + timedelta(hours=3)
    ).isoformat()

    older = make_recovery(score=60)

    service.endpoints.iter_recovery.return_value = iter([
        newer,
    ])

    service.sync_window(
        "recovery",
        START,
        END,
        "incremental",
    )

    service.endpoints.iter_recovery.return_value = iter([
        older,
    ])

    result = service.sync_window(
        "recovery",
        START,
        END,
        "incremental",
    )

    collection = database["recovery"]
    stored = collection.find_one({"_id": "12345:100"})

    assert collection.count_documents({}) == 1
    assert stored["score"]["recovery_score"] == 90

    assert result["inserted"] == 0
    assert result["matched"] == 1
    assert result["modified"] == 0


def test_distributed_lock_contention(database):
    first = SyncLease(database)
    second = SyncLease(database)

    assert first.acquire() is True
    assert second.acquire() is False

    assert first.release() is True
    assert second.acquire() is True

    assert second.release() is True


def test_expired_lock_ownership(database):
    first = SyncLease(database)
    second = SyncLease(database)

    assert first.acquire() is True

    # Simulate an expired lease.
    database["sync_locks"].update_one(
        {"_id": "whoop_sync"},
        {
            "$set": {
                "expires_at": datetime(
                    2000, 1, 1,
                    tzinfo=timezone.utc,
                )
            }
        },
    )

    assert second.acquire() is True

    # The earlier owner cannot delete the newer owner's lease.
    assert first.release() is False

    stored = database["sync_locks"].find_one({
        "_id": "whoop_sync",
    })

    assert stored["owner"] == second.owner

    assert second.release() is True