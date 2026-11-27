# yandex-metrica-mcp

Read-only MCP сервер для Яндекс Метрики. ИИ-ассистенты и coding-агенты могут смотреть счётчики, цели, статистику трафика, страницы входа, устройства и визиты по целям, не меняя настройки счётчиков.

[English version (README.md)](README.md)

## Доступные инструменты

| Инструмент | Описание |
|---|---|
| `get_counters` | Список счётчиков Яндекс Метрики, доступных для токена. |
| `get_goals` | Список целей выбранного счётчика (`counter_id`). |
| `get_daily_stats` | Дневная статистика: визиты, посетители, средняя длительность и достижения целей. |
| `get_sources_report` | Отчёт по источникам трафика и UTM-меткам. |
| `get_pages_report` | Отчёт по страницам входа (визиты, отказы, глубина просмотра, цели). |
| `get_tech_report` | Отчёт по категориям устройств (`desktop`, `mobile`, `tablet`, `tv`). |
| `get_goal_visits` | Визиты с достижением выбранной цели (время визита, `ClientID`, `UTMContent`). |

## Как получить токен

1. Зарегистрируйте приложение в [Яндекс OAuth](https://oauth.yandex.ru/) с правом `metrika:read` и Redirect URI `https://oauth.yandex.ru/verification_code`.
2. Откройте в браузере ссылку (подставив свой `<CLIENT_ID>`), подтвердите доступ и скопируйте `access_token` из адресной строки:
   ```text
   https://oauth.yandex.ru/authorize?response_type=token&client_id=<CLIENT_ID>
   ```
3. Запишите токен в `YANDEX_METRICA_TOKEN`. Переменная `YANDEX_CLIENT_LOGIN` нужна только при работе через гостевой или агентский доступ.

## Переменные окружения

- `YANDEX_METRICA_TOKEN` (обязательно): OAuth-токен Яндекс Метрики.
- `YANDEX_CLIENT_LOGIN` (опционально): логин Яндекс аккаунта для заголовка `Client-Login`.
- `YANDEX_METRICA_API_URL` (опционально): базовый URL API Метрики, по умолчанию `https://api-metrika.yandex.net`. Задаётся для локального мока или прокси (например, `http://localhost:8092`).

## Подключение к coding-агентам

Нужен установленный [uv](https://docs.astral.sh/uv/getting-started/installation/) (`uvx`).
Сервер можно запускать напрямую с GitHub через `uvx`, либо из локального клона через `--directory /path/to/yandex-metrica-mcp`.

### Стандартный JSON-конфиг (Cursor, Claude Desktop, Windsurf, Antigravity, VS Code, Gemini CLI)

Добавьте блок в конфигурацию `mcpServers` вашего агента:

```json
{
  "mcpServers": {
    "yandex-metrica": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/s3rezhkaa/yandex-metrica-mcp",
        "yandex-metrica-mcp"
      ],
      "env": {
        "YANDEX_METRICA_TOKEN": "your-oauth-token"
      }
    }
  }
}
```

Для запуска из локально склонированного репозитория используйте `"command": "uv"` и `"args": ["run", "--directory", "/path/to/yandex-metrica-mcp", "yandex-metrica-mcp"]`.

### Claude Code CLI

```bash
claude mcp add yandex-metrica \
  -e YANDEX_METRICA_TOKEN=your-oauth-token \
  -- uvx --from git+https://github.com/s3rezhkaa/yandex-metrica-mcp yandex-metrica-mcp
```

### Codex CLI (`~/.codex/config.toml`)

```toml
[mcp_servers.yandex_metrica]
command = "uvx"
args = ["--from", "git+https://github.com/s3rezhkaa/yandex-metrica-mcp", "yandex-metrica-mcp"]

[mcp_servers.yandex_metrica.env]
YANDEX_METRICA_TOKEN = "your-oauth-token"
```

## Скилл для аудита (опционально)

В репозитории есть короткий скилл [skills/yandex-metrica-audit/SKILL.md](skills/yandex-metrica-audit/SKILL.md).
Скопируйте или прилинкуйте папку `skills/yandex-metrica-audit` в директорию скиллов вашего агента (например, `~/.claude/skills/`, `~/.codex/skills/` или `.agents/skills/` в проекте), чтобы запускать пошаговый аудит трафика и конверсий.

## Локальная разработка и тесты

```bash
uv sync
uv run ruff check .
uv run pytest -v
```
