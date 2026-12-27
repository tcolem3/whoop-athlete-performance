from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.sync.backfill import (
    make_backfill_scope,
    run_backfill,
)
from app.sync.sync_service import RECORD_TYPES
from app.sync.whoop_exceptions import WhoopResponseError


START = datetime(2026, 1, 1, tzinfo=timezone.utc)
END = START + timedelta(days=70)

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


def test_backfill_scope_uses_utc():
    alternative_start = START.astimezone(
        timezone(timedelta(hours=-5))
    )

    assert make_backfill_scope(
        alternative_start, END
    ) == make_backfill_scope(START, END)


def test_different_date_ranges_have_independent_scopes():
    first = make_backfill_scope(START, END)

    second = make_backfill_scope(
        START - timedelta(days=30),
        END,
    )

    assert first != second


@pytest.mark.parametrize(
    "start, end, days",
    [
        (END, START, 30),
        (START, START, 30),
        (START, END, 0),
    ],
)
def test_invalid_backfill_range(service, start, end, days):
    with pytest.raises(ValueError):
        run_backfill(service, start, end, days)

    service.sync_window.assert_not_called()


def test_initial_backfill(service):
    report = run_backfill(service, START, END)

    assert report["ok"] is True

    # Four collections with three windows each.
    assert service.sync_window.call_count == 12

    scope = make_backfill_scope(START, END)

    service.state.get_checkpoint.assert_any_call(
        "backfill",
        "recovery",
        scope,
    )

    service.sync_window.assert_any_call(
        "recovery",
        START,
        START + timedelta(days=30),
        "backfill",
        scope,
    )


def test_resume_backfill(service):
    checkpoint = START + timedelta(days=30)

    def get_checkpoint(mode, record_type, scope):
        if record_type == "recovery":
            return checkpoint

        return None

    service.state.get_checkpoint.side_effect = get_checkpoint

    report = run_backfill(service, START, END)

    assert report["ok"] is True

    assert report["collections"]["recovery"][
        "windows_completed"
    ] == 2

    assert report["collections"]["cycles"][
        "windows_completed"
    ] == 3

    first_call = service.sync_window.call_args_list[0]

    assert first_call.args[0] == "recovery"
    assert first_call.args[1] == checkpoint


def test_completed_backfill_is_skipped(service):
    service.state.get_checkpoint.return_value = END

    report = run_backfill(service, START, END)

    assert report["ok"] is True
    service.sync_window.assert_not_called()

    for record_type in RECORD_TYPES:
        assert report["collections"][record_type]["status"] == (
            "skipped"
        )


def test_interrupted_backfill_can_resume(service):
    checkpoints = {}

    fail_once = True

    def get_checkpoint(mode, record_type, scope):
        return checkpoints.get((mode, record_type, scope))

    def synchronize(record_type, start, end, mode, scope):
        nonlocal fail_once

        if (
            record_type == "recovery"
            and start == START + timedelta(days=30)
            and fail_once
        ):
            fail_once = False

            raise WhoopResponseError("Synthetic interruption")

        checkpoints[(mode, record_type, scope)] = end

        return SUMMARY.copy()

    service.state.get_checkpoint.side_effect = get_checkpoint
    service.sync_window.side_effect = synchronize

    first_report = run_backfill(service, START, END)

    assert first_report["ok"] is False

    assert first_report["collections"]["recovery"][
        "windows_completed"
    ] == 1

    service.sync_window.reset_mock()

    second_report = run_backfill(service, START, END)

    assert second_report["ok"] is True
    assert service.sync_window.call_count == 2

    first_call = service.sync_window.call_args_list[0]

    assert first_call.args[0] == "recovery"
    assert first_call.args[1] == START + timedelta(days=30)

    assert second_report["collections"]["sleep"]["status"] == (
        "skipped"
    )