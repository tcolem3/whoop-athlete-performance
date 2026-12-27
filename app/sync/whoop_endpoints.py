from collections.abc import Iterator
from datetime import datetime, timezone

from app.sync.whoop_client import WhoopClient
from app.sync.whoop_exceptions import (
    WhoopPaginationError,
    WhoopResponseError,
)


RECOVERY_ENDPOINT = "/recovery"
CYCLE_ENDPOINT = "/cycle"
SLEEP_ENDPOINT = "/activity/sleep"
WORKOUT_ENDPOINT = "/activity/workout"

DEFAULT_PAGE_SIZE = 25
MAX_PAGES = 10000


def format_timestamp(value: datetime) -> str:
    """Convert an aware datetime to a UTC API timestamp."""

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include a timezone.")

    return (
        value.astimezone(timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def build_query_params(
    start: datetime | None = None,
    end: datetime | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """Build and validate collection query parameters."""

    if not 1 <= limit <= DEFAULT_PAGE_SIZE:
        raise ValueError(
            f"Limit must be between 1 and {DEFAULT_PAGE_SIZE}."
        )

    params = {"limit": limit}

    if start is not None:
        params["start"] = format_timestamp(start)

    if end is not None:
        params["end"] = format_timestamp(end)

    if start is not None and end is not None:
        if start >= end:
            raise ValueError("Start must be earlier than end.")

    return params


class WhoopEndpoints:
    """Collection retrieval and pagination for WHOOP data."""

    def __init__(self, client: WhoopClient):
        self.client = client

    def iter_records(
        self,
        endpoint: str,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = DEFAULT_PAGE_SIZE,
    ) -> Iterator[dict]:
        """Yield records across all available API pages."""

        params = build_query_params(start, end, limit)
        seen_tokens = set()

        for _ in range(MAX_PAGES):
            payload = self.client.get(
                endpoint,
                params=params.copy(),
            )

            records = payload.get("records")

            if not isinstance(records, list):
                raise WhoopResponseError(
                    "Response is missing a valid records list."
                )

            if not all(isinstance(record, dict) for record in records):
                raise WhoopResponseError(
                    "Response contains an invalid record."
                )

            next_token = payload.get("next_token")

            if next_token is not None:
                if not isinstance(next_token, str):
                    raise WhoopPaginationError(
                        "Invalid pagination token."
                    )

                if next_token and next_token in seen_tokens:
                    raise WhoopPaginationError(
                        "Repeated pagination token detected."
                    )

            yield from records

            if not next_token:
                return

            seen_tokens.add(next_token)
            params["nextToken"] = next_token

        raise WhoopPaginationError(
            "Maximum pagination limit exceeded."
        )

    def iter_recovery(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Iterator[dict]:
        return self.iter_records(
            RECOVERY_ENDPOINT, start, end
        )

    def iter_cycles(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Iterator[dict]:
        return self.iter_records(
            CYCLE_ENDPOINT, start, end
        )

    def iter_sleep(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Iterator[dict]:
        return self.iter_records(
            SLEEP_ENDPOINT, start, end
        )

    def iter_workouts(
        self,
        start: datetime | None = None,
        end: datetime | None = None,
    ) -> Iterator[dict]:
        return self.iter_records(
            WORKOUT_ENDPOINT, start, end
        )
