
from datetime import datetime, timezone
from typing import Literal

from pymongo.database import Database

from app.database.mongodb import get_database
from app.database.repositories import validate_collection
from app.models.whoop_models import RecordType


SyncMode = Literal[
    "backfill",
    "incremental",
    "reconciliation",
]

SYNC_MODES = frozenset({
    "backfill",
    "incremental",
    "reconciliation",
})

COLLECTION_NAME = "sync_state"


def utc_datetime(value: datetime) -> datetime:
    """Convert a timezone-aware datetime to UTC."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include a timezone.")

    return value.astimezone(timezone.utc)


class SyncStateRepository:
    """Persist independent WHOOP synchronization checkpoints."""

    def __init__(self, database: Database | None = None):
        self.database = (
            database if database is not None
            else get_database()
        )

    @staticmethod
    def _key(
        mode: SyncMode,
        record_type: RecordType,
        scope: str,
    ) -> str:
        if mode not in SYNC_MODES:
            raise ValueError("Unsupported synchronization mode.")

        validate_collection(record_type)

        if not scope:
            raise ValueError("Synchronization scope is required.")

        return f"whoop:{mode}:{scope}:{record_type}"

    def get_checkpoint(
        self,
        mode: SyncMode,
        record_type: RecordType,
        scope: str = "default",
    ) -> datetime | None:
        key = self._key(mode, record_type, scope)

        document = self.database[COLLECTION_NAME].find_one(
            {"_id": key},
            {"completed_through": 1},
        )

        if not document:
            return None

        checkpoint = document.get("completed_through")

        if checkpoint is None:
            return None

        # PyMongo may return UTC dates without timezone metadata.
        if checkpoint.tzinfo is None:
            checkpoint = checkpoint.replace(tzinfo=timezone.utc)

        return utc_datetime(checkpoint)

    def mark_started(
        self,
        mode: SyncMode,
        record_type: RecordType,
        scope: str,
        start: datetime,
        end: datetime,
    ) -> None:
        key = self._key(mode, record_type, scope)

        self.database[COLLECTION_NAME].update_one(
            {"_id": key},
            {
                "$set": {
                    "provider": "whoop",
                    "mode": mode,
                    "record_type": record_type,
                    "scope": scope,
                    "status": "running",
                    "window_start": utc_datetime(start),
                    "window_end": utc_datetime(end),
                    "last_attempt_at": datetime.now(timezone.utc),
                    "last_error": None,
                }
            },
            upsert=True,
        )

    def mark_success(
        self,
        mode: SyncMode,
        record_type: RecordType,
        scope: str,
        end: datetime,
        summary: dict,
    ) -> None:
        key = self._key(mode, record_type, scope)

        self.database[COLLECTION_NAME].update_one(
            {"_id": key},
            {
                "$max": {
                    "completed_through": utc_datetime(end),
                },
                "$set": {
                    "provider": "whoop",
                    "mode": mode,
                    "record_type": record_type,
                    "scope": scope,
                    "status": "success",
                    "last_success_at": datetime.now(timezone.utc),
                    "last_summary": summary,
                    "last_error": None,
                },
            },
            upsert=True,
        )

    def mark_failed(
        self,
        mode: SyncMode,
        record_type: RecordType,
        scope: str,
        error_type: str,
    ) -> None:
        key = self._key(mode, record_type, scope)

        self.database[COLLECTION_NAME].update_one(
            {"_id": key},
            {
                "$set": {
                    "provider": "whoop",
                    "mode": mode,
                    "record_type": record_type,
                    "scope": scope,
                    "status": "failed",
                    "last_failure_at": datetime.now(timezone.utc),
                    "last_error": error_type,
                }
            },
            upsert=True,
        )
