from datetime import datetime, timezone, timedelta

import pytest

from app.database import token_store
from app.database.mongodb import get_database


@pytest.fixture
def test_collection(monkeypatch):
    collection_name = "oauth_tokens_test"

    monkeypatch.setattr(
        token_store,
        "COLLECTION_NAME",
        collection_name,
    )

    collection = get_database()[collection_name]

    try:
        yield collection
    finally:
        collection.delete_one(
            {"_id": token_store.TOKEN_DOCUMENT_ID}
        )


def test_token_storage_lifecycle(test_collection):
    now = datetime.now(timezone.utc)

    tokens = {
        "access_token": "synthetic_access_token",
        "refresh_token": "synthetic_refresh_token",
        "token_type": "bearer",
        "scope": "read:recovery offline",
        "obtained_at": now,
        "expires_at": now + timedelta(hours=1),
    }

    # Save encrypted tokens
    token_store.save_tokens(tokens)

    # Inspect the raw MongoDB document
    raw = test_collection.find_one({"_id": "whoop"})

    assert raw is not None
    assert raw["access_token"] != tokens["access_token"]
    assert raw["refresh_token"] != tokens["refresh_token"]

    # Retrieve and decrypt tokens
    loaded = token_store.load_tokens()

    assert loaded is not None
    assert loaded["access_token"] == tokens["access_token"]
    assert loaded["refresh_token"] == tokens["refresh_token"]
    assert loaded["expires_at"].tzinfo is not None

    # Simulate token rotation
    tokens["access_token"] = "updated_access_token"
    tokens["refresh_token"] = "updated_refresh_token"

    token_store.save_tokens(tokens)

    updated = token_store.load_tokens()

    assert updated["access_token"] == "updated_access_token"
    assert updated["refresh_token"] == "updated_refresh_token"
    assert test_collection.count_documents({"_id": "whoop"}) == 1

    # Delete stored tokens
    assert token_store.delete_tokens() is True
    assert token_store.load_tokens() is None


def test_missing_tokens(test_collection):
    test_collection.delete_one({"_id": "whoop"})

    assert token_store.load_tokens() is None
    assert token_store.delete_tokens() is False