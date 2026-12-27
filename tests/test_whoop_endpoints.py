from datetime import datetime, timedelta, timezone
from unittest.mock import Mock

import pytest

from app.sync import whoop_endpoints
from app.sync.whoop_endpoints import (
    WhoopEndpoints,
    format_timestamp,
    build_query_params,
)
from app.sync.whoop_exceptions import (
    WhoopPaginationError,
    WhoopResponseError,
)


@pytest.fixture
def api_client():
    return Mock()


@pytest.fixture
def endpoints(api_client):
    return WhoopEndpoints(api_client)


def test_format_timestamp():
    value = datetime(
        2026, 1, 1, 10, 0,
        tzinfo=timezone.utc,
    )

    assert format_timestamp(value) == "2026-01-01T10:00:00Z"


def test_timestamp_timezone_conversion():
    value = datetime(
        2026, 1, 1, 10, 0,
        tzinfo=timezone(timedelta(hours=-5)),
    )

    assert format_timestamp(value) == "2026-01-01T15:00:00Z"


def test_naive_timestamp_rejected():
    with pytest.raises(ValueError):
        format_timestamp(datetime(2026, 1, 1))


def test_default_query_params():
    assert build_query_params() == {"limit": 25}


def test_date_range_query_params():
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 2, 1, tzinfo=timezone.utc)

    assert build_query_params(start, end, 10) == {
        "limit": 10,
        "start": "2026-01-01T00:00:00Z",
        "end": "2026-02-01T00:00:00Z",
    }


@pytest.mark.parametrize("limit", [0, -1, 26])
def test_invalid_page_size(limit):
    with pytest.raises(ValueError):
        build_query_params(limit=limit)


def test_invalid_date_range():
    start = datetime(2026, 2, 1, tzinfo=timezone.utc)
    end = datetime(2026, 1, 1, tzinfo=timezone.utc)

    with pytest.raises(ValueError):
        build_query_params(start, end)


def test_single_page(api_client, endpoints):
    api_client.get.return_value = {
        "records": [{"id": 1}, {"id": 2}],
        "next_token": None,
    }

    assert list(endpoints.iter_recovery()) == [
        {"id": 1},
        {"id": 2},
    ]

    api_client.get.assert_called_once_with(
        "/recovery",
        params={"limit": 25},
    )


def test_multiple_pages(api_client, endpoints):
    api_client.get.side_effect = [
        {
            "records": [{"id": 1}],
            "next_token": "page-2",
        },
        {
            "records": [{"id": 2}],
            "next_token": "page-3",
        },
        {
            "records": [{"id": 3}],
            "next_token": None,
        },
    ]

    assert list(endpoints.iter_recovery()) == [
        {"id": 1},
        {"id": 2},
        {"id": 3},
    ]

    assert api_client.get.call_count == 3

    assert api_client.get.call_args_list[1].kwargs[
        "params"
    ]["nextToken"] == "page-2"

    assert api_client.get.call_args_list[2].kwargs[
        "params"
    ]["nextToken"] == "page-3"


def test_empty_page(api_client, endpoints):
    api_client.get.return_value = {
        "records": [],
        "next_token": None,
    }

    assert list(endpoints.iter_recovery()) == []


def test_empty_intermediate_page(api_client, endpoints):
    api_client.get.side_effect = [
        {
            "records": [],
            "next_token": "next-page",
        },
        {
            "records": [{"id": 1}],
            "next_token": None,
        },
    ]

    assert list(endpoints.iter_recovery()) == [{"id": 1}]


def test_repeated_pagination_token(api_client, endpoints):
    api_client.get.side_effect = [
        {
            "records": [{"id": 1}],
            "next_token": "repeated",
        },
        {
            "records": [{"id": 2}],
            "next_token": "repeated",
        },
    ]

    with pytest.raises(WhoopPaginationError):
        list(endpoints.iter_recovery())


def test_invalid_pagination_token(api_client, endpoints):
    api_client.get.return_value = {
        "records": [],
        "next_token": 123,
    }

    with pytest.raises(WhoopPaginationError):
        list(endpoints.iter_recovery())


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"records": None},
        {"records": "invalid"},
        {"records": [123]},
    ],
)
def test_invalid_records(api_client, endpoints, payload):
    api_client.get.return_value = payload

    with pytest.raises(WhoopResponseError):
        list(endpoints.iter_recovery())


def test_maximum_page_limit(
    monkeypatch, api_client, endpoints
):
    monkeypatch.setattr(whoop_endpoints, "MAX_PAGES", 2)

    api_client.get.side_effect = [
        {
            "records": [{"id": 1}],
            "next_token": "page-2",
        },
        {
            "records": [{"id": 2}],
            "next_token": "page-3",
        },
    ]

    with pytest.raises(WhoopPaginationError):
        list(endpoints.iter_recovery())

    assert api_client.get.call_count == 2


@pytest.mark.parametrize(
    "method, expected_endpoint",
    [
        ("iter_recovery", "/recovery"),
        ("iter_cycles", "/cycle"),
        ("iter_sleep", "/activity/sleep"),
        ("iter_workouts", "/activity/workout"),
    ],
)
def test_endpoint_selection(
    api_client, endpoints, method, expected_endpoint
):
    api_client.get.return_value = {
        "records": [],
        "next_token": None,
    }

    list(getattr(endpoints, method)())

    api_client.get.assert_called_once_with(
        expected_endpoint,
        params={"limit": 25},
    )


def test_date_filters_preserved_across_pages(
    api_client, endpoints
):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    end = datetime(2026, 2, 1, tzinfo=timezone.utc)

    api_client.get.side_effect = [
        {
            "records": [{"id": 1}],
            "next_token": "page-2",
        },
        {
            "records": [{"id": 2}],
            "next_token": None,
        },
    ]

    list(endpoints.iter_recovery(start, end))

    second_page = api_client.get.call_args_list[1].kwargs[
        "params"
    ]

    assert second_page["start"] == "2026-01-01T00:00:00Z"
    assert second_page["end"] == "2026-02-01T00:00:00Z"
    assert second_page["nextToken"] == "page-2"
