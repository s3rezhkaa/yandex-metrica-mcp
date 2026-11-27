"""Unit tests for the Yandex Metrica MCP client and server."""

from __future__ import annotations

from datetime import date
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from yandex_metrica_mcp.client import (
    MAX_REPORT_LIMIT,
    MetricaSettings,
    YandexMetricaClient,
    YandexMetricaError,
)
from yandex_metrica_mcp.server import (
    _parse_iso_date,
    get_counters,
    get_daily_stats,
    get_goal_visits,
    get_goals,
    get_pages_report,
    get_sources_report,
    get_tech_report,
)


def _make_settings(client_login: str | None = "test-login") -> MetricaSettings:
    return MetricaSettings(
        token="test-token",
        client_login=client_login,
        api_url="https://api-metrika.test",
    )


def test_settings_from_env_validates_required_vars(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("YANDEX_METRICA_TOKEN", raising=False)
    with pytest.raises(YandexMetricaError, match="YANDEX_METRICA_TOKEN"):
        MetricaSettings.from_env()

    monkeypatch.setenv("YANDEX_METRICA_TOKEN", "my-token")
    monkeypatch.delenv("YANDEX_CLIENT_LOGIN", raising=False)
    monkeypatch.setenv("YANDEX_METRICA_API_URL", "http://localhost:8092/")
    settings = MetricaSettings.from_env()
    assert settings.token == "my-token"
    assert settings.client_login is None
    assert settings.api_url == "http://localhost:8092"


async def test_get_counters_and_goals_send_auth_headers_and_omit_empty_login() -> None:
    captured_headers: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers.update(dict(request.headers))
        if request.url.path == "/management/v1/counters":
            return httpx.Response(200, json={"counters": [{"id": 1001, "name": "Main Site"}]})
        if request.url.path == "/management/v1/counter/1001/goals":
            return httpx.Response(200, json={"goals": [{"id": 5001, "name": "Purchase"}]})
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        counters = await client.get_counters()
        goals = await client.get_goals(1001)

    assert counters == [{"id": 1001, "name": "Main Site"}]
    assert goals == [{"id": 5001, "name": "Purchase"}]
    assert captured_headers["authorization"] == "Bearer test-token"
    assert captured_headers["client-login"] == "test-login"

    headers_without_login: dict[str, str] = {}

    def no_login_handler(request: httpx.Request) -> httpx.Response:
        headers_without_login.update(dict(request.headers))
        return httpx.Response(200, json={"counters": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(no_login_handler)) as http_client:
        client = YandexMetricaClient(_make_settings(client_login=None), http_client=http_client)
        await client.get_counters()

    assert "client-login" not in headers_without_login


async def test_get_goals_validates_counter_id() -> None:
    client = YandexMetricaClient(_make_settings())
    with pytest.raises(ValueError, match="counter_id"):
        await client.get_goals(0)


async def test_get_daily_stats_sends_full_accuracy_and_goal_metrics() -> None:
    captured_params: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_params.update(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "total_rows": None,
                "data": [
                    {"dimensions": [{"name": "2026-11-01"}], "metrics": [150, 120, 62, 5]},
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        rows = await client.get_daily_stats(
            counter_id=1001,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 2),
            goal_ids=[5001],
        )

    assert captured_params["accuracy"] == "full"
    assert captured_params["limit"] == str(MAX_REPORT_LIMIT)
    assert captured_params["dimensions"] == "ym:s:date"
    assert "ym:s:goal5001reaches" in captured_params["metrics"]
    assert rows == [
        {
            "date": "2026-11-01",
            "visits": 150,
            "users": 120,
            "avg_visit_duration_seconds": 62,
            "goal_5001_reaches": 5,
        }
    ]


async def test_load_report_paginates_with_one_based_offset_and_respects_paginate_all() -> None:
    offsets: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        offsets.append(request.url.params["offset"])
        if request.url.params["offset"] == "1":
            return httpx.Response(
                200,
                json={
                    "total_rows": 2,
                    "data": [{"dimensions": [{"name": "2026-11-01"}], "metrics": [100, 80, 55]}],
                },
            )
        return httpx.Response(
            200,
            json={
                "total_rows": 2,
                "data": [{"dimensions": [{"name": "2026-11-02"}], "metrics": [120, 95, 60]}],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        all_rows = await client._load_report(
            counter_id=1001,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 2),
            dimensions=[("ym:s:date", "date")],
            metrics=[
                ("ym:s:visits", "visits"),
                ("ym:s:users", "users"),
                ("ym:s:avgVisitDurationSeconds", "avg_visit_duration_seconds"),
            ],
            accuracy="full",
            limit=1,
            paginate_all=True,
        )
        single_page_rows = await client._load_report(
            counter_id=1001,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 2),
            dimensions=[("ym:s:date", "date")],
            metrics=[("ym:s:visits", "visits")],
            accuracy="medium",
            limit=1,
            paginate_all=False,
        )

    assert offsets == ["1", "2", "1"]
    assert len(all_rows) == 2
    assert len(single_page_rows) == 1


async def test_reports_include_goal_metrics_and_goal_filter() -> None:
    captured_queries: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_queries.append(dict(request.url.params))
        return httpx.Response(
            200,
            json={
                "total_rows": 1,
                "data": [
                    {
                        "dimensions": [
                            {"name": "Search engine"},
                            {"name": "yandex"},
                            {"name": "cpc"},
                            {"name": "brand"},
                        ],
                        "metrics": [50, 40, 12.5, 3.2, 75, 4],
                    }
                ],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        sources = await client.get_sources_report(
            counter_id=1001,
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 7),
            goal_ids=[900001],
        )
        await client.get_pages_report(1001, date(2026, 11, 1), date(2026, 11, 7))
        await client.get_tech_report(1001, date(2026, 11, 1), date(2026, 11, 7))
        await client.get_goal_visits(1001, 900001, date(2026, 11, 1), date(2026, 11, 7))

    assert sources[0]["goal_900001_reaches"] == 4
    assert "ym:s:goal900001reaches" in captured_queries[0]["metrics"]
    assert captured_queries[1]["dimensions"] == "ym:s:startURL"
    assert captured_queries[2]["dimensions"] == "ym:s:deviceCategory"
    assert captured_queries[3]["filters"] == "(ym:s:goal900001reaches>0)"


async def test_report_validation_bounds() -> None:
    client = YandexMetricaClient(_make_settings())

    with pytest.raises(ValueError, match="counter_id"):
        await client.get_daily_stats(0, date(2026, 11, 1), date(2026, 11, 2))
    with pytest.raises(ValueError, match="end_date"):
        await client.get_daily_stats(1001, date(2026, 11, 10), date(2026, 11, 1))
    with pytest.raises(ValueError, match="limit"):
        await client.get_sources_report(1001, date(2026, 11, 1), date(2026, 11, 2), limit=0)
    with pytest.raises(ValueError, match="limit"):
        await client.get_sources_report(
            1001, date(2026, 11, 1), date(2026, 11, 2), limit=MAX_REPORT_LIMIT + 1
        )
    with pytest.raises(ValueError, match="goal_id"):
        await client.get_daily_stats(1001, date(2026, 11, 1), date(2026, 11, 2), goal_ids=[0])
    with pytest.raises(ValueError, match="goal_id"):
        await client.get_goal_visits(1001, -5, date(2026, 11, 1), date(2026, 11, 2))


@pytest.mark.parametrize(
    ("status", "body", "match"),
    [
        (400, {"errors": [{"error_type": "query_error", "message": "Too complex"}]}, "Too complex"),
        (400, {"errors": ["bad token"]}, "bad token"),
        (403, {"code": 403, "message": "Access denied"}, "403: Access denied"),
        (200, {"error": "legacy_error"}, "legacy_error"),
        (500, {}, "HTTP 500"),
    ],
)
async def test_error_response_variants(
    status: int, body: dict[str, Any], match: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=body)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        with pytest.raises(YandexMetricaError, match=match):
            await client.get_counters()


async def test_non_json_and_network_errors() -> None:
    def html_502_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502, text="<html>Bad Gateway</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(html_502_handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        with pytest.raises(YandexMetricaError, match="HTTP 502"):
            await client.get_counters()

    def list_json_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(list_json_handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        with pytest.raises(YandexMetricaError, match="Expected JSON object"):
            await client.get_counters()

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as http_client:
        client = YandexMetricaClient(_make_settings(), http_client=http_client)
        with pytest.raises(YandexMetricaError, match="Network error"):
            await client.get_counters()


async def test_server_date_validation_and_all_tool_wrappers() -> None:
    with pytest.raises(ValueError, match="start_date must be in YYYY-MM-DD format"):
        _parse_iso_date("01-11-2026", "start_date")
    with pytest.raises(ValueError, match="end_date must be in YYYY-MM-DD format"):
        _parse_iso_date("not-a-date", "end_date")

    mock_client = AsyncMock()
    mock_client.get_counters.return_value = [{"id": 1001}]
    mock_client.get_goals.return_value = [{"id": 5001}]
    mock_client.get_daily_stats.return_value = [{"visits": 10}]
    mock_client.get_sources_report.return_value = [{"traffic_source": "Direct"}]
    mock_client.get_pages_report.return_value = [{"landing_url": "/"}]
    mock_client.get_tech_report.return_value = [{"device_category": "desktop"}]
    mock_client.get_goal_visits.return_value = [{"client_id": "c1"}]

    with patch("yandex_metrica_mcp.server._build_client", return_value=mock_client):
        assert await get_counters() == [{"id": 1001}]
        assert await get_goals(1001) == [{"id": 5001}]
        assert await get_daily_stats(1001, "2026-11-01", "2026-11-02", goal_ids=[5001]) == [
            {"visits": 10}
        ]
        assert await get_sources_report(1001, "2026-11-01", "2026-11-02", limit=50) == [
            {"traffic_source": "Direct"}
        ]
        assert await get_pages_report(1001, "2026-11-01", "2026-11-02") == [{"landing_url": "/"}]
        assert await get_tech_report(1001, "2026-11-01", "2026-11-02") == [
            {"device_category": "desktop"}
        ]
        assert await get_goal_visits(1001, 5001, "2026-11-01", "2026-11-02") == [
            {"client_id": "c1"}
        ]

    mock_client.get_daily_stats.assert_awaited_once_with(
        counter_id=1001,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 2),
        goal_ids=[5001],
    )
    mock_client.get_sources_report.assert_awaited_once_with(
        counter_id=1001,
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 2),
        goal_ids=None,
        limit=50,
    )
