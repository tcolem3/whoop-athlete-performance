from datetime import datetime, timezone

from app.database.mongodb import get_database


def test_database_operations():
    db = get_database()
    collection = db["recovery"]

    test_record = {
        "synthetic": True,
        "created_at": datetime.now(timezone.utc),
        "recovery_score": 75,
        "hrv": 52,
        "resting_heart_rate": 60,
    }

    # Test insertion
    result = collection.insert_one(test_record)
    record_id = result.inserted_id

    try:
        # Test retrieval
        record = collection.find_one({"_id": record_id})

        assert record is not None
        assert record["recovery_score"] == 75

        # Test update
        result = collection.update_one(
            {"_id": record_id},
            {"$set": {"recovery_score": 80}},
        )

        assert result.modified_count == 1

        updated = collection.find_one({"_id": record_id})
        assert updated["recovery_score"] == 80

    finally:
        # Clean up the synthetic record
        result = collection.delete_one({"_id": record_id})
        assert result.deleted_count == 1

    assert collection.find_one({"_id": record_id}) is None