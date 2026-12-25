from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.database import mcp_mongodb


@pytest.fixture(autouse=True)
def clear_client_cache():
    mcp_mongodb.get_mcp_client.cache_clear()
    yield
    mcp_mongodb.get_mcp_client.cache_clear()


@pytest.fixture
def settings(monkeypatch):
    settings = SimpleNamespace(
        mongodb_uri="mongodb://sync-user:password@localhost",
        mongodb_mcp_uri="mongodb://mcp-user:password@localhost",
        mongodb_database="athlete-performance",
    )

    monkeypatch.setattr(
        mcp_mongodb, "get_settings", lambda: settings
    )

    return settings


@pytest.fixture
def mock_client(monkeypatch):
    constructor = MagicMock()

    monkeypatch.setattr(
        mcp_mongodb, "MongoClient", constructor
    )

    return constructor


def test_uses_mcp_credentials(settings, mock_client):
    mcp_mongodb.get_mcp_client()

    mock_client.assert_called_once_with(
        settings.mongodb_mcp_uri,
        serverSelectionTimeoutMS=5000,
        connectTimeoutMS=5000,
    )


def test_missing_mcp_uri_fails_closed(settings, mock_client):
    settings.mongodb_mcp_uri = ""

    with pytest.raises(RuntimeError, match="MONGODB_MCP_URI"):
        mcp_mongodb.get_mcp_client()

    mock_client.assert_not_called()


def test_client_is_cached(settings, mock_client):
    first = mcp_mongodb.get_mcp_client()
    second = mcp_mongodb.get_mcp_client()

    assert first is second
    mock_client.assert_called_once()


def test_selects_correct_database(settings, mock_client):
    database = mcp_mongodb.get_mcp_database()

    client = mock_client.return_value

    client.__getitem__.assert_called_once_with(
        settings.mongodb_database
    )

    assert database is client.__getitem__.return_value


@pytest.mark.parametrize(
    "response, expected",
    [
        ({"ok": 1.0}, True),
        ({"ok": 0.0}, False),
        ({}, False),
    ],
)
def test_ping_database(settings, mock_client, response, expected):
    client = mock_client.return_value
    client.admin.command.return_value = response

    assert mcp_mongodb.ping_mcp_database() is expected

    client.admin.command.assert_called_once_with("ping")

