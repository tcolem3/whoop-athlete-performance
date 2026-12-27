
from datetime import datetime, timedelta, timezone

from app.database.sync_state import utc_datetime
from app.models.whoop_models import RecordType
from app.sync.sync_service import (
    SyncService,
    iter_windows,
    run_sync_plan,
)


DEFAULT_LOOKBACK_HOURS = 72
DEFAULT_WINDOW_DAYS = 30
DEFAULT_RECONCILIATION_DAYS = 30


def run_incremental(
    service: SyncService,
    now: datetime | None = None,
    lookback_hours: int = DEFAULT_LOOKBACK_HOURS,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> dict:
    """Synchronize recent records and recover missed intervals."""

    current_time = utc_datetime(
        now if now is not None
        else datetime.now(timezone.utc)
    )

    if lookback_hours <= 0:
        raise ValueError("Lookback must be positive.")

    if window_days <= 0:
        raise ValueError("Window size must be positive.")

    lookback = timedelta(hours=lookback_hours)

    def windows_for(record_type: RecordType):
        checkpoint = service.state.get_checkpoint(
            "incremental",
            record_type,
        )

        if checkpoint is None:
            start = current_time - lookback

        else:
            if checkpoint > current_time:
                raise ValueError(
                    "Synchronization checkpoint is in the future."
                )

            # Preserve the overlap while catching up after downtime.
            start = checkpoint - lookback

        return iter_windows(
            start,
            current_time,
            window_days,
        )

    return run_sync_plan(
        service=service,
        mode="incremental",
        windows_for=windows_for,
    )


def run_reconciliation(
    service: SyncService,
    now: datetime | None = None,
    lookback_days: int = DEFAULT_RECONCILIATION_DAYS,
    window_days: int = DEFAULT_WINDOW_DAYS,
) -> dict:
    """Recheck recent history for delayed or revised WHOOP records."""

    current_time = utc_datetime(
        now if now is not None
        else datetime.now(timezone.utc)
    )

    if lookback_days <= 0:
        raise ValueError(
            "Reconciliation lookback must be positive."
        )

    if window_days <= 0:
        raise ValueError("Window size must be positive.")

    start = current_time - timedelta(days=lookback_days)

    def windows_for(record_type: RecordType):
        return iter_windows(
            start,
            current_time,
            window_days,
        )

    return run_sync_plan(
        service=service,
        mode="reconciliation",
        windows_for=windows_for,
    )
