from datetime import datetime, timezone, timedelta
from threading import Lock

from app.database.token_store import (
    load_tokens,
    save_tokens,
)

from app.sync.whoop_auth import (
    refresh_access_token,
    WhoopTokenError,
)


REFRESH_BUFFER_SECONDS = 300

token_lock = Lock()


def token_needs_refresh(tokens: dict) -> bool:
    now = datetime.now(timezone.utc)

    refresh_threshold = now + timedelta(
        seconds=REFRESH_BUFFER_SECONDS
    )

    return tokens["expires_at"] <= refresh_threshold


def get_valid_access_token() -> str:
    with token_lock:
        tokens = load_tokens()

        if tokens is None:
            raise WhoopTokenError(
                "WHOOP authorization is required"
            )

        if not token_needs_refresh(tokens):
            return tokens["access_token"]

        refreshed_tokens = refresh_access_token(
            tokens["refresh_token"]
        )

        if not refreshed_tokens.get("scope"):
            refreshed_tokens["scope"] = tokens.get(
                "scope", ""
            )

        save_tokens(refreshed_tokens)

        return refreshed_tokens["access_token"]