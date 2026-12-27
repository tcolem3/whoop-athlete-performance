
import logging

from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timedelta

from app.database.repositories import (
    WhoopWriteRepository,
    validate_collection,
)
from app.database.sync_state import (
    SyncMode,
    SyncStateRepository,
    utc_datetime,
)
from app.models.whoop_models import RecordType
from app.sync.whoop_auth import WhoopTokenError
from app.sync.whoop_endpoints import WhoopEndpoints
from app.sync.whoop_exceptions import (
    WhoopAuthenticationError,
    WhoopRateLimitError,
)


logger = logging.getLogger(__name__)

RECORD_TYPES: tuple[RecordType, ...] = (
    "recovery",
    "cycles",
    "sleep",
    "workouts",
)

SUMMARY_FIELDS = (
    "processed",
    "inserted",
    "matched",
    "modified",
)

ABORT_RUN_ERRORS = (
    WhoopAuthenticationError,
    WhoopRateLimitError,
    WhoopTokenError,
)


def empty_summary() -> dict:
    """Create an empty synchronization summary."""

    return {field: 0 for field in SUMMARY_FIELDS}


def iter_windows(
    start: datetime,
    end: datetime,
    window_days: int = 30,
) -> Iterator[tuple[datetime, datetime]]:
    """Divide a date range into consecutive bounded windows."""

    start = utc_datetime(start)
    end = utc_datetime(end)

    if window_days <= 0:
        raise ValueError("Window size must be positive.")

    if start > end:
        raise ValueError("Start cannot follow end.")

    cursor = start
    window_size = timedelta(days=window_days)

    while cursor < end:
        window_end = min(cursor + window_size, end)

        yield cursor, window_end

        cursor = window_end


class SyncService:
    """Coordinate WHOOP retrieval and MongoDB persistence."""

    def __init__(
        self,
        endpoints: WhoopEndpoints,
        repository: WhoopWriteRepository,
        state: SyncStateRepository,
    ):
        self.endpoints = endpoints
        self.repository = repository
        self.state = state

    def _iter_records(
        self,
        record_type: RecordType,
        start: datetime,
        end: datetime,
    ) -> Iterable[dict]:
        methods = {
            "recovery": self.endpoints.iter_recovery,
            "cycles": self.endpoints.iter_cycles,
            "sleep": self.endpoints.iter_sleep,
            "workouts": self.endpoints.iter_workouts,
        }

        validate_collection(record_type)

        return methods[record_type](start, end)

    def sync_window(
        self,
        record_type: RecordType,
        start: datetime,
        end: datetime,
        mode: SyncMode,
        scope: str = "default",
    ) -> dict:
        """Synchronize a single date window."""

        validate_collection(record_type)

        start = utc_datetime(start)
        end = utc_datetime(end)

        if start >= end:
            raise ValueError("Invalid synchronization window.")

        self.state.mark_started(
            mode,
            record_type,
            scope,
            start,
            end,
        )

        try:
            records = self._iter_records(
                record_type,
                start,
                end,
            )

            summary = self.repository.upsert_records(
                record_type,
                records,
            )

            self.state.mark_success(
                mode,
                record_type,
                scope,
                end,
                summary,
            )

            return summary

        except Exception as exc:
            try:
                self.state.mark_failed(
                    mode,
                    record_type,
                    scope,
                    type(exc).__name__,
                )

            except Exception:
                logger.warning(
                    "Unable to persist synchronization failure "
                    "for %s.",
                    record_type,
                )

            raise


def run_sync_plan(
    service: SyncService,
    mode: SyncMode,
    windows_for: Callable[
        [RecordType],
        Iterable[tuple[datetime, datetime]],
    ],
    scope: str = "default",
) -> dict:
    """Run independent synchronization plans for each data type."""

    report = {
        "mode": mode,
        "scope": scope,
        "ok": True,
        "collections": {},
    }

    abort_remaining = False

    for record_type in RECORD_TYPES:
        collection_report = {
            "status": "pending",
            "windows_completed": 0,
            "summary": empty_summary(),
            "error": None,
        }

        report["collections"][record_type] = collection_report

        if abort_remaining:
            collection_report["status"] = "deferred"
            report["ok"] = False
            continue

        try:
            for start, end in windows_for(record_type):
                summary = service.sync_window(
                    record_type,
                    start,
                    end,
                    mode,
                    scope,
                )

                collection_report["windows_completed"] += 1

                for field in SUMMARY_FIELDS:
                    collection_report["summary"][field] += (
                        summary[field]
                    )

            collection_report["status"] = (
                "success"
                if collection_report["windows_completed"] > 0
                else "skipped"
            )

        except Exception as exc:
            report["ok"] = False

            collection_report["status"] = "failed"
            collection_report["error"] = type(exc).__name__

            if isinstance(exc, ABORT_RUN_ERRORS):
                abort_remaining = True

    return report
