from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.sync.sync_service import (
    RECORD_TYPES,
    SyncService,
    empty_summary,
    iter_windows,
    run_sync_plan,
)
from app.sync.whoop_auth import WhoopTokenError
from app.sync.whoop_exceptions import (
    WhoopAuthenticationError,
    WhoopRateLimitError,
    WhoopResponseError,
)


START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = START + timedelta(days=70)

SUMMARY = {
    "processed": 2,
    "inserted": 1,
    "matched": 1,
    "modified": 1,
}


@pytest.fixture
def service():
    endpoints = Mock()
    repository = Mock()
    state = Mock()

    repository.upsert_records.return_value = SUMMARY.copy()

    return SyncService(
        endpoints=endpoints,
        repository=repository,
        state=state,
    )


def test_empty_summary():
    assert empty_summary() == {
        "processed": 0,
        "inserted": 0,
        "matched": 0,
        "modified": 0,
    }


def test_iter_windows():
    windows = list(iter_windows(START, END, 30))

    assert windows == [
        (START, START + timedelta(days=30)),
        (
            START + timedelta(days=30),
            START + timedelta(days=60),
        ),
        (START + timedelta(days=60), END),
    ]


def test_empty_date_range():
    assert list(iter_windows(START, START)) == []


@pytest.mark.parametrize(
    "start, end, days",
    [
        (END, START, 30),
        (START, END, 0),
        (START.replace(tzinfo=None), END, 30),
    ],
)
def test_invalid_windows(start, end, days):
    with pytest.raises(ValueError):
        list(iter_windows(start, end, days))


@pytest.mark.parametrize(
    "record_type, method",
    [
        ("recovery", "iter_recovery"),
        ("cycles", "iter_cycles"),
        ("sleep", "iter_sleep"),
        ("workouts", "iter_workouts"),
    ],
)
def test_sync_window_success(service, record_type, method):
    records = iter([{"id": 1}, {"id": 2}])

    endpoint = getattr(service.endpoints, method)
    endpoint.return_value = records

    result = service.sync_window(
        record_type,
        START,
        END,
        "incremental",
    )

    assert result == SUMMARY

    endpoint.assert_called_once_with(START, END)

    service.repository.upsert_records.assert_called_once_with(
        record_type,
        records,
    )

    service.state.mark_started.assert_called_once_with(
        "incremental",
        record_type,
        "default",
        START,
        END,
    )

    service.state.mark_success.assert_called_once_with(
        "incremental",
        record_type,
        "default",
        END,
        SUMMARY,
    )

    service.state.mark_failed.assert_not_called()


def test_failure_during_streaming(service):
    def records():
        yield {"id": 1}
        raise WhoopResponseError("Synthetic failure")

    service.endpoints.iter_recovery.return_value = records()

    service.repository.upsert_records.side_effect = (
        lambda record_type, rows: list(rows)
    )

    with pytest.raises(WhoopResponseError):
        service.sync_window(
            "recovery", START, END, "incremental"
        )

    service.state.mark_success.assert_not_called()

    service.state.mark_failed.assert_called_once_with(
        "incremental",
        "recovery",
        "default",
        "WhoopResponseError",
    )


def test_checkpoint_persistence_failure(service):
    service.state.mark_success.side_effect = RuntimeError(
        "Synthetic database failure"
    )

    with pytest.raises(RuntimeError):
        service.sync_window(
            "recovery", START, END, "incremental"
        )

    service.state.mark_failed.assert_called_once_with(
        "incremental",
        "recovery",
        "default",
        "RuntimeError",
    )


def test_failure_tracking_preserves_original_error(service):
    original = WhoopResponseError("Synthetic API failure")

    service.repository.upsert_records.side_effect = original
    service.state.mark_failed.side_effect = RuntimeError(
        "Synthetic checkpoint failure"
    )

    with pytest.raises(WhoopResponseError) as error:
        service.sync_window(
            "recovery", START, END, "incremental"
        )

    assert error.value is original


def test_invalid_sync_window(service):
    with pytest.raises(ValueError):
        service.sync_window(
            "recovery", END, START, "incremental"
        )

    service.state.mark_started.assert_not_called()


def test_successful_sync_plan():
    service = Mock()
    service.sync_window.return_value = SUMMARY.copy()

    report = run_sync_plan(
        service,
        "incremental",
        lambda record_type: iter_windows(START, END, 30),
    )

    assert report["ok"] is True
    assert service.sync_window.call_count == 12

    for record_type in RECORD_TYPES:
        result = report["collections"][record_type]

        assert result["status"] == "success"
        assert result["windows_completed"] == 3

        assert result["summary"] == {
            "processed": 6,
            "inserted": 3,
            "matched": 3,
            "modified": 3,
        }


def test_partial_failure_continues_other_collections():
    service = Mock()

    def synchronize(record_type, *args):
        if record_type == "sleep":
            raise WhoopResponseError("Synthetic sleep error")

        return SUMMARY.copy()

    service.sync_window.side_effect = synchronize

    report = run_sync_plan(
        service,
        "incremental",
        lambda record_type: [(START, END)],
    )

    assert report["ok"] is False

    assert report["collections"]["sleep"]["status"] == "failed"
    assert report["collections"]["sleep"]["error"] == (
        "WhoopResponseError"
    )

    assert report["collections"]["workouts"]["status"] == (
        "success"
    )

    assert service.sync_window.call_count == 4


@pytest.mark.parametrize(
    "error",
    [
        WhoopAuthenticationError("Synthetic auth error"),
        WhoopRateLimitError("Synthetic rate limit"),
        WhoopTokenError("Synthetic token error"),
    ],
)
def test_global_api_failure_defers_remaining_collections(error):
    service = Mock()
    service.sync_window.side_effect = error

    report = run_sync_plan(
        service,
        "incremental",
        lambda record_type: [(START, END)],
    )

    assert report["ok"] is False
    assert service.sync_window.call_count == 1

    assert report["collections"]["recovery"]["status"] == (
        "failed"
    )

    for record_type in RECORD_TYPES[1:]:
        assert report["collections"][record_type]["status"] == (
            "deferred"
        )


def test_skip_completed_collection():
    service = Mock()
    service.sync_window.return_value = SUMMARY.copy()

    def windows_for(record_type):
        if record_type == "recovery":
            return []

        return [(START, END)]

    report = run_sync_plan(
        service,
        "backfill",
        windows_for,
    )

    assert report["ok"] is True

    assert report["collections"]["recovery"]["status"] == (
        "skipped"
    )

    assert service.sync_window.call_count == 3