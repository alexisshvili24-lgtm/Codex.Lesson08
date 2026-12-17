# Task-19 — этап 6: создание подтверждённой брони

Task-19 — этап 6, создание брони через текстовый диалог. NORMAL_RESULT DELIVERY_ID e3305614-92ee-4cf3-907e-822836c35b7a. Ветка от a94c096e941e516109bf60b2ab35ad2ccd17fe0b, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Схема v5 добавляет booking_proposals: один неизменяемый snapshot аргументов create_reservation на диалог, случайный proposal_id, дата отсчёта и срок 15 минут; сохраняются все предыдущие таблицы и пользовательские данные. Только прежний заводской промпт заменяется обновлённым, пользовательский промпт не перезаписывается. Проверенная доступность и полные параметры приводят к предложению, а не записи. Отдельная реплика «Подтверждаю» (ограниченный набор точных утвердительных формулировок, не произвольное модельное решение) с ID показанного предложения в запросе текущего диалога авторизует неизменяемые аргументы. Иная реплика инвалидирует предложение, при отказе/просрочке/рестарте pending требуется новое; действующее предложение может восстанавливаться при открытии истории. Grant выдаёт backend, не LLM; на подтверждение только точный create tool call и final JSON (2 модельных шага). Существующий MCP через BEGIN IMMEDIATE повторно проверяет дату, срок, активную бронь, вместимость, пересечение и минимальный свободный стол, записывает бронь и processed_operations и потребляет предложение в одной транзакции. Повтор/чужой ID/подмена не создают новую бронь. Неизвестный исход записи — сверить состояние, без автоматического повтора. Если бронь создана, но финальный модельный ответ не удался, она остаётся активной, отображается из БД, код BOOKING_CREATED_REPLY_FAILED. Статус предложения и активной брони виден в правой панели, факты активной брони авторитетны. Отмена через чат, расширение интерфейса, STT/TTS и лог-viewer не входят в task-19. Без новых зависимостей. 9 новых Python cases, всего ожидается 126, target dialog 26; 15 JS сценариев; выполнит только TESTER.

10.12.2026 владелец явно согласовал автономную последовательную разработку до готовности полного локального приложения: промежуточную ручную приёмку этапов 5–10 перенести на итоговый этап 11. Каждый переход требует успешного обязательного автоматического gate и применимого нового служебного разрешения CBM. Открытые PR наследуются от подтверждённого отчётного HEAD, без промежуточного merge до приёмки владельцем. Реальные платные вызовы и использование личного ключа TESTER не разрешены; реальная интеграционная и визуальная проверка остаётся обязательной на этапе 11. NOT_EXECUTED не является PASS. Не откладывать функциональные FAIL, нарушение безопасности или целостности; исправлять по pipeline, при неустранимом блокере остановиться. Модели, архитектуру и границы ТЗ без согласования не менять. Этапы 12–13 (CI/GHCR/VPS) только после отдельного решения владельца.

Проверяемая ревизия — TASK_HEAD_SHA из назначения CBM. TESTER читает код и запускает подготовленные сценарии, не изменяет продуктовые файлы, тесты, инструкции, документацию или предшествующие отчёты. Не создавать PR, не выполнять merge/push самостоятельно. Никаких реальных платных вызовов, личных ключей или рабочей БД.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-19/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l19-"+[guid]::NewGuid())))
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






## 1. Автоматические Python проверки

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_dialog_agent --timeout 240
& $py -B tests/run_suite.py --case test_mcp --timeout 120
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```

Ожидается 26/26 dialog, полный runner и независимый discovery 126/126, без ошибок, skips, ResourceWarning. Discovery deadline 300 секунд процесса. Сохранить exit code, числа и полные stdout/stderr. Подтвердить прежние проверки MCP, бронирования, настроек, costs и аудита. Девять новых сценариев: точное подтверждение после восстановления предложения; без имени/без отдельного подтверждения запись отсутствует; чужое/отсутствующее предложение; изменённые параметры и старый ID; просрочка; подмена аргументов моделью; изменение расписания между предложением и подтверждением через другой MCP-диалог; commit с ошибкой финального ответа; миграция v4 с сохранением пользовательских данных и промпта. Сверить два платных шага при подтверждении с synthetic usage, реальные MCP/SQLite операции, отсутствие записи до подтверждения, один активный заказ, отсутствие дублей при replay, точный итог и диагностику. Использовать только injected synthetic transport и изолированные данные. Прежние тесты обновлены только для нового stage, schema, добавочного поля proposal, downgrade fixture и подтверждаемого предложения; не удалены.

## 2. UI: исполняемая регрессия

```powershell
$fixtureHtml=Join-Path $testRoot "settings-ui.html"
$fixtureTree=Join-Path $testRoot "settings-ui-dom.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```

15/15 ожидаемых PASS: прежние 14 и новый booking сценарий. Предложение показано как ожидающее подтверждения, соответствующие дата/стол/имя/интервал/число гостей. Отдельное подтверждение переносит точный proposal_id в запрос; статус активной брони только после ответа сервера, authoritative reservation даже при устаревших slots, актуальные расходы; новый диалог не наследует чужой ID, история восстанавливает бронь. Не считать DOM-model настоящим браузером.

## 3. Live HTTP и браузер

Запуск только своего изолированного сервера тем же $py: & $py -B -m backend --port 8768 (при занятости — другой свободный loopback). Временные DB/log вне worktree, без реального ключа. Проверить health stage 6, отдачу ресурсов 200/no-store и SHA-256 по checkout, settings no-key, list/create/get dialog и пустые proposal/reservation, prompt, schedule, отсутствие публичных MCP/DB/резерваций, Origin/Host. Не отправлять валидные реплики на реальный provider transport; успешное создание и конфликт только в подготовленном injected ASGI/SDK suite. При разрешённом настоящем браузере проверить offline fixture и живой UI без платных вызовов; 1440/320, длинный текст, фокус, статус, переходы и отображение предложения/брони. Если file:// или loopback недоступны, не обходить ограничения, записать конкретный NOT_EXECUTED. Остановить только свои процессы, очистить только свой временный каталог.

## 4. Git / run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor a94c096e941e516109bf60b2ab35ad2ccd17fe0b HEAD
git diff --name-status a94c096e941e516109bf60b2ab35ad2ccd17fe0b HEAD
git diff --name-status a94c096e941e516109bf60b2ab35ad2ccd17fe0b HEAD -- .bridge/rules .bridge/project_context.json requirements.txt index.html styles.css .bridge/tasks/task-18
```
HEAD=TASK_HEAD_SHA; ancestry exit 0. Защищённые пути неизменны, старые задания и отчёты сохранены. Относительно main — унаследованная цепочка task-15–18 плюс текущий task-19; не считать прежние отчёты текущими изменениями. run.json task=19, branch=bridge/task-19, worktree=task-19, schema_version=1; launch/stop идентичны task-18. Нет CI/Docker/VPS и новых зависимостей. Чистота дерева, только разрешённые материалы текущей попытки.

## 5. Gate

PASS только фактически выполненные проверки. FAIL обязательного сценария исправлять на этапе 6; NOT_EXECUTED с конкретной причиной, без фиктивного PASS. Измеримое продвижение — create_reservation через подтверждённый snapshot и реальный локальный MCP, атомарность, защита от дублей/изменения/просрочки/чужого ID, сохранение истории и расходов, 126 Python и 15 JS без регрессии. При подтверждённом успешном gate следующий этап 7 по применимому событию CBM. Ручная приёмка и реальные интеграции отложены на этап 11 по согласованию. Не сливать промежуточный PR, не запускать CI/VPS. TD-01–TD-05 и A-05–A-11 OPEN.
