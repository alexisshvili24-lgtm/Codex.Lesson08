# Task-38 — этап 11: исправление fixture подтверждения и независимый HTTP gate очистки журнала

Task-37 / PR #37, RUN 2df9b39b-c1c0-4338-aa6f-470166791b1a, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD f534363993926b342e8c30149681fcb6847643c3, подтверждённый итоговый SHA b91e291e8cd6590231fac2e5cafbf71122590a6d; report-only commit. result.md, все 9 логов attempt-01 и три Manager diagnostic файла прочитаны. Git/run.json, Python 3.14.10/SQLite 3.50.4/pins/pip check/preflight PASS; целевые 4/4 (5.863/0.017/4.801/5.280 s), JournalView 9/9 (2.895 s), runner/discovery 174/174 (503.981/512.031 s), exit 0, 174 timing pairs; оба reply-order PASS. Оба builders PASS. Node 19 PASS, один FAIL «cancel sent destructive request», 12 voice/TTS NOT_EXECUTED, exit 1. Независимая локализация по исходникам закреплённого SHA: tests/settings_ui_fixture.js дважды присваивает window.confirm; строка 26 возвращает clearConsent, строка 254 перезаписывает её общим consent, который после платного probe равен true. Поэтому симулятор не возвращает false на отмену очистки. app.js сохраняет ранний return при false; наблюдение не доказывает ошибку настоящего браузера, но UI gate не пройден. Реальный браузер и самостоятельный live HTTP сценарий NOT_EXECUTED (последний отсутствовал в task-37). Manager PARTIAL_REPORT SAFE/INCOMPLETE, TESTER в result.md ON_TRACK, в служебном сообщении NOT_EVALUATED; фактическое продвижение подтверждено, этап 11 не принят. Исторический listener release FAIL task-36 остаётся открытым, более поздняя таблица LISTENING не доказывает немедленное освобождение.

Task-38 — этап 11, NORMAL_RESULT DELIVERY_ID 903665b2-9da1-47c9-af06-a51c086e0c22, источник b91e291e8cd6590231fac2e5cafbf71122590a6d, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Исправляется исключительно тестовый fixture: один dispatcher подтверждений по точному тексту, независимые key/probe/journal consent, проверка факта каждого вызова confirm и его решения, отсутствие запроса/изменения/обновления при отмене, точное число запросов после отказа/успеха. Устранена причина неверной симуляции; не ослаблены проверки и не изменён app.js. В tests/task35_diagnostics.py добавлен независимый режим clear: реальный локальный HTTP новой операции на свежей синтетической БД/JSONL, семь отрицательных запросов, подтверждённая очистка, audit, snapshot, export, сохранность БД и диалога, отсутствие платных вызовов. Прежние режимы неизменны по поведению; новый режим проверяет завершение только собственного child, не повторяет заведомо проблемную старую проверку connect_ex, отдельно фиксируется позднее состояние LISTENING. Старый FAIL не изменяется. Приложение, Python unittest, зависимости, БД schema, ТЗ и реестр долга неизменны. При идентичности входов использовать подтверждённые 174/174 дважды, 4/4 и 9/9 из task-37 как исторические PASS, не повторять ради формальности; оба builders и Node 32/32 должны пройти вновь. Реальный браузер проверить доступным разрешённым способом без обходов; если недоступен, NOT_EXECUTED. При PASS функционального gate перейти к ручной приёмке, не запускать новые автоматические задания только ради недоступной среды. A-05–A-11/TD-01–TD-05 открыты. No merge/CI/GHCR/VPS.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, docs/CHAT.md, docs/LOGGING.md и .bridge/tasks/task-37/task.md/result.md по закреплённой ревизии. TESTER только исполняет подготовленные проверки, не исправляет исходники/тесты, не меняет Git, зависимости и рабочие данные. Никаких реальных ключей, устройств, платных вызовов. Не обращаться к 8768 или экземпляру владельца.

## 1. Git, run.json и среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor b91e291e8cd6590231fac2e5cafbf71122590a6d HEAD
git diff --name-status b91e291e8cd6590231fac2e5cafbf71122590a6d HEAD
git diff --name-status b91e291e8cd6590231fac2e5cafbf71122590a6d HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-37 docs/TZ.md docs/TECH_DEBT.md
git diff --name-status b91e291e8cd6590231fac2e5cafbf71122590a6d HEAD -- tests
~~~

HEAD=TASK_HEAD_SHA; ancestry exit 0; защищённый diff пуст, тестовый diff только tests/settings_ui_fixture.js и tests/task35_diagnostics.py. Изменения текущей итерации ограничены шестью файлами: эти два тестовых файла, docs/PLAN.md, .bridge/project_memory.md и task-38/task.md/run.json. Сохранены предыдущие task/run/result/test-results; отдельно сверить накопленные изменения относительно main. run.json v1 task/branch/worktree=38, launch/stop идентичны task-37 кроме идентификаторов, backend/__main__.py и working_directory доступны, порт 8768 сохранён; GUI не запускать. Все входы прежних 174 unittest неизменны по смыслу (fixture JS не исполняется Python suite, но его текст участвует в builder contract). Повторить только Python static/preview/task4 проверки, затрагивающие содержимое UI fixtures, а не оба полных 174; остальные результаты task-37 применимы при проверенной идентичности исходников/зависимостей, не выдавать за новый прогон. Не повторять 4 целевых, JournalView 9/9 или старые 126 HTTP.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l38-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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





## 2. Целевой UI gate

В свежем разрешённом TEMP на каждый отдельный запуск, без внешнего API:

~~~powershell
& $py -B tests/run_suite.py --case test_static_ui --timeout 120 --timings
& $py -B tests/run_suite.py --case test_preview_contract --timeout 120 --timings
& $py -B tests/run_suite.py --case test_task4_contract --timeout 120 --timings
~~~

Все относящиеся к fixture и статическим контрактам тесты должны быть PASS, exit 0. Отдельно в свежем TEMP:

~~~powershell
& $py -B tests/build_settings_ui_fixture.py --output (Join-Path $testRoot 'fixture.html')
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output (Join-Path $testRoot 'fixture.json')
node tests/run_settings_ui_node.js (Join-Path $testRoot 'fixture.json')
~~~

Оба builder PASS; Node DOM-model 32/32 PASS, exit 0. Первопричина проверяется статически: один window.confirm dispatcher, точные три сообщения, три независимых consent. Сценарий удаления ключа: отказ — нет DELETE, затем явное согласие — ровно один DELETE. Платная проверка: отказ — нет POST, согласие — ровно один синтетический POST. При consent key/probe=true и journal=false — фактически вызван confirm journal=false, ноль POST очистки, прежние записи/статус сохранены и нет refresh. Затем journal=true с синтетическим HTTP отказом — ровно один POST, ошибка, данные fixture сохранены. Повторное отдельное согласие и успех — ещё ровно один POST, первая страница с clear event, нет старого текста, нет платного turn. Должны быть выполнены и оставшиеся 12 voice/TTS сценариев, а не только новый тест. Записать PASS/FAIL/NOT_EXECUTED, exit, конкретный assert при сбое. Не менять тесты ради формального PASS. Node не является реальным браузером.

## 3. Только новый live HTTP сценарий

В свежем разрешённом TEMP, outer deadline 150 s:

~~~powershell
& $py -B tests/task35_diagnostics.py clear
~~~

Режим clear использует отдельный свободный loopback-порт 18768..18778, свой Popen backend, подтверждённый startup/health, синтетическую БД/JSONL. Ожидается:
- approved_python_version, required_isolation, filesystem_preflight, own_server_started, own_server_health, health_stage10, health_no_store, own_startup_audit, created_isolated_dialog PASS;
- семь отрицательных HTTP запросов: отсутствующий/чужой Origin, чужой Host, отсутствующий X-Journal-Clear, неверный метод, query, body; корректный код, no-store, ни один байт журнала/БД не изменён;
- подтверждённый POST 200, cleared=true, ровно одна новая запись clear с предыдущим объёмом, БД byte-for-byte, новая страница, старый snapshot отклонён после append, полная новая выгрузка с точным Content-Length и маскированием, диалог сохранился, отсутствие платных запросов;
- CLEAR_HTTP_SCENARIOS_PASS, owned_process_stopped PASS, CLEAR_HTTP_AND_OWN_PROCESS_STOP_PASS, exit 0. Режим не повторяет прежнее немедленное connect_ex наблюдение; явно печатает IMMEDIATE_RELEASE_NOT_RETESTED. Это НЕ PASS прежнего release gate. После завершения отдельно штатной read-only таблицей LISTENING для напечатанного порта проверить число совпадений, например netstat -ano -p tcp, без публикации чужих PID/адресов, не трогать чужие процессы. Сохранить результат как отдельное позднее наблюдение, не выдавать за доказательство немедленного release. При недоступности таблицы зафиксировать NOT_EXECUTED. Старый FAIL task-36 сохраняется, не запускать старые режимы снова без причины.
- Если HTTP доступ запрещён текущей средой, использовать только штатный механизм разрешения по codex.md при доступности, иначе конкретный NOT_EXECUTED; не менять настройки сети или защиты, не повторять вслепую. Раздельно фиксировать результат HTTP сценариев и завершения собственного процесса.

## 4. Реальный браузер и Gate

Оценить доступность разрешённых инструментов в текущей среде. Не повторять запрещённый file:// URL и не обходить политику. Если разрешённый HTTP loopback браузер доступен, использовать только свой изолированный синтетический backend со свежими DB/log путями и свободным портом из разрешённого диапазона, без реальных ключей. Выполнить Settings -> журнал: открыть, сохранить старую страницу, нажать очистку и отменить нативное подтверждение (нет POST/очистки, старый текст); подтвердить и увидеть только новую запись, дальнейшие append/refresh и выгрузку; проверить сохранность изолированного диалога, клавиатуру/фокус, 1440/320/200% zoom, контраст и TD-01–TD-05 по docs/ACCEPTANCE.md, насколько разрешено инструментом. Для синтетического полного fixture использовать только реально разрешённый способ; при недоступности отметить точный NOT_EXECUTED, не использовать пользовательские профили/устройства/системный ввод, не устанавливать инструменты и не обходить ограничения. Сохранить фактическое наблюдение, не выдавать Node/ASGI за реальный браузер.

Gate: целевые UI/static/Node проверки должны быть PASS, новый live HTTP сценарий подтверждён либо указан конкретный блокер среды; при FAIL сообщить конкретный результат и остановиться. Предыдущие Python PASS сохранены при неизменных входах и не выдаются за новые прогоны. При функциональном PASS и отсутствии продуктового дефекта передать владельцу для ручной приёмки A-05–A-11, не продолжать бесконечные автоматические попытки только ради недоступного браузера/исторического listener. Все A-05–A-11/TD-01–TD-05 остаются открыты до фактической проверки; никакого merge, CI/GHCR/VPS по этому заданию. Публикация отчётов только CBM по неизменному машинному контракту.
