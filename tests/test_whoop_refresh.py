from unittest.mock import patch

import httpx
import pytest

from app.sync.whoop_auth import (
    TOKEN_URL,
    WhoopTokenError,
    refresh_access_token,
)


def make_response(status_code, payload):
    return httpx.Response(
        status_code,
        json=payload,
        request=httpx.Request("POST", TOKEN_URL),
    )


def test_successful_refresh():
    response = make_response(
        200,
        {
            "access_token": "new_access_token",
            "refresh_token": "new_refresh_token",
            "expires_in": 3600,
            "token_type": "bearer",
        },
    )

    with patch(
        "httpx.Client.post",
        return_value=response,
    ) as mock_post:
        tokens = refresh_access_token("old_refresh_token")

    assert tokens["access_token"] == "new_access_token"
    assert tokens["refresh_token"] == "new_refresh_token"

    lifetime = tokens["expires_at"] - tokens["obtained_at"]
    assert lifetime.total_seconds() == 3600

    args, kwargs = mock_post.call_args

    assert args[0] == TOKEN_URL
    assert kwargs["data"]["grant_type"] == "refresh_token"
    assert kwargs["data"]["refresh_token"] == "old_refresh_token"
    assert kwargs["data"]["scope"] == "offline"


def test_rejected_refresh_token():
    response = make_response(
        400,
        {"error": "invalid_grant"},
    )

    with patch("httpx.Client.post", return_value=response):
        with pytest.raises(WhoopTokenError, match="HTTP 400"):
            refresh_access_token("invalid_refresh_token")


def test_refresh_connection_failure():
    with patch(
        "httpx.Client.post",
        side_effect=httpx.ConnectError("Connection failed"),
    ):
        with pytest.raises(
            WhoopTokenError,
            match="Unable to connect",
        ):
            refresh_access_token("synthetic_refresh_token")


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"access_token": "synthetic_access_token"},
        {"refresh_token": "synthetic_refresh_token"},
        {
            "access_token": "synthetic_access_token",
            "refresh_token": "synthetic_refresh_token",
        },
        {
            "access_token": "synthetic_access_token",
            "refresh_token": "synthetic_refresh_token",
            "expires_in": -3600,
        },
        {
            "access_token": "synthetic_access_token",
            "refresh_token": "synthetic_refresh_token",
            "expires_in": "invalid",
        },
        [],
    ],
)
def test_invalid_refresh_response(payload):
    response = make_response(200, payload)

    with patch("httpx.Client.post", return_value=response):
        with pytest.raises(WhoopTokenError):
            refresh_access_token("synthetic_refresh_token")


def test_malformed_json_response():
    response = httpx.Response(
        200,
        content=b"not valid json",
        request=httpx.Request("POST", TOKEN_URL),
    )

    with patch("httpx.Client.post", return_value=response):
        with pytest.raises(
            WhoopTokenError,
            match="Invalid token refresh response",
        ):
            refresh_access_token("synthetic_refresh_token")