from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from urllib.parse import urlparse, parse_qs

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.sync import whoop_routes
from app.sync.whoop_auth import WhoopTokenError


@pytest.fixture
def client():
    whoop_routes.oauth_states.clear()

    with TestClient(
        app,
        base_url="http://localhost:8000",
        follow_redirects=False,
    ) as test_client:
        yield test_client

    whoop_routes.oauth_states.clear()


def initiate_login(client):
    response = client.get("/oauth/login")

    params = parse_qs(
        urlparse(response.headers["location"]).query
    )

    return params["state"][0]


def make_tokens():
    now = datetime.now(timezone.utc)

    return {
        "access_token": "synthetic_access_token",
        "refresh_token": "synthetic_refresh_token",
        "token_type": "bearer",
        "scope": "read:recovery offline",
        "obtained_at": now,
        "expires_at": now + timedelta(hours=1),
    }


def test_login_redirect(client):
    response = client.get("/oauth/login")

    assert response.status_code == 307
    assert response.headers["location"].startswith(
        "https://api.prod.whoop.com/oauth/oauth2/auth?"
    )

    params = parse_qs(
        urlparse(response.headers["location"]).query
    )

    state = params["state"][0]

    assert state in whoop_routes.oauth_states
    assert client.cookies.get("whoop_oauth_state") == state
    assert params["response_type"] == ["code"]


def test_missing_state(client):
    response = client.get(
        "/oauth/callback",
        params={"code": "synthetic_code"},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Missing OAuth state"


def test_invalid_state(client):
    initiate_login(client)

    response = client.get(
        "/oauth/callback",
        params={
            "code": "synthetic_code",
            "state": "invalid_state",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid OAuth state"


def test_expired_state(client):
    state = initiate_login(client)

    whoop_routes.oauth_states[state] = 0

    response = client.get(
        "/oauth/callback",
        params={
            "code": "synthetic_code",
            "state": state,
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Invalid or expired OAuth state"
    )


def test_missing_authorization_code(client):
    state = initiate_login(client)

    response = client.get(
        "/oauth/callback",
        params={"state": state},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Missing authorization code"
    )


def test_authorization_denied(client):
    state = initiate_login(client)

    response = client.get(
        "/oauth/callback",
        params={
            "state": state,
            "error": "access_denied",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "WHOOP authorization failed"
    )


@patch("app.sync.whoop_routes.save_tokens")
@patch("app.sync.whoop_routes.exchange_authorization_code")
def test_successful_callback(mock_exchange, mock_save, client):
    state = initiate_login(client)
    tokens = make_tokens()

    mock_exchange.return_value = tokens

    response = client.get(
        "/oauth/callback",
        params={
            "code": "synthetic_code",
            "state": state,
        },
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"
    assert response.headers["Cache-Control"] == "no-store"

    mock_exchange.assert_called_once_with("synthetic_code")
    mock_save.assert_called_once_with(tokens)

    assert state not in whoop_routes.oauth_states
    assert client.cookies.get("whoop_oauth_state") is None

    assert "synthetic_access_token" not in response.text
    assert "synthetic_refresh_token" not in response.text


@patch("app.sync.whoop_routes.save_tokens")
@patch("app.sync.whoop_routes.exchange_authorization_code")
def test_state_replay(mock_exchange, mock_save, client):
    state = initiate_login(client)

    mock_exchange.return_value = make_tokens()

    params = {
        "code": "synthetic_code",
        "state": state,
    }

    first_response = client.get(
        "/oauth/callback",
        params=params,
    )

    assert first_response.status_code == 200

    # Restore the cookie to simulate a replay attempt.
    client.cookies.set("whoop_oauth_state", state)

    second_response = client.get(
        "/oauth/callback",
        params=params,
    )

    assert second_response.status_code == 400
    assert second_response.json()["detail"] == (
        "Invalid or expired OAuth state"
    )

    mock_exchange.assert_called_once()
    mock_save.assert_called_once()


@patch("app.sync.whoop_routes.save_tokens")
@patch("app.sync.whoop_routes.exchange_authorization_code")
def test_token_exchange_failure(mock_exchange, mock_save, client):
    state = initiate_login(client)

    mock_exchange.side_effect = WhoopTokenError(
        "Synthetic exchange failure"
    )

    response = client.get(
        "/oauth/callback",
        params={
            "code": "synthetic_code",
            "state": state,
        },
    )

    assert response.status_code == 502
    mock_save.assert_not_called()


@patch("app.sync.whoop_routes.save_tokens")
@patch("app.sync.whoop_routes.exchange_authorization_code")
def test_token_storage_failure(mock_exchange, mock_save, client):
    state = initiate_login(client)

    mock_exchange.return_value = make_tokens()
    mock_save.side_effect = RuntimeError(
        "Synthetic database failure"
    )

    response = client.get(
        "/oauth/callback",
        params={
            "code": "synthetic_code",
            "state": state,
        },
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to securely store WHOOP tokens"
    )