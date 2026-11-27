---
name: yandex-metrica-audit
description: Run a read-only traffic and conversion audit of a Yandex Metrica counter using the yandex-metrica MCP tools.
---

# Yandex Metrica site audit

Use this workflow when the user asks to analyze site traffic, conversion drops, landing pages, or UTM performance in Yandex Metrica.

## Steps

1. Call `get_counters` to find the target `counter_id`.
2. Call `get_goals` for that `counter_id` and select the primary conversion goal IDs.
3. Call `get_daily_stats` for the requested period (default: last 14 to 30 days) with `goal_ids` to check overall traffic trends and conversion drops.
4. Call `get_sources_report` to compare channels and UTM campaigns by visits, bounce rate, and goal reaches.
5. Call `get_pages_report` and `get_tech_report` to spot landing pages or device categories with high bounce rates or low conversion.
6. When investigating specific ad conversions, call `get_goal_visits` for the main `goal_id`.

## Output format

- Keep numbers concrete (visits, bounce rate %, page depth, goal reaches, conversion rate %).
- Separate findings (where traffic or conversions drop) from next actions (which pages, channels, or device UX to inspect).
- State the exact date range and counter ID queried, and never invent metrics.
