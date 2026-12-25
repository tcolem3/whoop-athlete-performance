from unittest.mock import patch

import httpx
import pytest

from app.sync.whoop_auth import (
    TOKEN_URL,
    WhoopTokenError,
    exchange_authorization_code,
)


def test_successful_token_exchange():
    mock_response = httpx.Response(
        200,
        json={
            "access_token": "synthetic_access_token",
            "refresh_token": "synthetic_refresh_token",
            "expires_in": 3600,
            "token_type": "bearer",
            "scope": "read:recovery offline",
        },
        request=httpx.Request("POST", TOKEN_URL),
    )

    with patch("httpx.Client.post", return_value=mock_response):
        tokens = exchange_authorization_code("synthetic_code")

    assert tokens["access_token"] == "synthetic_access_token"
    assert tokens["refresh_token"] == "synthetic_refresh_token"

    lifetime = tokens["expires_at"] - tokens["obtained_at"]

    assert lifetime.total_seconds() == 3600


def test_invalid_authorization_code():
    mock_response = httpx.Response(
        400,
        json={"error": "invalid_grant"},
        request=httpx.Request("POST", TOKEN_URL),
    )

    with patch("httpx.Client.post", return_value=mock_response):
        with pytest.raises(WhoopTokenError, match="HTTP 400"):
            exchange_authorization_code("invalid_code")


def test_connection_failure():
    with patch(
        "httpx.Client.post",
        side_effect=httpx.ConnectError("Connection failed"),
    ):
        with pytest.raises(
            WhoopTokenError,
            match="Unable to connect",
        ):
            exchange_authorization_code("synthetic_code")


@pytest.mark.parametrize(
    "payload, expected_error",
    [
        (
            {"refresh_token": "synthetic_refresh_token"},
            "Missing access token",
        ),
        (
            {"access_token": "synthetic_access_token"},
            "Missing refresh token",
        ),
    ],
)
def test_incomplete_token_response(payload, expected_error):
    mock_response = httpx.Response(
        200,
        json=payload,
        request=httpx.Request("POST", TOKEN_URL),
    )

    with patch("httpx.Client.post", return_value=mock_response):
        with pytest.raises(WhoopTokenError, match=expected_error):
            exchange_authorization_code("synthetic_code")