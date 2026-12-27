import math
import time

import httpx

from app.sync.token_manager import get_valid_access_token
from app.sync.whoop_exceptions import (
    WhoopAPIError,
    WhoopAuthenticationError,
    WhoopConnectionError,
    WhoopRateLimitError,
    WhoopResponseError,
)


BASE_URL = "https://api.prod.whoop.com/developer/v2"

DEFAULT_TIMEOUT = 15.0
DEFAULT_MAX_RETRIES = 3
MAX_RETRY_DELAY = 60.0


class WhoopClient:
    """Authenticated HTTP client for the WHOOP API."""

    def __init__(
        self,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
    ):
        if max_retries < 0:
            raise ValueError("max_retries cannot be negative")

        self.max_retries = max_retries

        self.client = httpx.Client(
            base_url=BASE_URL,
            timeout=timeout,
            transport=transport,
            headers={"Accept": "application/json"},
            follow_redirects=False,
        )

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    @staticmethod
    def _get_retry_delay(
        response: httpx.Response,
        attempt: int,
    ) -> float:
        retry_after = response.headers.get("Retry-After")

        if retry_after:
            try:
                delay = float(retry_after)

                if math.isfinite(delay) and delay >= 0:
                    return delay

            except ValueError:
                pass

        return min(2 ** attempt, MAX_RETRY_DELAY)

    def get(
        self,
        endpoint: str,
        params: dict | None = None,
    ) -> dict:
        """Execute an authenticated GET request."""

        if (
            not endpoint.startswith("/")
            or endpoint.startswith("//")
            or "\\" in endpoint
            or "://" in endpoint
            or ".." in endpoint.split("/")
        ):
            raise ValueError("Invalid API endpoint")

        for attempt in range(self.max_retries + 1):
            access_token = get_valid_access_token()

            try:
                response = self.client.get(
                    endpoint,
                    params=params,
                    headers={
                        "Authorization": f"Bearer {access_token}"
                    },
                )

            except httpx.RequestError:
                if attempt == self.max_retries:
                    raise WhoopConnectionError(
                        "Unable to connect to the WHOOP API."
                    ) from None

                time.sleep(min(2 ** attempt, MAX_RETRY_DELAY))
                continue

            status = response.status_code

            if status in (401, 403):
                raise WhoopAuthenticationError(
                    "WHOOP rejected the API credentials.",
                    status_code=status,
                )

            if status == 429:
                delay = self._get_retry_delay(
                    response, attempt
                )

                if (
                    attempt == self.max_retries
                    or delay > MAX_RETRY_DELAY
                ):
                    raise WhoopRateLimitError(
                        "WHOOP API rate limit exceeded.",
                        retry_after=delay,
                    )

                time.sleep(delay)
                continue

            if status in (500, 502, 503, 504):
                if attempt == self.max_retries:
                    raise WhoopAPIError(
                        "WHOOP API server error.",
                        status_code=status,
                    )

                time.sleep(min(2 ** attempt, MAX_RETRY_DELAY))
                continue

            if not response.is_success:
                raise WhoopAPIError(
                    f"WHOOP API request failed ({status}).",
                    status_code=status,
                )

            try:
                payload = response.json()

            except ValueError:
                raise WhoopResponseError(
                    "WHOOP returned invalid JSON."
                ) from None

            if not isinstance(payload, dict):
                raise WhoopResponseError(
                    "WHOOP returned an unexpected response type."
                )

            return payload

        raise WhoopAPIError("WHOOP API retry limit exceeded.")
