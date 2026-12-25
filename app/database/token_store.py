from datetime import datetime, timezone

from cryptography.fernet import Fernet

from app.config import get_settings
from app.database.mongodb import get_database


COLLECTION_NAME = "oauth_tokens"
TOKEN_DOCUMENT_ID = "whoop"


def get_cipher() -> Fernet:
    settings = get_settings()

    if not settings.token_encryption_key:
        raise ValueError("TOKEN_ENCRYPTION_KEY is not configured")

    return Fernet(settings.token_encryption_key.encode())


def encrypt_token(token: str) -> str:
    return get_cipher().encrypt(token.encode()).decode()


def decrypt_token(token: str) -> str:
    return get_cipher().decrypt(token.encode()).decode()


def save_tokens(tokens: dict) -> None:
    collection = get_database()[COLLECTION_NAME]

    document = {
        "_id": TOKEN_DOCUMENT_ID,
        "provider": "whoop",
        "access_token": encrypt_token(tokens["access_token"]),
        "refresh_token": encrypt_token(tokens["refresh_token"]),
        "token_type": tokens.get("token_type", "bearer"),
        "scope": tokens.get("scope", ""),
        "obtained_at": tokens["obtained_at"],
        "expires_at": tokens["expires_at"],
        "updated_at": datetime.now(timezone.utc),
    }

    collection.replace_one(
        {"_id": TOKEN_DOCUMENT_ID},
        document,
        upsert=True,
    )


def load_tokens() -> dict | None:
    collection = get_database()[COLLECTION_NAME]

    document = collection.find_one(
        {"_id": TOKEN_DOCUMENT_ID}
    )

    if document is None:
        return None

    document["access_token"] = decrypt_token(
        document["access_token"]
    )

    document["refresh_token"] = decrypt_token(
        document["refresh_token"]
    )

    # MongoDB may return timestamps without timezone information.
    for field in ("obtained_at", "expires_at", "updated_at"):
        if document[field].tzinfo is None:
            document[field] = document[field].replace(
                tzinfo=timezone.utc
            )

    return document


def delete_tokens() -> bool:
    collection = get_database()[COLLECTION_NAME]

    result = collection.delete_one(
        {"_id": TOKEN_DOCUMENT_ID}
    )

    return result.deleted_count == 1