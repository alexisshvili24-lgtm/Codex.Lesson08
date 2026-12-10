# Наблюдение browser/HTTP среды task-11

- Сервер: `python -B -m backend --port 8768`; старт сообщил `Application startup complete`, Uvicorn напечатал `http://127.0.0.1:8768`.
- Из тестовой PowerShell-сессии health, schedule, HTML, CSS и JS запросы истекли по таймауту 5 s.
- Повторный elevated-запрос только к loopback health также истек по таймауту 5 s.
- Точная проверка локального порта 8768 средствами `Get-NetTCPConnection`/`netstat` не показала listener в вызывающей среде.
- Встроенный IAB не открыл этот URL: `net::ERR_CONNECTION_TIMED_OUT`.
- Доступные browser providers: IAB и Codex MCP Apps; Playwright/Selenium и команды Playwright/Chromium/Chrome не были доступны в назначенной тестовой среде.
- Серверные процессы запускались только мной и обе сессии завершены Ctrl+C. Никакие чужие процессы или порты не сканировались/останавливались.

Итог: live HTTP и browser сценарии получили `NOT_EXECUTED` по фактической недоступности loopback из тестовой среды. Проверки через ASGI TestClient, включая API, private MCP routes, границу и audit, входят в успешный suite из 64 тестов; это не заменяет живые HTTP/browser проверки.
