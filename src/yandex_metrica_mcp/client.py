"""Async HTTP client for Yandex Metrica read-only Management and Reporting APIs."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx

DEFAULT_API_URL = "https://api-metrika.yandex.net"
STAT_OFFSET_START = 1
MAX_REPORT_LIMIT = 100_000


class YandexMetricaError(RuntimeError):
    """Raised when Yandex Metrica returns an API error or invalid response."""


@dataclass(frozen=True)
class MetricaSettings:
    """Connection settings for Yandex Metrica API requests."""

    token: str
    client_login: str | None = None
    api_url: str = DEFAULT_API_URL
    request_timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls) -> MetricaSettings:
        """Build settings from environment variables."""
        token = os.getenv("YANDEX_METRICA_TOKEN", "").strip()
        if not token:
            raise YandexMetricaError("YANDEX_METRICA_TOKEN environment variable is required.")

        raw_login = os.getenv("YANDEX_CLIENT_LOGIN", "").strip()
        client_login = raw_login or None
        api_url = os.getenv("YANDEX_METRICA_API_URL", DEFAULT_API_URL).strip().rstrip("/")
        return cls(
            token=token,
            client_login=client_login,
            api_url=api_url or DEFAULT_API_URL,
        )


def _raise_if_api_error(payload: dict[str, Any]) -> None:
    """Raise YandexMetricaError when a JSON response contains Metrica error fields."""
    errors = payload.get("errors")
    if isinstance(errors, list) and errors:
        first_error = errors[0]
        if isinstance(first_error, dict):
            error_type = first_error.get("error_type", "api_error")
            message = first_error.get("message") or payload.get("message") or str(first_error)
            raise YandexMetricaError(f"Yandex Metrica API error ({error_type}): {message}")
        raise YandexMetricaError(f"Yandex Metrica API error: {first_error}")
    if "error" in payload and payload["error"]:
        raise YandexMetricaError(f"Yandex Metrica API error: {payload['error']}")
    if "code" in payload and "message" in payload:
        raise YandexMetricaError(
            f"Yandex Metrica API error {payload['code']}: {payload['message']}"
        )


def _build_goal_metrics(goal_ids: list[int] | None) -> list[tuple[str, str]]:
    """Return (metric_api_name, output_key) pairs for optional goal IDs."""
    if not goal_ids:
        return []
    pairs: list[tuple[str, str]] = []
    for goal_id in goal_ids:
        if goal_id <= 0:
            raise ValueError(f"goal_id must be positive, got {goal_id}.")
        pairs.append((f"ym:s:goal{goal_id}reaches", f"goal_{goal_id}_reaches"))
    return pairs


def _format_stat_rows(
    raw_rows: list[dict[str, Any]],
    dimension_keys: list[str],
    metric_keys: list[str],
) -> list[dict[str, Any]]:
    """Convert Metrica Reporting API rows into flat dictionaries with readable keys."""
    formatted_rows: list[dict[str, Any]] = []
    for row in raw_rows:
        item: dict[str, Any] = {}
        dimensions = row.get("dimensions", [])
        for index, key in enumerate(dimension_keys):
            if index < len(dimensions) and isinstance(dimensions[index], dict):
                item[key] = dimensions[index].get("name")
            else:
                item[key] = None

        metrics = row.get("metrics", [])
        for index, key in enumerate(metric_keys):
            item[key] = metrics[index] if index < len(metrics) else None
        formatted_rows.append(item)
    return formatted_rows


class YandexMetricaClient:
    """Thin async client for Yandex Metrica read-only endpoints."""

    def __init__(
        self, settings: MetricaSettings, http_client: httpx.AsyncClient | None = None
    ) -> None:
        self._settings = settings
        self._external_client = http_client

    async def get_counters(self) -> list[dict[str, Any]]:
        """Load all Metrica counters available for the configured token."""
        url = f"{self._settings.api_url}/management/v1/counters"
        per_page = 1000
        offset = STAT_OFFSET_START
        all_counters: list[dict[str, Any]] = []

        while True:
            payload = await self._get_json(url, params={"per_page": per_page, "offset": offset})
            counters = payload.get("counters", [])
            if not isinstance(counters, list) or not counters:
                break
            all_counters.extend(counters)
            total_rows = int(payload.get("rows") or 0)
            if len(counters) < per_page or (total_rows > 0 and len(all_counters) >= total_rows):
                break
            offset += len(counters)

        return all_counters

    async def get_goals(self, counter_id: int) -> list[dict[str, Any]]:
        """Load conversion goals configured for a Metrica counter."""
        if counter_id <= 0:
            raise ValueError("counter_id must be a positive integer.")

        url = f"{self._settings.api_url}/management/v1/counter/{counter_id}/goals"
        payload = await self._get_json(url)
        goals = payload.get("goals", [])
        return list(goals) if isinstance(goals, list) else []

    async def get_daily_stats(
        self,
        counter_id: int,
        start_date: date,
        end_date: date,
        goal_ids: list[int] | None = None,
    ) -> list[dict[str, Any]]:
        """Load daily visits, users, average visit duration, and optional goal reaches."""
        metrics = [
            ("ym:s:visits", "visits"),
            ("ym:s:users", "users"),
            ("ym:s:avgVisitDurationSeconds", "avg_visit_duration_seconds"),
            *_build_goal_metrics(goal_ids),
        ]
        return await self._load_report(
            counter_id=counter_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=[("ym:s:date", "date")],
            metrics=metrics,
            accuracy="full",
            limit=MAX_REPORT_LIMIT,
            paginate_all=True,
        )

    async def get_sources_report(
        self,
        counter_id: int,
        start_date: date,
        end_date: date,
        goal_ids: list[int] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Load traffic and conversion stats grouped by traffic source and UTM tags."""
        dimensions = [
            ("ym:s:lastTrafficSource", "traffic_source"),
            ("ym:s:UTMSource", "utm_source"),
            ("ym:s:UTMMedium", "utm_medium"),
            ("ym:s:UTMCampaign", "utm_campaign"),
        ]
        metrics = [
            ("ym:s:visits", "visits"),
            ("ym:s:users", "users"),
            ("ym:s:bounceRate", "bounce_rate"),
            ("ym:s:pageDepth", "page_depth"),
            ("ym:s:avgVisitDurationSeconds", "avg_visit_duration_seconds"),
            *_build_goal_metrics(goal_ids),
        ]
        return await self._load_report(
            counter_id=counter_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=dimensions,
            metrics=metrics,
            accuracy="medium",
            limit=limit,
            paginate_all=False,
        )

    async def get_pages_report(
        self,
        counter_id: int,
        start_date: date,
        end_date: date,
        goal_ids: list[int] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Load traffic and engagement stats grouped by landing page URL."""
        metrics = [
            ("ym:s:visits", "visits"),
            ("ym:s:bounceRate", "bounce_rate"),
            ("ym:s:pageDepth", "page_depth"),
            ("ym:s:avgVisitDurationSeconds", "avg_visit_duration_seconds"),
            *_build_goal_metrics(goal_ids),
        ]
        return await self._load_report(
            counter_id=counter_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=[("ym:s:startURL", "landing_url")],
            metrics=metrics,
            accuracy="medium",
            limit=limit,
            paginate_all=False,
        )

    async def get_tech_report(
        self,
        counter_id: int,
        start_date: date,
        end_date: date,
        goal_ids: list[int] | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Load traffic and engagement stats grouped by device category."""
        metrics = [
            ("ym:s:visits", "visits"),
            ("ym:s:users", "users"),
            ("ym:s:bounceRate", "bounce_rate"),
            ("ym:s:avgVisitDurationSeconds", "avg_visit_duration_seconds"),
            *_build_goal_metrics(goal_ids),
        ]
        return await self._load_report(
            counter_id=counter_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=[("ym:s:deviceCategory", "device_category")],
            metrics=metrics,
            accuracy="medium",
            limit=limit,
            paginate_all=False,
        )

    async def get_goal_visits(
        self,
        counter_id: int,
        goal_id: int,
        start_date: date,
        end_date: date,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """Load individual visits that reached a specific goal (with UTM content)."""
        if goal_id <= 0:
            raise ValueError("goal_id must be a positive integer.")

        dimensions = [
            ("ym:s:dateTime", "visited_at"),
            ("ym:s:clientID", "client_id"),
            ("ym:s:UTMContent", "utm_content"),
        ]
        return await self._load_report(
            counter_id=counter_id,
            start_date=start_date,
            end_date=end_date,
            dimensions=dimensions,
            metrics=[("ym:s:visits", "visits")],
            accuracy="medium",
            limit=limit,
            paginate_all=False,
            filters=f"(ym:s:goal{goal_id}reaches>0)",
        )

    def _build_headers(self) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self._settings.token}"}
        if self._settings.client_login:
            headers["Client-Login"] = self._settings.client_login
        return headers

    async def _get_json(
        self,
        url: str,
        params: dict[str, Any] | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> dict[str, Any]:
        """Send a GET request and return parsed JSON after checking for API errors."""
        headers = self._build_headers()
        active_client = http_client or self._external_client
        try:
            if active_client is not None:
                response = await active_client.get(url, params=params, headers=headers)
            else:
                timeout = self._settings.request_timeout_seconds
                async with httpx.AsyncClient(timeout=timeout) as client:
                    response = await client.get(url, params=params, headers=headers)
        except httpx.HTTPError as error:
            raise YandexMetricaError(f"Network error calling {url}: {error}") from error

        return self._parse_json_response(response, url)

    def _parse_json_response(self, response: httpx.Response, url: str) -> dict[str, Any]:
        """Parse a Metrica JSON response and raise YandexMetricaError on errors."""
        try:
            payload = response.json()
        except ValueError as error:
            if response.is_error:
                raise YandexMetricaError(
                    f"HTTP {response.status_code} from {url}: {response.text[:200]}"
                ) from error
            raise YandexMetricaError(f"Unexpected non-JSON response from {url}") from error

        if isinstance(payload, dict):
            _raise_if_api_error(payload)
        if response.is_error:
            raise YandexMetricaError(f"HTTP {response.status_code} from {url}")
        if not isinstance(payload, dict):
            raise YandexMetricaError(f"Expected JSON object from {url}")
        return payload

    def _validate_report_inputs(
        self, counter_id: int, start_date: date, end_date: date, limit: int
    ) -> None:
        if counter_id <= 0:
            raise ValueError("counter_id must be a positive integer.")
        if end_date < start_date:
            raise ValueError("end_date must be on or after start_date.")
        if limit <= 0 or limit > MAX_REPORT_LIMIT:
            raise ValueError(f"limit must be between 1 and {MAX_REPORT_LIMIT}.")

    async def _load_report(
        self,
        counter_id: int,
        start_date: date,
        end_date: date,
        dimensions: list[tuple[str, str]],
        metrics: list[tuple[str, str]],
        accuracy: str,
        limit: int,
        paginate_all: bool,
        filters: str | None = None,
    ) -> list[dict[str, Any]]:
        """Validate inputs, query /stat/v1/data (with 1-based offset), and format rows."""
        self._validate_report_inputs(counter_id, start_date, end_date, limit)

        dimension_api_names = [api_name for api_name, _ in dimensions]
        dimension_keys = [output_key for _, output_key in dimensions]
        metric_api_names = [api_name for api_name, _ in metrics]
        metric_keys = [output_key for _, output_key in metrics]

        base_params: dict[str, Any] = {
            "ids": str(counter_id),
            "date1": start_date.isoformat(),
            "date2": end_date.isoformat(),
            "dimensions": ",".join(dimension_api_names),
            "metrics": ",".join(metric_api_names),
            "accuracy": accuracy,
            "limit": limit,
        }
        if filters:
            base_params["filters"] = filters

        raw_rows = await self._load_stat_pages(base_params, limit, paginate_all)
        return _format_stat_rows(raw_rows, dimension_keys, metric_keys)

    async def _load_stat_pages(
        self, base_params: dict[str, Any], limit: int, paginate_all: bool
    ) -> list[dict[str, Any]]:
        """Load one or all pages from /stat/v1/data using 1-based offsets."""
        if self._external_client is not None:
            return await self._load_stat_pages_with_client(
                self._external_client, base_params, limit, paginate_all
            )

        timeout = self._settings.request_timeout_seconds
        async with httpx.AsyncClient(timeout=timeout) as client:
            return await self._load_stat_pages_with_client(
                client, base_params, limit, paginate_all
            )

    async def _load_stat_pages_with_client(
        self,
        client: httpx.AsyncClient,
        base_params: dict[str, Any],
        limit: int,
        paginate_all: bool,
    ) -> list[dict[str, Any]]:
        url = f"{self._settings.api_url}/stat/v1/data"
        all_rows: list[dict[str, Any]] = []
        offset = STAT_OFFSET_START

        while True:
            page_params = {**base_params, "offset": offset}
            payload = await self._get_json(url, params=page_params, http_client=client)
            rows = payload.get("data", [])
            if not isinstance(rows, list) or not rows:
                break

            all_rows.extend(rows)
            if not paginate_all:
                break

            total_rows = int(payload.get("total_rows") or 0)
            if len(rows) < limit or len(all_rows) >= total_rows:
                break
            offset += len(rows)

        return all_rows
