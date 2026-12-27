
from pymongo import ASCENDING, DESCENDING
from pymongo.database import Database

from app.database.mongodb import get_database
from app.database.repositories import ALLOWED_COLLECTIONS


def ensure_indexes(
    database: Database | None = None,
) -> dict[str, list[str]]:
    """Create indexes for all WHOOP data collections."""

    db = (
        database if database is not None
        else get_database()
    )

    results = {}

    for collection_name in sorted(ALLOWED_COLLECTIONS):
        collection = db[collection_name]

        indexes = [
            collection.create_index(
                [
                    ("user_id", ASCENDING),
                    ("created_at", DESCENDING),
                    ("_id", DESCENDING),
                ],
                name="user_created_at_idx",
            ),
            collection.create_index(
                [
                    ("user_id", ASCENDING),
                    ("updated_at", DESCENDING),
                ],
                name="user_updated_at_idx",
            ),
            collection.create_index(
                [
                    ("user_id", ASCENDING),
                    ("whoop_id", ASCENDING),
                ],
                name="user_whoop_id_idx",
                unique=True,
            ),
        ]

        if collection_name != "recovery":
            indexes.append(
                collection.create_index(
                    [
                        ("user_id", ASCENDING),
                        ("start", DESCENDING),
                    ],
                    name="user_activity_start_idx",
                )
            )

        results[collection_name] = indexes

    return results
