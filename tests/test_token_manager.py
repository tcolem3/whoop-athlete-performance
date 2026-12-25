from datetime import datetime, timezone, timedelta
from unittest.mock import patch

import pytest

from app.sync.token_manager import (
    token_needs_refresh,
    get_valid_access_token,
)

from app.sync.whoop_auth import WhoopTokenError


def make_tokens(seconds_remaining):
    now = datetime.now(timezone.utc)

    return {
        "access_token": "synthetic_access_token",
        "refresh_token": "synthetic_refresh_token",
        "token_type": "bearer",
        "scope": "read:recovery offline",
        "obtained_at": now,
        "expires_at": now + timedelta(
            seconds=seconds_remaining
        ),
    }


@pytest.mark.parametrize(
    "seconds_remaining, expected",
    [
        (3600, False),
        (600, False),
        (240, True),
        (0, True),
        (-600, True),
    ],
)
def test_token_expiration(seconds_remaining, expected):
    tokens = make_tokens(seconds_remaining)

    assert token_needs_refresh(tokens) is expected


@patch("app.sync.token_manager.refresh_access_token")
@patch("app.sync.token_manager.load_tokens")
def test_valid_token(mock_load, mock_refresh):
    mock_load.return_value = make_tokens(3600)

    result = get_valid_access_token()

    assert result == "synthetic_access_token"
    mock_refresh.assert_not_called()


@patch("app.sync.token_manager.save_tokens")
@patch("app.sync.token_manager.refresh_access_token")
@patch("app.sync.token_manager.load_tokens")
def test_expired_token(mock_load, mock_refresh, mock_save):
    mock_load.return_value = make_tokens(-600)

    refreshed = make_tokens(3600)
    refreshed["access_token"] = "new_access_token"
    refreshed["refresh_token"] = "new_refresh_token"

    mock_refresh.return_value = refreshed

    result = get_valid_access_token()

    assert result == "new_access_token"

    mock_refresh.assert_called_once_with(
        "synthetic_refresh_token"
    )

    mock_save.assert_called_once_with(refreshed)


@patch("app.sync.token_manager.load_tokens")
def test_missing_tokens(mock_load):
    mock_load.return_value = None

    with pytest.raises(
        WhoopTokenError,
        match="WHOOP authorization is required",
    ):
        get_valid_access_token()


@patch("app.sync.token_manager.save_tokens")
@patch("app.sync.token_manager.refresh_access_token")
@patch("app.sync.token_manager.load_tokens")
def test_failed_refresh(mock_load, mock_refresh, mock_save):
    mock_load.return_value = make_tokens(-600)

    mock_refresh.side_effect = WhoopTokenError(
        "Token refresh failed"
    )

    with pytest.raises(
        WhoopTokenError,
        match="Token refresh failed",
    ):
        get_valid_access_token()

    mock_save.assert_not_called()


@patch("app.sync.token_manager.save_tokens")
@patch("app.sync.token_manager.refresh_access_token")
@patch("app.sync.token_manager.load_tokens")
def test_preserve_scope(mock_load, mock_refresh, mock_save):
    original = make_tokens(-600)
    mock_load.return_value = original

    refreshed = make_tokens(3600)
    refreshed.pop("scope")

    mock_refresh.return_value = refreshed

    get_valid_access_token()

    assert refreshed["scope"] == original["scope"]
    mock_save.assert_called_once_with(refreshed)