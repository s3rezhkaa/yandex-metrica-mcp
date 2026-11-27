"""MCP server exposing read-only Yandex Metrica tools."""

from __future__ import annotations

from datetime import date
from typing import Any

from mcp.server.mcpserver import MCPServer

from yandex_metrica_mcp.client import MetricaSettings, YandexMetricaClient

mcp = MCPServer("yandex-metrica")


def _build_client() -> YandexMetricaClient:
    return YandexMetricaClient(MetricaSettings.from_env())


def _parse_iso_date(raw_date: str, field_name: str) -> date:
    """Parse a YYYY-MM-DD date string with a clear field-specific error."""
    try:
        return date.fromisoformat(raw_date)
    except ValueError as error:
        raise ValueError(f"{field_name} must be in YYYY-MM-DD format, got {raw_date!r}.") from error


@mcp.tool()
async def get_counters() -> list[dict[str, Any]]:
    """List Yandex Metrica counters available for the configured OAuth token."""
    client = _build_client()
    return await client.get_counters()


@mcp.tool()
async def get_goals(counter_id: int) -> list[dict[str, Any]]:
    """List conversion goals configured for a Yandex Metrica counter.

    Args:
        counter_id: Yandex Metrica counter ID.
    """
    client = _build_client()
    return await client.get_goals(counter_id=counter_id)


@mcp.tool()
async def get_daily_stats(
    counter_id: int,
    start_date: str,
    end_date: str,
    goal_ids: list[int] | None = None,
) -> list[dict[str, Any]]:
    """Load daily visits, users, average visit duration, and goal reaches for a counter.

    Args:
        counter_id: Yandex Metrica counter ID.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        goal_ids: Optional list of Metrica goal IDs to include reach counts.
    """
    client = _build_client()
    return await client.get_daily_stats(
        counter_id=counter_id,
        start_date=_parse_iso_date(start_date, "start_date"),
        end_date=_parse_iso_date(end_date, "end_date"),
        goal_ids=goal_ids,
    )


@mcp.tool()
async def get_sources_report(
    counter_id: int,
    start_date: str,
    end_date: str,
    goal_ids: list[int] | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Load traffic and engagement stats grouped by traffic source and UTM tags.

    Args:
        counter_id: Yandex Metrica counter ID.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        goal_ids: Optional list of Metrica goal IDs to include reach counts.
        limit: Maximum number of rows to return (1 to 100000).
    """
    client = _build_client()
    return await client.get_sources_report(
        counter_id=counter_id,
        start_date=_parse_iso_date(start_date, "start_date"),
        end_date=_parse_iso_date(end_date, "end_date"),
        goal_ids=goal_ids,
        limit=limit,
    )


@mcp.tool()
async def get_pages_report(
    counter_id: int,
    start_date: str,
    end_date: str,
    goal_ids: list[int] | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Load traffic and engagement stats grouped by landing page URL.

    Args:
        counter_id: Yandex Metrica counter ID.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        goal_ids: Optional list of Metrica goal IDs to include reach counts.
        limit: Maximum number of rows to return (1 to 100000).
    """
    client = _build_client()
    return await client.get_pages_report(
        counter_id=counter_id,
        start_date=_parse_iso_date(start_date, "start_date"),
        end_date=_parse_iso_date(end_date, "end_date"),
        goal_ids=goal_ids,
        limit=limit,
    )


@mcp.tool()
async def get_tech_report(
    counter_id: int,
    start_date: str,
    end_date: str,
    goal_ids: list[int] | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Load traffic and engagement stats grouped by device category.

    Args:
        counter_id: Yandex Metrica counter ID.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        goal_ids: Optional list of Metrica goal IDs to include reach counts.
        limit: Maximum number of rows to return (1 to 100000).
    """
    client = _build_client()
    return await client.get_tech_report(
        counter_id=counter_id,
        start_date=_parse_iso_date(start_date, "start_date"),
        end_date=_parse_iso_date(end_date, "end_date"),
        goal_ids=goal_ids,
        limit=limit,
    )


@mcp.tool()
async def get_goal_visits(
    counter_id: int,
    goal_id: int,
    start_date: str,
    end_date: str,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Load individual visits that reached a specific goal (with visit time and UTM content).

    Args:
        counter_id: Yandex Metrica counter ID.
        goal_id: Yandex Metrica goal ID.
        start_date: Start date in YYYY-MM-DD format.
        end_date: End date in YYYY-MM-DD format.
        limit: Maximum number of rows to return (1 to 100000).
    """
    client = _build_client()
    return await client.get_goal_visits(
        counter_id=counter_id,
        goal_id=goal_id,
        start_date=_parse_iso_date(start_date, "start_date"),
        end_date=_parse_iso_date(end_date, "end_date"),
        limit=limit,
    )


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
