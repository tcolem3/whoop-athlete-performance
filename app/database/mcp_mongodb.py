from functools import lru_cache

from pymongo import MongoClient
from pymongo.database import Database

from app.config import get_settings


@lru_cache
def get_mcp_client() -> MongoClient:
    settings = get_settings()

    if not settings.mongodb_mcp_uri:
        raise RuntimeError(
            "MONGODB_MCP_URI is not configured."
        )

    return MongoClient(
        settings.mongodb_mcp_uri,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
    )


def get_mcp_database() -> Database:
    settings = get_settings()
    return get_mcp_client()[settings.mongodb_database]


def ping_mcp_database() -> bool:
    result = get_mcp_client().admin.command("ping")
    return result.get("ok") == 1
