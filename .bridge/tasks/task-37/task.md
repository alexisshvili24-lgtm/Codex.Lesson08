# Task-37 — этап 11: нормализация даты и ручная очистка журнала

Task-37 / MANUAL_RESUME DELIVERY_ID fc07dd23-e4a2-4ebf-a270-93f890ba073b, source 3fd50b269b6067ca630488cdc4c72d95d6b3e871, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Владелец 14.12.2026 согласовал исправление извлечения/нормализации даты и кнопку ручной очистки диагностического JSONL. Экспорт владельца: 7426 событий, 4364543 байта; HTTP 200, finish stop, DeepSeek v4.1 Flash, 1038/342 токена, 0.04383924 RUB, LLM_JSON_CONTRACT в parse_plan, weekday=2/day_offset=null, без создания брони. Отдельная extraction schema допускает независимые nullable поля; сервер вычисляет однозначный день/сдвиг и интервалы, неоднозначность требует уточнения, противоречивый интервал или пара — LLM_SLOT_TIME. Каноническая схема, финальное сравнение текста/слотов, read tools, точные write grants, MCP и SQLite сохранены. Очистка после явного подтверждения только configured JSONL: local-only POST с обязательным Origin и X-Journal-Clear, без тела/параметров, блокировка при платной операции/активной выгрузке, атомарная замена после fsync, одна новая запись о действии, прежние снимки текущего процесса недействительны; БД, ключ, история и расходы не затрагиваются. Без автоматической ротации/архивации. Новые 6 Python и 1 DOM-model сценарии, ожидается 174 Python и 32 Node; выполнить TESTER, реальные платные вызовы запрещены. Результат task-36: повреждённый HTTP экспорт 503 и собственный процесс stopped PASS, немедленный listener release FAIL (0/10035), поздний netstat 0 LISTENING, причина не доказана; браузер NOT_EXECUTED. Старый FAIL не изменять, не повторять бесконечно. A-05–A-11/TD-01–TD-05 открыты. Никаких merge/CI/GHCR/VPS.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, docs/CHAT.md, docs/LOGGING.md и task-36/task.md/result.md по закреплённой ревизии. TESTER не изменяет код, тесты, ТЗ, Git, зависимости и рабочие данные. CBM публикует результаты. Не использовать реальные API-ключи, микрофон, устройства, платные запросы. Не обращаться к 8768 или экземпляру владельца.

## 1. Git и среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 3fd50b269b6067ca630488cdc4c72d95d6b3e871 HEAD
git diff --name-status 3fd50b269b6067ca630488cdc4c72d95d6b3e871 HEAD
git diff --name-status 3fd50b269b6067ca630488cdc4c72d95d6b3e871 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-36 requirements.txt docs/TECH_DEBT.md backend/schema.py backend/database.py backend/booking_tools.py backend/restaurant_mcp.py
~~~

HEAD=TASK_HEAD_SHA; ancestry exit 0; защищённый diff пуст, прежние отчёты и run.json всей цепочки сохранены. Текущие изменения только dialog_agent, journal, main, HTML/JS, затронутые тесты, документы и новые task/run. Сверить накопленные изменения относительно main отдельно. run.json v1, task/branch/worktree=37, launch/stop идентичны task-36 кроме идентификаторов, backend/__main__.py и working_directory существуют, порт 8768 сохранён; GUI не запускать.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l37-'+[guid]::NewGuid().ToString('N').Substring(0,10))
$prefix=$worktree.TrimEnd('\','/')+[System.IO.Path]::DirectorySeparatorChar
if ($testRoot.Equals($worktree,[System.StringComparison]::OrdinalIgnoreCase) -or $testRoot.StartsWith($prefix,[System.StringComparison]::OrdinalIgnoreCase)) { throw 'TEMP inside worktree' }
New-Item -ItemType Directory -Path $testRoot -ErrorAction Stop | Out-Null
$env:LESSON08_DB_PATH=Join-Path $testRoot 'restaurant.sqlite3'
$env:LESSON08_LOG_PATH=Join-Path $testRoot 'events.jsonl'
$env:TEMP=$testRoot
$env:TMP=$testRoot
$env:TMPDIR=$testRoot
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPYCACHEPREFIX=Join-Path $testRoot 'pycache'
$env:PIP_CACHE_DIR=Join-Path $testRoot 'pip-cache'
$py='D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { throw 'Approved interpreter unavailable' }
& $py -B -c "from pathlib import Path; import os,tempfile,sys,sqlite3; from backend.config import Config,ROOT; from importlib.metadata import version; c=Config.from_env(); assert sys.version_info[:3]==(3,14,10) and sys.prefix!=sys.base_prefix and sys.dont_write_bytecode; assert all(not x.resolve().is_relative_to(ROOT.resolve()) for x in (c.db_path,c.log_path,Path(tempfile.gettempdir()))); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); assert all(version(n)==v for n,v in pins.items()); print('ISOLATED=True'); print(sys.version.split()[0],sqlite3.sqlite_version); print('PINS=PASS')"
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
& $py -B -m pip check
if ($LASTEXITCODE -ne 0) { throw 'pip check failed' }
~~~

Не публиковать абсолютные пути, окружение, содержимое файлов, приватные ID или секреты. Безопасные диагностики: этап, errno/winerror, имена тестов, basename/function/line, длины путей, наличие родителя, exit и время. При конкретном отказе sandbox и только при доступном штатном разрешении по codex.md допустим минимальный запрос разрешения; перед запуском вновь preflight. Не менять Windows/Defender, политики, proxy, firewall, права или настройки среды глобально; не обходить защиту. Не использовать системный Python, pip install, новый venv. Если preflight FAIL, не запускать тесты в ошибочной среде. Не повторять попытки вслепую. Зафиксировать режим выполнения.



## 2. Целевые проверки и полная регрессия

В свежем разрешённом TEMP на каждый отдельный запуск:

~~~powershell
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_real_wednesday_partial_date_and_server_arithmetic --timeout 120 --timings
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_extraction_schema_and_calendar_business_rules --timeout 120 --timings
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_ambiguous_named_today_requests_clarification_without_proposal --timeout 120 --timings
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_clear_journal_preserves_paid_dialog_state --timeout 120 --timings
& $py -B tests/run_suite.py --case test_journal_view --timeout 120 --timings
& $py -B tests/run_suite.py --timeout 600 --timings
& $py -B -m unittest discover -s tests -p 'test_*.py' -v
~~~

Сохранить stdout/stderr и exit каждого запуска; для discovery внешний bounded deadline 600 s. Ожидается 174/174 в обоих полных наборах, 9/9 JournalViewTests, целевые 4/4. Проверить, что прежний тест reply-order (корректный final JSON, reply_text последний, один content frame) остался PASS. Если тест не прошёл, фиксировать фактический assert/traceback в безопасных пределах, не исправлять код/тест и не объявлять PASS. Синтетическая реконструкция наблюдаемого partial weekday=2/day_offset=null должна впервые успешно получить schedule weekday=2 и вопрос о гостях, offset=2, без создания брони. Проверить относительные даты, совпадающий день/неоднозначность, строгие типы/дубликаты JSON, арифметику и бизнес-ошибки; все прежние сценарии подтверждения, подмены, отмены, фактического MCP, стоимости и потока обязательны. Очистка подтверждённая: old snapshot отвергается даже после append, новая запись clear, только новый экспорт, сохранность БД и оплаченного синтетического диалога byte-for-byte, отказ без согласия/cross-origin/неверного метода/тела/параметров, занятого модельного lock/экспорта, сбой replace сохраняет файл, очистка повреждённого журнала. Никаких реальных вызовов Polza.

## 3. UI

~~~powershell
& $py -B tests/build_settings_ui_fixture.py --output (Join-Path $testRoot 'fixture.html')
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output (Join-Path $testRoot 'fixture.json')
node tests/run_settings_ui_node.js (Join-Path $testRoot 'fixture.json')
~~~

Оба builder PASS, 32/32 DOM-model сценария PASS (это не реальный браузер). Отмена подтверждения не вызывает POST, ошибка показывает причину, успешная очистка обновляет первую страницу, старые записи не появляются, нет платных запросов. Реальный браузер оценить по действующей доступности без обходов; при наличии штатного инструмента выполнить fixture, новый сценарий очистки, клавиатуру/фокус и 1440/320/200% zoom, контраст, TD-01–TD-05 в пределах разрешённой среды. Не использовать реальную БД/ключ/устройства. Если инструмент недоступен — NOT_EXECUTED с конкретной причиной.

## 4. Gate

Функциональная регрессия и новый UI/ASGI gate должны быть PASS, иначе отчёт FAIL и остановка. Реальная HTTP/браузерная и ручная проверка не заменяются ASGI/Node. Исторический release FAIL task-36 остаётся открытым, не повторять старую проверку бесконечно, не считать более поздний netstat доказательством немедленного release. После подтверждённых тестов ChatGPT анализирует результаты и согласует ручную проверку владельцем. Все A-05–A-11/TD-01–TD-05 остаются открыты до фактической приёмки. Не создавать следующий task/merge/CI/GHCR/VPS по этому заданию. Сохранить только разрешённые материалы попытки и машинный результат по действующему контракту.
