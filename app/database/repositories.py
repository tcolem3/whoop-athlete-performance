
from datetime import datetime

from pymongo import DESCENDING
from pymongo.database import Database
from pymongo.results import UpdateResult

from app.database.mongodb import get_database
from app.database.mcp_mongodb import get_mcp_database
from app.models.whoop_models import RecordType
from app.sync.normalizer import normalize_record


ALLOWED_COLLECTIONS = frozenset({
    "recovery",
    "cycles",
    "sleep",
    "workouts",
})

MAX_QUERY_LIMIT = 1000


def validate_collection(record_type: RecordType) -> str:
    """Restrict access to supported WHOOP collections."""

    if record_type not in ALLOWED_COLLECTIONS:
        raise ValueError("Unsupported collection.")

    return record_type


class WhoopWriteRepository:
    """Database operations using synchronization credentials."""

    def __init__(self, database: Database | None = None):
        self.database = (
            database if database is not None
            else get_database()
        )

    def upsert_record(
        self,
        record_type: RecordType,
        payload: dict,
    ) -> UpdateResult:
        """Insert or update a record without overwriting newer data."""

        collection_name = validate_collection(record_type)
        document = normalize_record(record_type, payload)

        record_id = document["_id"]
        incoming_updated_at = document["updated_at"]

        pipeline = [
            {
                "$replaceWith": {
                    "$cond": [
                        {
                            "$or": [
                                {
                                    "$eq": [
                                        {"$type": "$updated_at"},
                                        "missing",
                                    ]
                                },
                                {
                                    "$lte": [
                                        "$updated_at",
                                        {"$literal": incoming_updated_at},
                                    ]
                                },
                            ]
                        },
                        {
                            "$mergeObjects": [
                                "$$ROOT",
                                {"$literal": document},
                            ]
                        },
                        "$$ROOT",
                    ]
                }
            }
        ]

        return self.database[collection_name].update_one(
            {"_id": record_id},
            pipeline,
            upsert=True,
        )

    def upsert_records(
        self,
        record_type: RecordType,
        records,
    ) -> dict:
        """Process an iterable of WHOOP records."""

        validate_collection(record_type)

        summary = {
            "processed": 0,
            "inserted": 0,
            "matched": 0,
            "modified": 0,
        }

        for record in records:
            result = self.upsert_record(record_type, record)

            summary["processed"] += 1
            summary["matched"] += result.matched_count
            summary["modified"] += result.modified_count

            if result.upserted_id is not None:
                summary["inserted"] += 1

        return summary


class WhoopReadRepository:
    """Read-only operations using isolated MCP credentials."""

    def __init__(self, database: Database | None = None):
        self.database = (
            database if database is not None
            else get_mcp_database()
        )

    def get_record(
        self,
        record_type: RecordType,
        user_id: int,
        whoop_id: int | str,
    ) -> dict | None:
        """Retrieve a record by its WHOOP identifier."""

        collection_name = validate_collection(record_type)

        return self.database[collection_name].find_one(
            {"_id": f"{user_id}:{whoop_id}"},
            {"raw": 0},
        )

    def get_latest(
        self,
        record_type: RecordType,
        user_id: int,
    ) -> dict | None:
        """Retrieve the most recently created record."""

        collection_name = validate_collection(record_type)

        return self.database[collection_name].find_one(
            {"user_id": user_id},
            {"raw": 0},
            sort=[
                ("created_at", DESCENDING),
                ("_id", DESCENDING),
            ],
        )

    def get_records(
        self,
        record_type: RecordType,
        user_id: int,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 100,
    ) -> list[dict]:
        """Retrieve records within a creation-date range."""

        collection_name = validate_collection(record_type)

        if not 1 <= limit <= MAX_QUERY_LIMIT:
            raise ValueError("Invalid query limit.")

        for value in (start, end):
            if value is not None and (
                value.tzinfo is None
                or value.utcoffset() is None
            ):
                raise ValueError("Timezone is required.")

        if start is not None and end is not None:
            if start >= end:
                raise ValueError("Invalid date range.")

        query = {"user_id": user_id}
        date_filter = {}

        if start is not None:
            date_filter["$gte"] = start

        if end is not None:
            date_filter["$lt"] = end

        if date_filter:
            query["created_at"] = date_filter

        cursor = (
            self.database[collection_name]
            .find(query, {"raw": 0})
            .sort([
                ("created_at", DESCENDING),
                ("_id", DESCENDING),
            ])
            .limit(limit)
        )

        return list(cursor)
