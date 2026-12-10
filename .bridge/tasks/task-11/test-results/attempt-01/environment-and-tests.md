# Среда и автоматические проверки task-11

Проверяемая ревизия: `ee964db0312b2b9969a99610030f855b9bebe16a`.
Временная БД, журнал, venv, pip cache и Python cache располагались вне назначенного worktree. System Python: 3.14.10; в нём проектные зависимости отсутствовали. Временный venv создан из `requirements.txt`; системный Python и зависимости проекта не менялись.

Версии фактического venv: Python 3.14.10; SQLite 3.50.4; mcp 1.30.0; FastAPI 0.165.1; Uvicorn 0.55.0; tzdata 2026.6; AnyIO 4.16.0; Pydantic 2.14.4; Starlette 1.10.0; opentelemetry-api 1.46.1. `python -B -m pip check`: PASS, `No broken requirements found.` Проверка Config.from_env подтвердила, что БД, журнал и tempfile находятся вне назначенного worktree; bytecode отключён.

| Проверка | Команда | Фактический результат |
| --- | --- | --- |
| asyncio probe | `python -B tests/run_suite.py --probe --timeout 20` | PASS, exit 0; event loop, scheduling и возврат `asyncio.run` завершились. См. `01-probe.log`. |
| MCP suite | `python -B tests/run_suite.py --case test_mcp --timeout 240` | PASS, exit 0; 16 тестов за 6.140 s, без skip/failure/error. Покрыты SDK handshake/discovery и wire audit, пять инструментов, строгие параметры и время, grant/confirmation scope/expiry, atomic writes/concurrency/idempotency, cancellation, v1→v2 migration и private routes. См. `02-mcp-tests.log`. |
| Полный runner | `python -B tests/run_suite.py --timeout 300` | PASS, exit 0; 64 теста за 10.222 s, без skip/failure/error. См. `03-full-runner.log`. |
| unittest discovery | `python -B -m unittest discover -s tests -p "test_*.py" -v` | PASS, exit 0; 64 теста за 10.128 s, без skip/failure/error. См. `04-unittest-discovery.log`. |
| run.json | Разбор закреплённого `.bridge/tasks/task-11/run.json` и контрактный тест в runner | PASS; schema_version 1, task 11, branch `bridge/task-11`, worktree `task-11`, запуск `python -B -m backend`, loopback URL/readiness и ручная остановка согласуются с заданием. |
| Git-снимок | Разрешённые read-only проверки из task-11 §2 | PASS; HEAD совпадает с закреплённым SHA; оба ancestry-проверочных вызова завершились кодом 0; защищённый diff пуст. Не выполнялись изменяющие Git-операции. |

## Непроведённые живые проверки

**Live HTTP и live route boundary — NOT_EXECUTED.** Собственный backend запущен командой `python -B -m backend --port 8768`; Uvicorn сообщил `Application startup complete` и URL `http://127.0.0.1:8768`. Запросы `GET /api/health`, `/api/schedule`, `/`, `/styles.css` и `/app.js` из назначенной тестовой сессии завершились таймаутом клиента 5 s. Повторный запрос health через предусмотренный elevated-механизм также завершился тем же таймаутом. Точный запрос состояния порта 8768 через `Get-NetTCPConnection` и `netstat` не показал listener в вызывающей среде. Это не доказывает дефект маршрутов приложения: тестовая среда не смогла установить loopback-соединение.

**Изолированные browser/UI сценарии — NOT_EXECUTED.** Создание вкладки встроенного браузера для того же loopback URL завершилось `net::ERR_CONNECTION_TIMED_OUT`. Инвентаризация показала только IAB и Codex MCP Apps; Playwright и Selenium отсутствовали в тестовом venv, команды `playwright`/`chromium`/`chrome` не обнаружены. Другой доступный изолированный браузерный способ отсутствовал. Поэтому не проверены UI сценарии расписания, большой компании, нового/старого диалога, Prompt/Settings, viewport 1440×900/320×800 и hashes полученных браузером ресурсов. Статический анализ не использовался как замена браузерной проверке; screenshot/network trace не заявляются.

Обе запущенные мной серверные сессии остановлены через Ctrl+C. Исторические результаты task-10 использованы только для ориентира и не учитывались как выполнение проверок task-11.
