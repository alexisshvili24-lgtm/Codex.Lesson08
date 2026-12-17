# Task-44 — точечная синхронизация статического теста с согласованным stop endpoint

Task-43 / PR #43, report 179cf156ebf480f3f9e07c57c670c6df406aeb72, RUN 7b1ec167-948b-40ac-9004-2920a352f941, attempt-01: FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. HEAD/ancestry/run.json/protected diff/изоляция Python 3.14.10/SQLite 3.50.4/pins/pip check PASS. Полный discovery: 193 tests, 192 PASS, 1 failure, exit 1, 716.963 s; единственный FAIL test_static_ui.StaticContract.test_scope_and_tokens — прежнее ожидание 9 fetch sites вместо 10 после согласованного добавления POST /api/dialogs/turn/stop. Новые timeout/cancel/financial/write регрессии PASS. Оба UI builders PASS; Node DOM model 33/33 PASS, включая stop exact generation. Реальный браузер, Polza и голос намеренно оставлены ручной приёмке, NOT_EXECUTED; PARTIAL_REPORT относится только к этому, не к дополнительной ошибке. Проверены опубликованные task/result/checks.log и три файла диагностики. Сравнение author SHA d65add6c180933c2b88f32da726c0bf2580f0355 и report SHA подтвердило только шесть отчётных файлов. Самостоятельная оценка: содержательное продвижение есть, но автоматический gate формально FAIL; счётчик/статус Manager не изменять.

Task-44 / NORMAL_RESULT DELIVERY_ID c0ec8852-66f7-4c25-9735-8d71864138af. Точечное исправление теста: сохраняем точный лимит количества fetch sites, увеличиваем с 9 до 10, добавляем проверку ровно одного нового разрешённого адреса stop; остальные проверки не удаляем. Просмотр app.js подтвердил десять мест fetch, девять прежних плюс согласованный stop. Это пропущенная синхронизация тестового ожидания разработчиком, не доказанный дефект кода. Исходники приложения, HTML/CSS/JS, fixtures, прочие тесты, зависимости, конфигурация, ТЗ, архитектура, таймауты и защита операций неизменны. Все прежние PR и отчёты сохранены. Достаточный gate данной коррекции: Git/ancestry/run.json/изоляция и один целевой прогон модуля test_static_ui (7 tests), остальные 186 Python-тестов и Node 33/33 из Task-43 применимы при доказанной неизменности их входов/среды. Не выдавать это за повторный полный suite или реальный браузерный PASS. Если targeted PASS и сохранность подтверждена, автоматическая часть этапа 11 готова к очередной ручной приёмке по ACCEPTANCE §11; не закрывать этап, не создавать лишнюю итерацию, не merge до принятия владельцем. TD-01–TD-06/A-05–A-11 OPEN; VPS этапы 12–13 и согласованное хранение остаются неизменными.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, .bridge/project_memory.md, docs/TECH_DEBT.md, docs/ACCEPTANCE.md и .bridge/tasks/task-43/task.md, result.md, test-results/attempt-01/checks.log. TESTER только исполняет подготовленные проверки. Никаких реальных API/ключей, запуска экземпляра владельца, изменений приложения или Git-состояния.

## 1. Git, run.json, среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 179cf156ebf480f3f9e07c57c670c6df406aeb72 HEAD
git diff --name-status 179cf156ebf480f3f9e07c57c670c6df406aeb72 HEAD
git diff --name-status d65add6c180933c2b88f32da726c0bf2580f0355 179cf156ebf480f3f9e07c57c670c6df406aeb72
git diff --name-status 179cf156ebf480f3f9e07c57c670c6df406aeb72 HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-43 docs/TZ.md
git diff 179cf156ebf480f3f9e07c57c670c6df406aeb72 HEAD -- tests/test_static_ui.py
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0, дерево чистое, protected diff пуст. Полный список текущих изменений строго: tests/test_static_ui.py, .bridge/project_memory.md, docs/PLAN.md, docs/TECH_DEBT.md, docs/ACCEPTANCE.md, .bridge/tasks/task-44/task.md, .bridge/tasks/task-44/run.json. Никаких иных изменений или удалений. Сравнение author/report Task-43 содержит только шесть отчётных материалов; прежний полный discovery и UI regression применимы для неизменённых проверок. В изменённом тесте точное количество 10 вместо 9, дополнительно ровно один fetch("/api/dialogs/turn/stop"; все старые проверки сохранены. Не ослаблять проверку до >= или удаления лимита. run.json schema_version=1, task/branch/worktree=44, launch/stop идентичны task-43 кроме идентификаторов, backend/__main__.py доступен, python -B -m backend, loopback 8768, ручная остановка только собственного процесса, без нового скрипта. Проверить строгий JSON, обязательные поля, отсутствие опасных команд, сохранность прежних run.json; не запускать GUI CBM.

Для единственного целевого прогона использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Preflight для единственного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l44-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

## 2. Единственный целевой Python gate

~~~powershell
& $py -B -m unittest discover -s tests -p 'test_static_ui.py' -v
~~~

Ожидается 7/7 PASS, exit 0, без failure/error/skip. Выделить test_scope_and_tokens: все 10 вызовов fetch и единственный новый stop endpoint, сохранение прежних endpoint checks, отсутствие внешних клиентских хранилищ/неразрешённых сетевых механизмов. Остальные проверки модуля: markup, navigation, settings/cost, offline fixture builders (внутри существующего теста), run contract, наличие документов. Указать фактический count/exit/время. При FAIL зафиксировать имя, expected/actual и безопасный traceback; TESTER не исправляет. Если проверка неизменности или preflight не прошла, gate FAIL/NOT_EXECUTED по фактам, не переносить результаты автоматически.

## 3. Границы и решение о продвижении

Полный discovery Task-43 (193, один failure) и Node 33/33 PASS — исторические факты. При доказанной неизменности остальных 186 Python-тестов, runtime-кода, UI и fixtures и той же подтверждённой среде целевого прогона, не назначены повторный 12-минутный discovery, отдельный запуск builders/Node, повтор real browser/provider/voice. Это не пропуск назначенных проверок Task-44 и не новый PASS по историческим результатам; перечислить их отдельно как применимые доказательства, а реальную ручную приёмку как остающуюся OPEN, не утверждать её выполнение. ON_TRACK при PASS §1–2: единственный FAIL Task-43 устранён, обязательная автоматическая часть подтверждена совокупностью Task-43 и Task-44. Следующая точка — ручная приёмка владельца по ACCEPTANCE §§2–11, прежде всего один ограниченный текстовый запрос, без автоповтора. Этап 11 не принят, без merge, CI/GHCR/VPS. Счётчик прогресса только CBM.

TESTER сохраняет только разрешённые отчётные материалы в task-44, без ключей, личных данных, приватных путей или сырых пользовательских журналов. CBM публикует отчёт и FINAL. Не менять Git и приложение.
