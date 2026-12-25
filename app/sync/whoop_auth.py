import httpx
from datetime import datetime, timezone, timedelta
import secrets
from urllib.parse import urlencode

from app.config import get_settings


AUTHORIZATION_URL = "https://api.prod.whoop.com/oauth/oauth2/auth"
TOKEN_URL = "https://api.prod.whoop.com/oauth/oauth2/token"

SCOPES = [
    "read:recovery",
    "read:cycles",
    "read:sleep",
    "read:workout",
    "offline",
]


def generate_state() -> str:
    return secrets.token_urlsafe(32)


def build_authorization_url(state: str) -> str:
    settings = get_settings()

    params = {
        "client_id": settings.whoop_client_id,
        "redirect_uri": settings.whoop_redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "state": state,
    }

    return f"{AUTHORIZATION_URL}?{urlencode(params)}"

class WhoopTokenError(Exception):
    """Raised when a WHOOP token request fails."""


def exchange_authorization_code(code: str) -> dict:
    settings = get_settings()

    payload = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": settings.whoop_client_id,
        "client_secret": settings.whoop_client_secret,
        "redirect_uri": settings.whoop_redirect_uri,
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                TOKEN_URL,
                data=payload,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        raise WhoopTokenError(
            f"Token exchange failed: HTTP {exc.response.status_code}"
        ) from None

    except httpx.RequestError:
        raise WhoopTokenError(
            "Unable to connect to WHOOP"
        ) from None

    tokens = response.json()

    if not tokens.get("access_token"):
        raise WhoopTokenError("Missing access token")

    if not tokens.get("refresh_token"):
        raise WhoopTokenError("Missing refresh token")

    now = datetime.now(timezone.utc)

    tokens["obtained_at"] = now
    tokens["expires_at"] = now + timedelta(
        seconds=int(tokens["expires_in"])
    )

    return tokens

def refresh_access_token(refresh_token: str) -> dict:
    settings = get_settings()

    payload = {
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": settings.whoop_client_id,
        "client_secret": settings.whoop_client_secret,
        "scope": "offline",
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                TOKEN_URL,
                data=payload,
                headers={"Accept": "application/json"},
            )

            response.raise_for_status()

    except httpx.HTTPStatusError as exc:
        raise WhoopTokenError(
            f"Token refresh failed: HTTP {exc.response.status_code}"
        ) from None

    except httpx.RequestError:
        raise WhoopTokenError(
            "Unable to connect to WHOOP"
        ) from None

    try:
        tokens = response.json()

        if not isinstance(tokens, dict):
            raise ValueError("Invalid token response")

        if not tokens.get("access_token"):
            raise WhoopTokenError("Missing access token")

        if not tokens.get("refresh_token"):
            raise WhoopTokenError("Missing refresh token")

        expires_in = int(tokens["expires_in"])

        if expires_in <= 0:
            raise ValueError("Invalid token lifetime")

    except (ValueError, KeyError, TypeError):
        raise WhoopTokenError(
            "Invalid token refresh response"
        ) from None

    now = datetime.now(timezone.utc)

    tokens["obtained_at"] = now
    tokens["expires_at"] = now + timedelta(
        seconds=expires_in
    )

    return tokens