# Task-20 — этап 7: отмена и повторная бронь

Task-19 / PR #19: RUN 12e55adf-65b1-46c2-a6d6-cfe09ca5a1ad, FINISHED_OK / ON_TRACK / PUSHED. Авторский HEAD 082d02fc19287782c82125aba79f813d20ab6936, подтверждённый итоговый SHA 21d6289be36cffc5446bfd56b2c044d262723c2b; отчётный коммит содержит только result.md и 10 логов. Test-runtime Python 3.14.10, SQLite 3.50.4, pins/imports/pip check/probe PASS. Dialog target 26/26, MCP 16/16, runner и discovery 126/126 (72.167/72.298 s), Node DOM-model 15/15, live HTTP, ancestry и run.json PASS. Первоначальный конфликт имён временных fixture устранён выбором новых путей; loopback HTTP из разрешённой собственной elevated-сессии PASS. Реальный браузер NOT_EXECUTED (IAB timeout; file:// запрещён ранее), Polza NOT_EXECUTED по заданию. Автоматический gate этапа 6 PASS, ручная приёмка отложена на этап 11. С ON_TRACK согласны.

Task-20 — этап 7: отмена и повторная бронь, NORMAL_RESULT DELIVERY_ID 2999093e-2859-4815-afc4-eb05745a8442. Источник ветки: подтверждённый report head task-19 21d6289be36cffc5446bfd56b2c044d262723c2b; base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Явная команда отмены определяется backend по проверяемому ограниченному русскому синтаксису, optional weekday/time разбираются независимо от модели, неподдержанные уточнения не отбрасываются и не авторизуют запись. Для неоднозначной или модельной инициативы — понятное уточнение, без grant. Доверенный write grant привязан к активной брони текущего диалога, точным параметрам и operation_id, срок 5 минут; native tool call + final JSON. Нет дополнительного подтверждения. В BEGIN IMMEDIATE отмена, сброс слотов кроме имени из брони, удаление предложения и processed_operations атомарны; отменённая запись остаётся в БД, день/время освобождаются, idempotency защищает от отмены новой брони старой операцией. После успешного commit ошибка итогового ответа не возвращает бронь и не повторяет операцию; код BOOKING_CANCELLED_REPLY_FAILED, UI восстанавливает фактический статус из SQLite. Новая бронь использует прежний create/proposal/confirmation контракт. Схема v5 и зависимости неизменны, заменён только прежний заводской промпт, пользовательский сохраняется. Ожидается 34/34 dialog, 16/16 MCP, 134 Python runner/discovery, 16 JS сценариев; тесты ChatGPT не запускает. Этап 8 после подтверждённого успешного FINAL и применимого разрешения. Ручная приёмка этапов 5–10 и TD-01–TD-05/A-05–A-11 остаются на этапе 11. CI/GHCR/VPS не подключать.

Актуальные ТЗ docs/TZ.md, план docs/PLAN.md, долг docs/TECH_DEBT.md, память .bridge/project_memory.md. Сверить закреплённые правила и ревизию назначения TASK_HEAD_SHA. TESTER только исполняет подготовленные проверки, не исправляет код, тесты, инструкции, документацию или Git. Не читать реальные ключи и не отправлять платные запросы. Ручная приёмка этапов 5–10 отложена по согласованию владельца от 10.12.2026.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-20/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l20-"+[guid]::NewGuid())))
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
$py = 'D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { throw "Approved test interpreter is unavailable" }
& $py -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```

**Подготовленная среда — обязательный явный интерпретатор для всех Python-команд этой попытки, включая отдельные/разрешённые elevated сессии.** Не использовать системный python, py launcher или lesson08-runtime. Владелец разрешил доступ к отдельному test-runtime для этих проверок; это не разрешение обходить sandbox. При отказе ОС/песочницы использовать штатный минимальный запрос разрешения §7.1 codex.md, если политика допускает. Если доступ/импорты/версии не подтверждаются, сообщить конкретную причину, не повторять бессмысленно и не переключаться молча на другое окружение. Пакеты уже подготовлены, в этой попытке установки и изменения среды не требуются. Никакого сетевого pip, глобальных установок, нового venv или активации чужого окружения. Не изменять настройки CBM.

Проверить фактический интерпретатор, Python и объявленные версии. В том же изолированном контексте:
```powershell
& $py --version
& $py -B -c "import sys,sqlite3; from pathlib import Path; from importlib.metadata import version; expected=Path(r'D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe').resolve(); assert Path(sys.executable).resolve()==expected; assert sys.version_info[:3]==(3,14,10); assert sys.prefix!=sys.base_prefix; print('Interpreter:',sys.executable); print('SQLite:',sqlite3.sqlite_version); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); actual={name:version(name) for name in pins}; print('Direct dependencies:',actual); assert actual==pins; print('Transitive:',{name:version(name) for name in ('anyio','pydantic','starlette','opentelemetry-api')}); import fastapi,uvicorn,tzdata,mcp,cryptography,httpx,anyio,pydantic,starlette"
& $py -B -m pip check
```
Каждая команда exit 0. requirements.txt должен соответствовать task-15 (fastapi==0.165.1, uvicorn==0.55.0, tzdata==2026.6, mcp==1.30.0, cryptography==51.0.1, httpx==0.29.0). Указать фактические версии и exit code; один только pip check недостаточен. Если какая-либо проверка preflight не прошла, не запускать функциональные тесты в ошибочной среде. Не выводить environment dump или значения секретов. Срок каждой команды preflight 30 секунд собственного процесса. Сохранить только безопасные логи.

## 1. Python

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_dialog_agent --timeout 300
& $py -B tests/run_suite.py --case test_mcp --timeout 120
& $py -B tests/run_suite.py --timeout 360
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```

Discovery deadline 360 секунд собственного процесса. Ожидается 34/34 dialog, 16/16 MCP, оба полных набора 134/134, exit 0 без failures/errors/skips/ResourceWarning. Сохранить фактические полные stdout/stderr и exit codes. Восемь новых кейсов: точная отмена и повторная бронь того же интервала, mismatch дня/начального/конечного часа, отсутствие активной брони в чужом диалоге, вопрос/модельная инициатива и непонятные квалификаторы без grant, попытка модели убрать явно указанный день, ошибка итоговой модели после commit и restart с атомарным сбросом слотов, явный синтаксис/нормализация времени, обновление только заводского промпта без смены схемы. Существующий past/cancel-no-active кейс сохранён с новым поведением; health stage теперь 7. Все прежние create/MCP/finance/security/SQL проверки обязательны. Синтетический транспорт, реальные локальные MCP/SQLite/ASGI. Сверить idempotency, exact tool arguments, фактическое состояние и сохранение истории/расходов, сброс слотов (имя сохраняется), отсутствие отмены чужих/seed записей. Не добавлять тесты самостоятельно.

## 2. UI

```powershell
$fixtureHtml=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".html")
$fixtureTree=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".json")
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```

16/16 ожидаемых PASS: прежние 15 и новый сценарий отмены/восстановления. Активная бронь не исчезает до подтверждённого результата; отменённый ID из сервера, сохраняется имя, очистка даты/часов/стола и расписания, один POST, стоимость, новый диалог не наследует отмену, возврат к старому восстанавливает статус. DOM-model не является настоящим браузером. Fixture всегда новые абсолютные пути вне worktree.

## 3. Live HTTP и браузер

Запуск изолированного собственного сервера тем же $py: & $py -B -m backend --port 8768 (при занятости — другой свободный loopback). При разрешённой необходимости сервер и локальные HTTP проверки в одной собственной elevated-сессии, без обходов политики. Проверить health stage 7, assets 200/no-store и SHA-256 по checkout, settings no-key, list/create/get dialog и пустые proposal/reservation/last_cancelled_reservation, prompt, schedule, закрытые MCP/DB/резервации, Origin/Host. Не отправлять валидные реплики на реальный provider transport; успешное создание/отмена/конфликт/повтор только в подготовленном injected ASGI/SDK suite. При разрешённом настоящем браузере проверить offline fixture и живой UI без платных вызовов; 1440/320, длинный текст, фокус, статус, переходы и отображение предложения/активной/отменённой брони. Не обходить действующую политику; фиксировать конкретный NOT_EXECUTED. Остановить только свои процессы, очистить только свой временный каталог.

## 4. Git / run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 21d6289be36cffc5446bfd56b2c044d262723c2b HEAD
git diff --name-status 21d6289be36cffc5446bfd56b2c044d262723c2b HEAD
git diff --name-status 21d6289be36cffc5446bfd56b2c044d262723c2b HEAD -- .bridge/rules .bridge/project_context.json requirements.txt index.html styles.css .bridge/tasks/task-19
```

HEAD=TASK_HEAD_SHA; ancestry exit 0; защищённый diff пуст, прежние задания/отчёты сохранены. Относительно main — унаследованная цепочка task-15–19 и текущий task-20; не считать прежние отчёты текущими изменениями. run.json task=20, branch=bridge/task-20, worktree=task-20, schema_version=1; launch/stop идентичны task-19. Нет CI/Docker/VPS и новых зависимостей. Чистота дерева, только разрешённые материалы текущей попытки.

## 5. Gate

PASS только фактически выполненные проверки. FAIL обязательного сценария исправлять на этапе 7; NOT_EXECUTED отдельно. Измеримое продвижение — отмена через явную команду и точный локальный MCP, mismatch не отменяет, новый визит в том же диалоге после сброса, атомарность/idempotency/restart/ошибка финального ответа, 134 Python и 16 JS без регрессии. Следующий этап 8 только при подтверждённом успешном gate и применимом событии CBM. Реальные интеграции и ручная приёмка этапов 5–10 отложены на этап 11. TD-01–TD-05 и A-05–A-11 OPEN; без промежуточного merge и CI/VPS.
