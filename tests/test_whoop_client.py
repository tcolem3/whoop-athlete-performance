from unittest.mock import Mock

import httpx
import pytest

from app.sync import whoop_client
from app.sync.whoop_client import WhoopClient
from app.sync.whoop_exceptions import (
    WhoopAPIError,
    WhoopAuthenticationError,
    WhoopConnectionError,
    WhoopRateLimitError,
    WhoopResponseError,
)


@pytest.fixture(autouse=True)
def mock_dependencies(monkeypatch):
    monkeypatch.setattr(
        whoop_client,
        "get_valid_access_token",
        lambda: "synthetic-access-token",
    )

    sleep = Mock()
    monkeypatch.setattr(whoop_client.time, "sleep", sleep)

    return sleep


def test_successful_request():
    def handler(request):
        assert request.method == "GET"
        assert request.url.path == "/developer/v2/recovery"
        assert request.headers["Authorization"] == (
            "Bearer synthetic-access-token"
        )
        assert request.url.params["limit"] == "25"

        return httpx.Response(200, json={"records": []})

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        result = client.get("/recovery", {"limit": 25})

    assert result == {"records": []}


@pytest.mark.parametrize("status", [401, 403])
def test_authentication_failure(status):
    def handler(request):
        return httpx.Response(status)

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WhoopAuthenticationError) as error:
            client.get("/recovery")

    assert error.value.status_code == status


def test_rate_limit_retry(mock_dependencies):
    responses = iter([
        httpx.Response(429, headers={"Retry-After": "2"}),
        httpx.Response(200, json={"records": []}),
    ])

    with WhoopClient(
        transport=httpx.MockTransport(
            lambda request: next(responses)
        )
    ) as client:
        assert client.get("/recovery") == {"records": []}

    mock_dependencies.assert_called_once_with(2.0)


def test_long_rate_limit_delay(mock_dependencies):
    def handler(request):
        return httpx.Response(
            429,
            headers={"Retry-After": "120"},
        )

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WhoopRateLimitError) as error:
            client.get("/recovery")

    assert error.value.retry_after == 120
    mock_dependencies.assert_not_called()


def test_rate_limit_exhausted(mock_dependencies):
    handler = Mock(
        return_value=httpx.Response(
            429,
            headers={"Retry-After": "1"},
        )
    )

    with WhoopClient(
        max_retries=2,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(WhoopRateLimitError):
            client.get("/recovery")

    assert handler.call_count == 3
    assert mock_dependencies.call_count == 2


def test_server_error_retry(mock_dependencies):
    responses = iter([
        httpx.Response(503),
        httpx.Response(200, json={"records": []}),
    ])

    with WhoopClient(
        transport=httpx.MockTransport(
            lambda request: next(responses)
        )
    ) as client:
        assert client.get("/recovery") == {"records": []}

    mock_dependencies.assert_called_once_with(1)


def test_server_error_exhausted():
    handler = Mock(return_value=httpx.Response(503))

    with WhoopClient(
        max_retries=2,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(WhoopAPIError) as error:
            client.get("/recovery")

    assert error.value.status_code == 503
    assert handler.call_count == 3


def test_connection_failure():
    def handler(request):
        raise httpx.ConnectError(
            "Synthetic connection failure",
            request=request,
        )

    with WhoopClient(
        max_retries=1,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(WhoopConnectionError):
            client.get("/recovery")


def test_connection_retry():
    handler = Mock(side_effect=[
        httpx.ConnectError("Synthetic connection failure"),
        httpx.Response(200, json={"records": []}),
    ])

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        assert client.get("/recovery") == {"records": []}

    assert handler.call_count == 2


@pytest.mark.parametrize("status", [400, 404, 422])
def test_non_retryable_error(status):
    handler = Mock(return_value=httpx.Response(status))

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WhoopAPIError) as error:
            client.get("/recovery")

    assert error.value.status_code == status
    handler.assert_called_once()


def test_invalid_json():
    def handler(request):
        return httpx.Response(200, text="not JSON")

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WhoopResponseError):
            client.get("/recovery")


@pytest.mark.parametrize("payload", [[], "invalid", 123])
def test_invalid_response_type(payload):
    def handler(request):
        return httpx.Response(200, json=payload)

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(WhoopResponseError):
            client.get("/recovery")


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.com",
        "//example.com",
        "recovery",
        "/../recovery",
        "/test\\recovery",
    ],
)
def test_invalid_endpoint(endpoint):
    handler = Mock()

    with WhoopClient(
        transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(ValueError):
            client.get(endpoint)

    handler.assert_not_called()


def test_negative_retry_count():
    with pytest.raises(ValueError):
        WhoopClient(max_retries=-1)


def test_context_manager_closes_client():
    client = WhoopClient(
        transport=httpx.MockTransport(
            lambda request: httpx.Response(200)
        )
    )

    with client:
        assert not client.client.is_closed

    assert client.client.is_closed
