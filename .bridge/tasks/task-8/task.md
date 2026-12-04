# task-8 — устранение несовместимости FastAPI telemetry

Проект: project-05578ecb1c17. Ветка: bridge/task-8. Base: main 22c867d9b73f83a2518619b9e11d836312b59189.
Подтверждённый итоговый head task-7 / PR #7: 4cce74b9495cd6a9ce28913ba23021affb4062ad.
Разрешение NORMAL_RESULT 6fbb9561-0fc2-40b3-98fa-4e189dc83138; RUN 9a546a84-153a-494b-8255-3eb7e7ba81dc.
ТЗ: docs/TZ.md. План: docs/PLAN.md. Контракт: docs/LOGGING.md. Долг: docs/TECH_DEBT.md. Этап 1.

## Цель и границы

Task-7: RUN 9a546a84-153a-494b-8255-3eb7e7ba81dc, FINISHED_WITH_FAILURE / ON_TRACK / PUSHED, подтверждённый итоговый SHA 4cce74b9495cd6a9ce28913ba23021affb4062ad. Временный venv Python 3.14.10, FastAPI 0.165.1, Starlette 1.10.0, Uvicorn 0.55.0, tzdata 2026.6; pip check PASS. Probe в обычной песочнице завис в socket.accept → _fallback_socketpair → asyncio._make_self_pipe, разрешённый повтор прошёл; 2/2 транспортных теста PASS. Runner и discovery завершили 30 тестов за 0,711/0,640 сек, FAILED (failures=1, errors=13). В отчёте указано 16 PASS, однако подробный unittest-вывод содержит 23 отдельных строк ok; 13 ошибок включают subtests одного validation case, поэтому нельзя вычитать 14 из 30 как количество отдельных неуспешных методов. Семь API-методов не прошли. Воспроизводимый TypeError FastAPI telemetry/_asgi.py:332, get_logger() takes 1 positional argument but 3 positional arguments (and 1 keyword-only argument) were given, до middleware. Живой сервер вернул HTTP 500 на всех десяти проверенных маршрутах, браузер — Internal Server Error; записи lifecycle startup/shutdown есть, HTTP audit не достигнут. Остановка, run.json и ancestry PASS; временные артефакты task-7 удалены. Не смешивать проблему Windows sandbox с несовместимостью telemetry. Не считать исторический task-6 PASS текущего сервера и не переносить блокер в долг.

Task-8: сохранить прямые версии пакетов, обязательный локальный JSONL audit и все HTTP/финансовые контракты. По официальным исходникам FastAPI тега 0.165.1 (https://github.com/fastapi/fastapi/blob/0.165.1/fastapi/applications.py и https://github.com/fastapi/fastapi/blob/0.165.1/fastapi/telemetry/_asgi.py) документированный параметр telemetry принимает словарь, а при tracing=false, metrics=false, logs=false NativeTelemetry.enabled() возвращает false и __call__ передаёт запрос обычному ASGI stack. Явно отключить также operation_spans и auto_configure. Это отключение необязательного OpenTelemetry FastAPI, не нашего аудита, не обход песочницы, не изменение внешних API, не monkey patch зависимостей. Не добавлять экспортеры. Добавить тест с tripwire на обращения к native logger provider/get_logger и реальными HTTP/JSONL утверждениями, плюс контракт run.json task-8. Все прежние 30 тестов сохранены; ожидается 32 (8 API). Фактическое исправление ещё не подтверждено TESTER. Точную версию opentelemetry-api и остальных транзитивных зависимостей теперь фиксировать в отчёте без секретов; отсутствие в прежних логах не позволяет установить различие окружений task-6/task-7.

Относительно main накоплены материалы этапа 1 и история task-6/7. Относительно подтверждённого итогового head task-7 изменены только backend/main.py (конфигурация создания FastAPI), tests/test_backend.py (2 новых метода; существующие утверждения неизменны), docs/LOGGING.md, docs/PLAN.md, .bridge/project_memory.md, добавлены task-8/task.md и run.json. Все прочие исходники, UI, requirements.txt, README, ТЗ, TECH_DEBT, прежние тесты, правила и отчётные материалы неизменны. TESTER не пишет код и тесты, не меняет документы или Git. CBM готовит дерево и публикует отчёты. Не начинать этап 2, не добавлять SQLite, MCP приложения, внешние API, аудио или CI. Не устанавливать новые пакеты глобально и не менять зависимости/вендорный код ради PASS.

## 1. Среда и локализация

Только текущий назначенный worktree и подтверждённый изолированный проектный интерпретатор (при допустимой установке новый временный venv вне worktree, не переиспользовать частично удалённые старые). Установка только по согласованному requirements.txt, без произвольного обновления/добавления пакетов. Зафиксировать все версии прямых/транзитивных пакетов и pip check; не сохранять путь с учётными данными, переменные среды, токены или URL частных индексов. Использовать фактический интерпретатор во всех командах:
```powershell
python --version
python -B -c "from importlib.metadata import distributions; print(sorted((d.metadata.get('Name',''),d.version) for d in distributions()))"
python -B -c "from inspect import signature; from opentelemetry._logs import get_logger; print(signature(get_logger))"
python -B -m pip check
python -B tests/run_suite.py --probe --timeout 20
```
Ожидаются прямые версии 0.165.1, 0.55.0, 2026.6; версию opentelemetry-api и Starlette указать фактическую, не угадывать. Probe проходит все четыре фазы, exit 0. При фактическом отказе sandbox/timeout в socketpair применять штатный минимальный запрос разрешения для соответствующей проверки по §7.1 codex.md, если политика допускает. Повторить один раз в разрешённой среде, при отказе остановить затронутую проверку и описать ограничение. Не отключать защиту Windows, не менять политику asyncio глобально. Не переносить автоматически разрешения старых попыток. Для остальных async/loopback проверок использовать разрешённый механизм с учётом актуальной среды.

## 2. Регрессионный тест и полный suite

```powershell
python -B tests/run_suite.py --case test_backend.APITests.test_framework_telemetry_disabled_without_bypassing_audit --timeout 45
python -B tests/run_suite.py --case test_backend.TransportTests --timeout 45
python -B tests/run_suite.py --case test_backend.APITests --timeout 120
python -B tests/run_suite.py --timeout 150
python -B -m unittest discover -s tests -p "test_*.py" -v
```
Для discovery также ограничить время собственного процесса (150 секунд), при timeout сохранить диагностический вывод. Ожидается 1/1 telemetry regression, 2/2 transport, 8/8 API, 32/32 полный runner, 32/32 discovery, exit 0, без skip/failure/error. Новый тест подставляет tripwire только на native logger provider/get_logger, не подменяет приложение, AuditAPI, journal, HTTP ответы или ошибки. Проверяет 200 health, 404 неизвестного API, 200 CSS, корреляцию, 4 HTTP события, исключение CSS из журнала и маскирование синтетического ключа. Остальные семь API-тестов проходят без tripwire. При ошибке не подменять автотест реальным HTTP и не ослаблять утверждения. Указать число отдельных методов PASS/FAIL/ERROR и число failure/error записей с учётом subtests (они не равны числу методов); сохранить сырой безопасный stdout/stderr. На текущей версии TypeError отсутствует. При новом отказе фиксировать стек и фактическую причину, а не утверждать, что всё прошло.

## 3. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 4cce74b9495cd6a9ce28913ba23021affb4062ad HEAD
git merge-base --is-ancestor 22c867d9b73f83a2518619b9e11d836312b59189 HEAD
git diff --name-status 4cce74b9495cd6a9ce28913ba23021affb4062ad HEAD
git diff --name-status 22c867d9b73f83a2518619b9e11d836312b59189 HEAD
git diff --name-status 4cce74b9495cd6a9ce28913ba23021affb4062ad HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 index.html styles.css app.js requirements.txt README.md .gitignore docs/TZ.md docs/TECH_DEBT.md backend/config.py backend/contracts.py backend/journal.py backend/__main__.py backend/__init__.py tests/run_suite.py tests/test_static_ui.py tests/test_task2_contract.py tests/test_task4_contract.py tests/serve_ui_preview.py tests/test_preview_contract.py
git diff --name-status 22c867d9b73f83a2518619b9e11d836312b59189 HEAD -- .bridge/rules .bridge/project_context.json
```
HEAD соответствует TASK_HEAD_SHA; ancestry exit 0; защищённые diff пустые. От предыдущего итогового SHA только перечисленные семь файлов. От main накопленная история этапа. run.json task-8: строгий UTF-8/JSON без повторных ключей, schema_version 1, task 8, branch bridge/task-8, worktree task-8; launch и stop неизменны от task-7, server python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C только собственному процессу. Проверить entrypoint, отсутствие опасных команд, прежние run.json неизменны. Не требовать GUI CBM от TESTER; выяснить фактическую доступность зависимостей интерпретатору владельца без изменения глобальной среды. Временный venv не доказывает готовность ручного запуска.

## 4. Реальный backend, JSONL, браузер

Повторить готовые сценарии §3 .bridge/tasks/task-6/task.md и §3 .bridge/tasks/task-7/task.md только в новом worktree и с собственными временными файлами вне worktree (lesson08-task8-<guid>). Не использовать старый сервер или venv. Новый локальный сервер python -B -m backend --port 8768 (свободный порт; если занят, новый свободный, не завершать чужие процессы), LESSON08_LOG_PATH — отдельный тестовый путь. Никаких внешних API и реальных секретов. Проверить реальные статусы 200 health/POST, 400 malformed, 404 unknown API, 405, 413, 415, 422; сравнить SHA-256 трёх HTTP-ресурсов с worktree, no-store; четыре приватных пути должны дать 404 и не раскрыть содержимое. Не выдавать HTTP 500 за защиту файла. Проверить наличие X-Operation-ID и JSONL request/response пары с корректными status/error/code/level/duration, +05:00; включить отрицательные HTTP запросы, не только health. Синтетический query api_key=synthetic-test-secret и tag=demo не должен сохранять значение ключа; секретные заголовки не записывать. Проверить статическое исключение, lifecycle, append при втором запуске и CRITICAL JOURNAL_UNAVAILABLE при отдельном startup на пути-каталоге (порт не слушает). Изолированные 500/503 после/до записи проверяются API-тестами без добавления fault endpoints в приложение. Не изменять системные настройки OTEL или установленный пакет; фиксировать безопасные фактические признаки, не печатать содержимое переменных OTEL. Не заявлять, что полная сеть проверена, если нет инструмента. 

Открыть новый документ реального браузера на актуальном origin; сопоставить ресурсные байты, DOM и текущие ассеты. 1440×900: три колонки; 320×800: без горизонтального overflow, видимы необходимые зоны. Скрытие контекста в Prompt/Settings, возврат к чату, SVG-кнопки, новый диалог, синтетический ввод/отправка только демонстрации, ошибка LLM с рекомендацией проверить ключ, JSON health в новой вкладке. Применить актуальные разрешённые браузерные инструменты по §7.1. При недоступности конкретного сценария — фактический NOT_EXECUTED; TD-01–TD-05 согласованно остаются на этапе 11. Остановить только свои серверы и проверить освобождение портов; удалить только собственные временные артефакты, при отказе не форсировать. Отчёт и материалы не содержат рабочие логи, секреты или значения частных настроек.

## 5. Gate

PASS — конкретный выполненный критерий, FAIL — доказанное нарушение, NOT_EXECUTED — актуальное ограничение. Отдельно фиксировать probe, зависимости, telemetry regression, transport, 8 API, 32 suite/discovery, Git/run.json, живой HTTP/JSONL/browser, безопасность, startup/stop. Устранение воспроизводимого TypeError с сохранением JSONL и прохождение прежних блокирующих API-тестов — измеримое продвижение; одна публикация или повтор прежних PASS недостаточны. Этап 1 не принят до проверки и отдельной ручной приёмки владельца. Не начинать этап 2. CBM публикует только предусмотренные отчёты.
