from functools import lru_cache

from pymongo import MongoClient
from app.config import get_settings


@lru_cache
def get_client():
    settings = get_settings()

    if not settings.mongodb_uri:
        raise ValueError("MONGODB_URI is not configured")

    return MongoClient(
        settings.mongodb_uri,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
    )


def get_database():
    settings = get_settings()
    return get_client()[settings.mongodb_database]


def ping_database():
    get_client().admin.command("ping")
    return True