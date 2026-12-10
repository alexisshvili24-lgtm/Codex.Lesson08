# task-11 — внутренний MCP-сервер

Проект project-05578ecb1c17. Ветка bridge/task-11, base main a81b6e2dd5099278c58e384f09d54f390563143c. DELIVERY_ID=0c5b608e-cdae-4af5-8d49-2b22f4ca3fde (MANUAL_RESUME).
ТЗ docs/TZ.md, план docs/PLAN.md, долг docs/TECH_DEBT.md, память .bridge/project_memory.md; docs/MCP.md, DATABASE.md, LOGGING.md. Прочитать закреплённые версии. Этапы 0–2 приняты; task-10 / PR #10, исходный e0b33a0184f69fc5fa4b92a483c87f3c649a11f3, итоговый отчёт 82ed3caad9e46945e3493c098b0df74dd47e93cc, merge a81b6e2dd5099278c58e384f09d54f390563143c; 48/48, FINISHED_OK / ON_TRACK, ручная приёмка 10.12.2026. TD-01–TD-05 сохранены, полный network trace и dynamic loading не подтверждены. PR #9 не принят, не использовать его как baseline.

Цель: впервые фактически подтвердить настоящий внутренний MCP SDK client/server и пять инструментов; безопасная миграция, атомарность, авторизация, идемпотентность, закрытая граница, JSON-RPC/SQL audit. Не начинать этап 4, LLM, STT/TTS, настройки провайдера, публичную запись, CI, Docker или другие функции. TESTER не пишет код, тесты, ТЗ, отчётные Git-коммиты. Никаких внешних платных вызовов, секретов, микрофона и работы с реальными данными.

## 0. Изоляция среды и чистота worktree

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после подготовки отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только уже созданные служебные отчётные материалы текущей попытки. В конце — только result.md и разрешённые файлы .bridge/tasks/task-11/test-results/attempt-XX/ текущей попытки, никакого другого tracked/untracked/ignored. Не чистить неизвестные файлы, не менять .gitignore, не делать Git-операций, меняющих состояние. Git-подготовка и публикация — CBM.

В используемой PowerShell-сессии создать отдельную временную папку вне worktree, подтвердить её абсолютный путь и эффективные переменные во всех сессиях (включая разрешённый elevated запуск). Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task11-"+[guid]::NewGuid())))
$prefix = $worktree.TrimEnd('\','/') + [System.IO.Path]::DirectorySeparatorChar
if ($testRoot.Equals($worktree,[System.StringComparison]::OrdinalIgnoreCase) -or $testRoot.StartsWith($prefix,[System.StringComparison]::OrdinalIgnoreCase)) { throw "Temporary root inside worktree" }
New-Item -ItemType Directory -Path $testRoot -ErrorAction Stop | Out-Null
$env:LESSON08_DB_PATH = Join-Path $testRoot "restaurant.sqlite3"
$env:LESSON08_LOG_PATH = Join-Path $testRoot "events.jsonl"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPYCACHEPREFIX = Join-Path $testRoot "pycache"
$env:TEMP = $testRoot
$env:TMP = $testRoot
$env:TMPDIR = $testRoot
$env:PIP_CACHE_DIR = Join-Path $testRoot "pip-cache"
$py = 'python'
& $py -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```
Если доступные проектные зависимости не включают mcp==1.30.0, установка объявленного requirements.txt только в отдельный временный venv в testRoot, с предусмотренным разрешением среды. Это проверка зафиксированной проектной зависимости, не разрешение на глобальную установку или иные пакеты. Не модифицировать requirements.txt. Указать точный интерпретатор, Python, SQLite, FastAPI/Uvicorn/tzdata/MCP/AnyIO/Pydantic/Starlette и pip check; при отсутствии разрешённого доступа к пакетам — конкретный NOT_EXECUTED/блокер. Не использовать чужую рабочую БД, журнал или старую частично удалённую среду. При Windows socketpair/loopback отказе использовать только штатный минимальный запрос разрешения §7.1 codex.md, если политика допускает. Если новая сессия — повторить установку переменных и preflight фактическим интерпретатором.

## 1. Автоматические тесты

В согласованной изолированной среде:
```powershell
& $py --version
& $py -B -c "import sqlite3; from importlib.metadata import version; print('SQLite',sqlite3.sqlite_version); print({x:version(x) for x in ('mcp','fastapi','uvicorn','tzdata','anyio','pydantic','starlette')})"
& $py -B -m pip check
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_mcp --timeout 240
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```
Discovery ограничить 300 сек собственного процесса. Сохранить exit code, stdout/stderr и реальные числа. Ожидаются 16 новых тестов test_mcp, 64 полный runner и discovery (48 прежних); без skip/failure/error. Не переписывать assert, не править приложение. Изменения старых тестов только stage=3 и schema_version=2. Если фактические числа иные — зафиксировать. Указать реальные причины падений; не считать непроведённое PASS. 

Проверяемые сценарии: 
- SDK ClientSession/Server, handshake, protocolVersion, JSON-RPC 2.0, уведомление initialized, tools/list с ровно 5 именами и строгими схемами, tools/call с соответствующими ID и реальными результатами. Не заменять прямыми вызовами функций/заглушками.
- get_restaurant_info: 12–24, вместимости 2/4/10, часовой пояс; get_day_schedule — 7 дней, 20 активных исходных интервалов, 76 часов; check_availability — минимальный свободный, >10 пусто, неверные параметры/прошлое/несогласованный сдвиг — ошибка.
- Строгие JSON типы (bool, float, string вместо int), неизвестный инструмент, extra, подмена dialog_id/confirmed, пустое имя, неполное время. Ошибка расписания не выдаёт свободных мест. 
- Без доверенного grant/диалога, с изменёнными данными/истёкшим или чужим grant запись отсутствует. Создание точного подтверждённого действия в BEGIN IMMEDIATE, смена доступности требует нового подтверждения, вместимость, 1 активная бронь/диалог, целостность, конфликт и параллельный точный повтор.
- Отмена только текущего диалога и ожидаемой активной брони, несовпадение дополнительно названного дня/часов, запрет seed и чужой брони, освобождение интервала, повторная бронь, устаревшая отмена не затрагивает новую; повтор отмены возвращает исходный результат.
- Миграция v1→v2 сохраняет seed, пользовательскую бронь, диалоги, ID, FK, integrity; повторный startup без повторного seed; при конфликте DDL rollback без сброса v1. Проверить unknown version, PRAGMA FK=1, DELETE, busy_timeout=3000, synchronous=2, SQLite>=3.37. 
- Idempotency: processed_operations записана атомарно с бронью, повтор после перезапуска и отказа аудита ответа после commit не дублирует запись, изменённый payload при том же ID конфликтует.
- Фактические JSONL request/response/notification полных JSON-RPC сообщений, соответствующие ID, duration, operation/dialog/turn/call/attempt, SQL под той же корреляцией, typed isError и ошибка, секретный синтетический аргумент замаскирован. Ошибка БД/журнала не означает успех. Нет платных запросов.
- Прямые MCP тесты через app.state.restaurant_mcp; публичные MCP и write маршруты недоступны; регрессия read API и прежних автотестов.

## 2. Git и run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor a81b6e2dd5099278c58e384f09d54f390563143c HEAD
git merge-base --is-ancestor 82ed3caad9e46945e3493c098b0df74dd47e93cc HEAD
git diff --name-status a81b6e2dd5099278c58e384f09d54f390563143c HEAD
git diff --name-status a81b6e2dd5099278c58e384f09d54f390563143c HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 .bridge/tasks/task-8 .bridge/tasks/task-9 .bridge/tasks/task-10 docs/TZ.md docs/TECH_DEBT.md app.js index.html styles.css backend/journal.py backend/contracts.py backend/__main__.py
```
HEAD совпадает с закреплённым TASK_HEAD_SHA; ancestry exit 0, защищённый diff пуст. Ожидаются только backend/booking_tools.py, restaurant_mcp.py, database.py, schema.py, main.py, requirements.txt, README.md, docs/MCP.md/DATABASE.md/LOGGING.md/PLAN.md, .bridge/project_memory.md, tests/test_mcp.py и точечные stage/schema assertions прежних tests/test_backend.py/test_database.py, .bridge/tasks/task-11/task.md/run.json. Проверить отсутствие секретов/опасных команд в новом diff. run.json UTF-8 strict JSON, schema_version=1/task=11/branch bridge/task-11/worktree task-11, точка входа python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C собственного процесса; все прежние run.json неизменны. Указать, доступна ли новая зависимость фактическому интерпретатору, не выдавать временный TESTER venv за окружение владельца. GUI Manager не нужен TESTER.

## 3. Живой backend и браузерная регрессия

В отдельной разрешённой сессии из worktree повторить внешнюю изоляцию/preflight. Запустить собственный сервер (& $py -B -m backend --port 8768), если порт занят — другой свободный, не завершать чужое. GET /api/health ready stage=3 external_calls=false; GET /api/schedule для weekday 0..6, 3 стола, 20 исходных интервалов, 76 занятых часов; понедельник guests=2/start_hour=18/end_hour=20 выбран table_4, пятница guests=8 table_10, 11 пусто. Неверные weekday/guests/интервал/инъекция → 422; POST /api/schedule → 405. GET и POST /mcp, /sse, /api/mcp, /api/mcp/tools, /api/reservations → 404; GET приватной БД/лога/backend → 404. Нет отдельного MCP listener: сопоставить код маршрутов и фактические listener собственного процесса, не сканировать чужие процессы/внешние адреса. GET /, /styles.css, /app.js 200; SHA-256 соответствуют закреплённым локальным файлам, no-store. Логи HTTP/SQL/жизненного цикла parse, без внешнего запроса.

Проверить реальный браузер, свежий origin и файлы: «Столик на среду», «Большая компания», новый диалог, возврат к старому, Prompt/Settings скрывают контекст, расписание из API, нет фиктивного подтверждения брони. 1440×900 и 320×800: без horizontal overflow, обычная вертикальная прокрутка допустима. Никаких ключей/микрофона/реальных моделей. Не выдавать preview loading или пустую console за полный network trace. При реальном недоступном инструменте указать NOT_EXECUTED. Сохранить краткие фактические наблюдения, не публиковать рабочую БД/секреты. Остановить собственный сервер и подтвердить освобождение порта. Убрать только свои временные артефакты после фиксации, при отказе не форсировать. Финальный Git status согласно §0.

## 4. Gate

PASS только по выполненным проверкам; FAIL — наблюдаемое нарушение, NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — новые подтверждения реального MCP, атомарных операций, миграции, идемпотентности, журналирования и отсутствия публичной сетевой границы, не только прежние 48 PASS. Невыполненные проверки не объявлять успешными. При любом расхождении worktree не исправлять Git самостоятельно. CBM публикует только разрешённые отчётные материалы. ChatGPT анализирует FINAL и решает необходимость ручной приёмки; следующий этап не начинать.
