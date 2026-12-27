class WhoopAPIError(Exception):
    """Base exception for WHOOP API errors."""

    def __init__(
        self,
        message: str,
        status_code: int | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code


class WhoopAuthenticationError(WhoopAPIError):
    """Authentication or authorization failed."""


class WhoopRateLimitError(WhoopAPIError):
    """WHOOP API rate limit was exceeded."""

    def __init__(
        self,
        message: str,
        retry_after: float | None = None,
    ):
        super().__init__(message, status_code=429)
        self.retry_after = retry_after


class WhoopConnectionError(WhoopAPIError):
    """A network or connection failure occurred."""


class WhoopResponseError(WhoopAPIError):
    """WHOOP returned an invalid or unexpected response."""


class WhoopPaginationError(WhoopAPIError):
    """Pagination could not safely continue."""
