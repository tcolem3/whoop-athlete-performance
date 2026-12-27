from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.sync.incremental import (
    run_incremental,
    run_reconciliation,
)
from app.sync.sync_service import RECORD_TYPES


NOW = datetime(2026, 12, 26, 18, tzinfo=timezone.utc)

SUMMARY = {
    "processed": 1,
    "inserted": 1,
    "matched": 0,
    "modified": 0,
}


@pytest.fixture
def service():
    service = Mock()

    service.state.get_checkpoint.return_value = None
    service.sync_window.return_value = SUMMARY.copy()

    return service


def test_first_incremental_run(service):
    report = run_incremental(service, now=NOW)

    assert report["ok"] is True
    assert service.sync_window.call_count == 4

    expected_start = NOW - timedelta(hours=72)

    for record_type in RECORD_TYPES:
        service.sync_window.assert_any_call(
            record_type,
            expected_start,
            NOW,
            "incremental",
            "default",
        )


def test_normal_incremental_overlap(service):
    checkpoint = NOW - timedelta(minutes=30)

    service.state.get_checkpoint.return_value = checkpoint

    run_incremental(service, now=NOW)

    expected_start = checkpoint - timedelta(hours=72)

    service.sync_window.assert_any_call(
        "recovery",
        expected_start,
        NOW,
        "incremental",
        "default",
    )


def test_extended_downtime_recovery(service):
    checkpoint = NOW - timedelta(days=5)

    service.state.get_checkpoint.return_value = checkpoint

    run_incremental(service, now=NOW)

    expected_start = NOW - timedelta(days=8)

    service.sync_window.assert_any_call(
        "recovery",
        expected_start,
        NOW,
        "incremental",
        "default",
    )


def test_long_downtime_split_into_windows(service):
    checkpoint = NOW - timedelta(days=70)

    service.state.get_checkpoint.return_value = checkpoint

    report = run_incremental(service, now=NOW)

    assert report["ok"] is True

    for record_type in RECORD_TYPES:
        assert report["collections"][record_type][
            "windows_completed"
        ] == 3

    assert service.sync_window.call_count == 12


def test_independent_collection_checkpoints(service):
    recovery_checkpoint = NOW - timedelta(days=5)

    def get_checkpoint(mode, record_type):
        if record_type == "recovery":
            return recovery_checkpoint

        return None

    service.state.get_checkpoint.side_effect = get_checkpoint

    run_incremental(service, now=NOW)

    service.sync_window.assert_any_call(
        "recovery",
        NOW - timedelta(days=8),
        NOW,
        "incremental",
        "default",
    )

    service.sync_window.assert_any_call(
        "sleep",
        NOW - timedelta(hours=72),
        NOW,
        "incremental",
        "default",
    )


def test_future_checkpoint_is_rejected(service):
    service.state.get_checkpoint.return_value = (
        NOW + timedelta(hours=1)
    )

    report = run_incremental(service, now=NOW)

    assert report["ok"] is False

    service.sync_window.assert_not_called()

    for record_type in RECORD_TYPES:
        result = report["collections"][record_type]

        assert result["status"] == "failed"
        assert result["error"] == "ValueError"


@pytest.mark.parametrize(
    "options",
    [
        {"lookback_hours": 0},
        {"window_days": 0},
    ],
)
def test_invalid_incremental_configuration(service, options):
    with pytest.raises(ValueError):
        run_incremental(service, now=NOW, **options)


def test_nightly_reconciliation(service):
    report = run_reconciliation(service, now=NOW)

    assert report["ok"] is True
    assert report["mode"] == "reconciliation"

    service.state.get_checkpoint.assert_not_called()

    for record_type in RECORD_TYPES:
        service.sync_window.assert_any_call(
            record_type,
            NOW - timedelta(days=30),
            NOW,
            "reconciliation",
            "default",
        )


def test_custom_reconciliation_window(service):
    report = run_reconciliation(
        service,
        now=NOW,
        lookback_days=90,
        window_days=30,
    )

    assert report["ok"] is True
    assert service.sync_window.call_count == 12

    for record_type in RECORD_TYPES:
        assert report["collections"][record_type][
            "windows_completed"
        ] == 3