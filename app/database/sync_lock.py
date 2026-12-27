import logging

from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.database.mongodb import get_database


logger = logging.getLogger(__name__)

COLLECTION_NAME = "sync_locks"
LOCK_ID = "whoop_sync"

DEFAULT_LEASE_SECONDS = 45 * 60


class SyncAlreadyRunning(RuntimeError):
    """Another synchronization job currently holds the lease."""


class SyncLeaseLost(RuntimeError):
    """The synchronization job no longer owns its lease."""


class SyncLease:
    """MongoDB-backed distributed synchronization lease."""

    def __init__(
        self,
        database: Database | None = None,
        lease_seconds: int = DEFAULT_LEASE_SECONDS,
    ):
        if lease_seconds <= 0:
            raise ValueError("Lease duration must be positive.")

        self.database = (
            database if database is not None
            else get_database()
        )

        self.lease_seconds = lease_seconds
        self.owner = uuid4().hex
        self.acquired = False

    def acquire(self) -> bool:
        """Acquire an available or expired synchronization lease."""

        if self.acquired:
            raise RuntimeError("Lease is already acquired.")

        collection = self.database[COLLECTION_NAME]

        pipeline = [
            {
                "$replaceWith": {
                    "$cond": [
                        {
                            "$or": [
                                {
                                    "$eq": [
                                        {"$type": "$expires_at"},
                                        "missing",
                                    ]
                                },
                                {
                                    "$lte": [
                                        "$expires_at",
                                        "$$NOW",
                                    ]
                                },
                            ]
                        },
                        {
                            "_id": LOCK_ID,
                            "owner": self.owner,
                            "acquired_at": "$$NOW",
                            "expires_at": {
                                "$add": [
                                    "$$NOW",
                                    self.lease_seconds * 1000,
                                ]
                            },
                        },
                        "$$ROOT",
                    ]
                }
            }
        ]

        try:
            document = collection.find_one_and_update(
                {"_id": LOCK_ID},
                pipeline,
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )

        except DuplicateKeyError:
            return False

        self.acquired = bool(
            document
            and document.get("owner") == self.owner
        )

        return self.acquired

    def release(self) -> bool:
        """Release the lease only if this instance owns it."""

        if not self.acquired:
            return False

        result = self.database[COLLECTION_NAME].delete_one({
            "_id": LOCK_ID,
            "owner": self.owner,
        })

        self.acquired = False

        return result.deleted_count == 1

    def __enter__(self):
        if not self.acquire():
            raise SyncAlreadyRunning(
                "Another WHOOP synchronization is running."
            )

        return self

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            released = self.release()

            if not released and exc_type is None:
                raise SyncLeaseLost(
                    "Synchronization lease ownership was lost."
                )

        except Exception:
            if exc_type is None:
                raise

            logger.warning(
                "Unable to release synchronization lease."
            )

        return False