import argparse
import json

from datetime import datetime, timezone
from unittest.mock import MagicMock, Mock

import pytest

from app.sync import runner


@pytest.mark.parametrize(
    "value, expected",
    [
        (
            "2026-12-01",
            datetime(2026, 12, 1, tzinfo=timezone.utc),
        ),
        (
            "2026-12-01T08:00:00-05:00",
            datetime(
                2026, 12, 1, 13,
                tzinfo=timezone.utc,
            ),
        ),
    ],
)
def test_timestamp_parsing(value, expected):
    assert runner.parse_timestamp(value) == expected


def test_naive_timestamp_rejected():
    with pytest.raises(argparse.ArgumentTypeError):
        runner.parse_timestamp("2026-12-01T08:00:00")


def test_execution_requires_explicit_flag(monkeypatch):
    job = Mock()

    monkeypatch.setattr(runner, "run_job", job)

    with pytest.raises(SystemExit) as error:
        runner.main(["incremental"])

    assert error.value.code == 2
    job.assert_not_called()


def test_invalid_backfill_range(monkeypatch):
    job = Mock()

    monkeypatch.setattr(runner, "run_job", job)

    with pytest.raises(SystemExit) as error:
        runner.main([
            "--execute",
            "backfill",
            "--start", "2026-12-31",
            "--end", "2026-12-01",
        ])

    assert error.value.code == 2
    job.assert_not_called()


@pytest.mark.parametrize(
    "arguments, target, expected_options",
    [
        (
            [
                "backfill",
                "--start", "2026-01-01",
                "--end", "2026-12-01",
            ],
            "run_backfill",
            {
                "start": datetime(
                    2026, 1, 1,
                    tzinfo=timezone.utc,
                ),
                "end": datetime(
                    2026, 12, 1,
                    tzinfo=timezone.utc,
                ),
                "window_days": 30,
            },
        ),
        (
            ["incremental"],
            "run_incremental",
            {
                "lookback_hours": 72,
                "window_days": 30,
            },
        ),
        (
            ["reconcile"],
            "run_reconciliation",
            {
                "lookback_days": 30,
                "window_days": 30,
            },
        ),
    ],
)
def test_job_dispatch(
    monkeypatch,
    arguments,
    target,
    expected_options,
):
    client = MagicMock()
    service_constructor = Mock()
    job = Mock(return_value={"ok": True})

    monkeypatch.setattr(runner, "WhoopClient", client)
    monkeypatch.setattr(runner, "WhoopEndpoints", Mock())
    monkeypatch.setattr(runner, "SyncLease", MagicMock())

    monkeypatch.setattr(
        runner, "WhoopWriteRepository", Mock()
    )

    monkeypatch.setattr(
        runner, "SyncStateRepository", Mock()
    )

    monkeypatch.setattr(
        runner, "SyncService", service_constructor
    )

    monkeypatch.setattr(runner, target, job)

    args = runner.make_parser().parse_args([
        "--execute",
        *arguments,
    ])

    result = runner.run_job(args)

    assert result == {"ok": True}

    job.assert_called_once_with(
        service_constructor.return_value,
        **expected_options,
    )


@pytest.mark.parametrize(
    "success, expected_code",
    [
        (True, 0),
        (False, 1),
    ],
)
def test_job_exit_codes(
    monkeypatch, capsys, success, expected_code
):
    monkeypatch.setattr(
        runner,
        "run_job",
        Mock(return_value={"ok": success}),
    )

    result = runner.main([
        "--execute",
        "incremental",
    ])

    assert result == expected_code

    output = json.loads(capsys.readouterr().out)

    assert output["ok"] is success


def test_unexpected_exception_is_sanitized(
    monkeypatch, capsys
):
    monkeypatch.setattr(
        runner,
        "run_job",
        Mock(side_effect=RuntimeError(
            "synthetic-sensitive-message"
        )),
    )

    result = runner.main([
        "--execute",
        "incremental",
    ])

    assert result == 1

    output = capsys.readouterr().err

    assert "synthetic-sensitive-message" not in output

    assert json.loads(output) == {
        "ok": False,
        "error": "RuntimeError",
    }

def test_lock_contention_prevents_api_client(monkeypatch):
    from app.database.sync_lock import SyncAlreadyRunning

    lock = MagicMock()

    lock.return_value.__enter__.side_effect = (
        SyncAlreadyRunning("Synthetic contention")
    )

    client = Mock()

    monkeypatch.setattr(runner, "SyncLease", lock)
    monkeypatch.setattr(runner, "WhoopClient", client)

    args = runner.make_parser().parse_args([
        "--execute",
        "incremental",
    ])

    with pytest.raises(SyncAlreadyRunning):
        runner.run_job(args)

    client.assert_not_called()