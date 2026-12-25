import secrets
import time
from threading import Lock

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse, JSONResponse

from app.database.token_store import save_tokens

from app.sync.whoop_auth import (
    generate_state,
    build_authorization_url,
    exchange_authorization_code,
    WhoopTokenError,
)


router = APIRouter(prefix="/oauth", tags=["WHOOP OAuth"])

STATE_EXPIRATION_SECONDS = 600

oauth_states: dict[str, float] = {}
state_lock = Lock()


@router.get("/login")
def login():
    now = time.monotonic()
    state = generate_state()

    with state_lock:
        # Remove expired states
        for key, expiration in list(oauth_states.items()):
            if expiration <= now:
                oauth_states.pop(key, None)

        oauth_states[state] = now + STATE_EXPIRATION_SECONDS

    response = RedirectResponse(
        build_authorization_url(state)
    )

    response.set_cookie(
        key="whoop_oauth_state",
        value=state,
        max_age=STATE_EXPIRATION_SECONDS,
        httponly=True,
        samesite="lax",
        secure=False,
    )

    return response


@router.get("/callback")
def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    cookie_state = request.cookies.get("whoop_oauth_state")

    if not state or not cookie_state:
        raise HTTPException(400, "Missing OAuth state")

    if not secrets.compare_digest(state, cookie_state):
        raise HTTPException(400, "Invalid OAuth state")

    with state_lock:
        expiration = oauth_states.pop(state, None)

    if expiration is None or expiration <= time.monotonic():
        raise HTTPException(
            400, "Invalid or expired OAuth state"
        )

    if error:
        raise HTTPException(
            400, "WHOOP authorization failed"
        )

    if not code:
        raise HTTPException(
            400, "Missing authorization code"
        )

    try:
        tokens = exchange_authorization_code(code)

    except WhoopTokenError:
        raise HTTPException(
            502, "WHOOP token exchange failed"
        ) from None

    try:
        save_tokens(tokens)

    except Exception:
        raise HTTPException(
            500, "Unable to securely store WHOOP tokens"
        ) from None

    response = JSONResponse(
        content={
            "status": "success",
            "message": "WHOOP authorization completed",
        }
    )

    response.delete_cookie("whoop_oauth_state")
    response.headers["Cache-Control"] = "no-store"

    return response