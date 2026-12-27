
from datetime import datetime

from app.database.sync_state import utc_datetime
from app.models.whoop_models import RecordType
from app.sync.sync_service import (
    SyncService,
    iter_windows,
    run_sync_plan,
)


DEFAULT_BACKFILL_WINDOW_DAYS = 30


def make_backfill_scope(
    start: datetime,
    end: datetime,
) -> str:
    """Identify a historical import by its requested date range."""

    start = utc_datetime(start)
    end = utc_datetime(end)

    return f"{start.isoformat()}--{end.isoformat()}"


def run_backfill(
    service: SyncService,
    start: datetime,
    end: datetime,
    window_days: int = DEFAULT_BACKFILL_WINDOW_DAYS,
) -> dict:
    """Import historical WHOOP records with resumable checkpoints."""

    start = utc_datetime(start)
    end = utc_datetime(end)

    if start >= end:
        raise ValueError("Invalid backfill date range.")

    if window_days <= 0:
        raise ValueError("Window size must be positive.")

    scope = make_backfill_scope(start, end)

    def windows_for(record_type: RecordType):
        checkpoint = service.state.get_checkpoint(
            "backfill",
            record_type,
            scope,
        )

        resume_from = (
            max(start, checkpoint)
            if checkpoint is not None
            else start
        )

        if resume_from >= end:
            return iter(())

        return iter_windows(
            resume_from,
            end,
            window_days,
        )

    return run_sync_plan(
        service=service,
        mode="backfill",
        windows_for=windows_for,
        scope=scope,
    )
