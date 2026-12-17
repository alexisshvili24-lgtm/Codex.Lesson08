# Task-36 — этап 11: независимая проверка повреждённого JSONL и освобождения listener

Task-35 / PR #35, RUN d32c3f1b-dfc6-45c6-99b9-c084220850ee, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD 8314ef657fff935f5bd5071e7eaa2b6f25ed2962, подтверждённый итоговый SHA 3eeae56be9c022b0c3689f61a3d177c5557c9659; report-only commit. result.md, все шесть логов и три diagnostic файла прочитаны. Probe 16/16 PASS 37.000 s, exit 0, 16 timing pairs, Python 3.14.10/SQLite 3.50.4/pins/pip check/nested fsync PASS. Исторический FileNotFoundError task-34 не воспроизвёлся, причина не установлена. Два live HTTP прогона дали по 126 PASS до cleanup: health/assets, все страницы/снимок/append/refresh, полный экспорт/длина/порядок/маскирование/неизменность, границы, no-key STT/TTS, отсутствие платных вызовов/аудиофайлов. Оба собственных процесса завершены, но немедленный connect_ex после exit вернул успех; CHECK_FAILED owned_listener_released, позднее read-only проверка LISTENING отсутствовал (по отчёту, без отдельного raw лога). Причина задержки/аномалии не установлена, не доказан дефект приложения. Отдельный corrupted-log HTTP не достигнут, хотя ASGI test task-33 PASS. IAB timeout, Chrome headless без DOM marker/exit; реальные браузерные сценарии NOT_EXECUTED. Manager PARTIAL_REPORT SAFE/INCOMPLETE; TESTER в result.md ON_TRACK, в служебном сообщении NOT_EVALUATED, сохраняем различие и согласны с фактическим продвижением. Два полных 168/168 task-34, 2/2 целевых и Node 31/31 task-33 — исторические PASS с неизменными входами.

Task-36 — только завершение независимой проверки повреждённого журнала и освобождения тестового listener. NORMAL_RESULT DELIVERY_ID 1753c440-06bf-4f31-ae9f-58b6a8e9e18c; источник 3eeae56be9c022b0c3689f61a3d177c5557c9659, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. В tests/task35_diagnostics.py добавлен независимый режим corrupt (не повторяет предыдущие 126 проверок), после штатного собственного startup/health — append broken-json только в синтетический журнал, GET export=503, нет attachment/утечки, no-store, исходник неизменен. После подтверждённого выхода только собственного процесса — bounded наблюдение до 10 s: фиксировать каждый connect_ex, успешное освобождение только два последовательных явных отказа соединения (ECONNREFUSED/WSAECONNREFUSED), не любой ненулевой код. Если нет подтверждения, отдельно read-only сверить фактическую таблицу LISTENING по выбранному порту без публикации чужих PID, не повторять запуск и не приписывать дефект приложению без доказательств. Нет изменений приложения/БД/существующих unittest/Node/зависимостей/ТЗ. Не повторять 168/168, 16/16 и 126 PASS. Gate: подтверждённый corrupt HTTP и корректное освобождение либо конкретный остаточный блокер среды; при PASS переход к ручной приёмке, без новых автоматических task ради недоступного браузера. При остаточном блокере остановить автоматическую цепочку, обсудить проверку с владельцем, не считать непроведённое PASS. A-05–A-11/TD-01–TD-05 OPEN, no merge/CI/GHCR/VPS.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, task-35/task.md/result.md по закреплённой ревизии. TESTER только исполняет готовые проверки. Не изменять код, тесты, Git, зависимости, настройки Windows/CBM/защиты, рабочие данные. Никаких реальных ключей, устройств, платных вызовов. Не обращаться к 8768 или экземпляру владельца.

## 1. Git, run.json и изолированная среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 3eeae56be9c022b0c3689f61a3d177c5557c9659 HEAD
git diff --name-status 3eeae56be9c022b0c3689f61a3d177c5557c9659 HEAD
git diff --name-status 3eeae56be9c022b0c3689f61a3d177c5557c9659 HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-35 docs/TZ.md docs/TECH_DEBT.md
git diff --name-status 3eeae56be9c022b0c3689f61a3d177c5557c9659 HEAD -- tests
~~~

HEAD=TASK_HEAD_SHA; оба ancestry exit 0; защищённый diff пуст, tests diff только tests/task35_diagnostics.py (не входит в unittest discovery). Общий diff текущей итерации ограничен пятью файлами: tests/task35_diagnostics.py, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-36/task.md и run.json. Сохранены предыдущие task/run/result/test-results и накопленные изменения относительно main. Сверить JSON run.json v1: task/branch/worktree 36; launch/stop точно наследуют task-35, backend/__main__.py доступен, working_directory ".", штатный порт 8768 неизменен. Не запускать GUI CBM. Исторические результаты 168/168 дважды, 2/2, probe 16/16, Node 31/31/builders и 126 HTTP PASS дважды применимы при проверенной идентичности входов, не выдавать за новые прогоны и не повторять.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l36-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

## 2. Только оставшийся HTTP сценарий

~~~powershell
& $py -B tests/task35_diagnostics.py corrupt
~~~

Один запуск, outer deadline 100 s, stdout/stderr и exit сохранить безопасно. Изолированная синтетическая БД/журнал, собственный backend через --port 18768..18778, health и startup marker от этого процесса. Ожидается:
- filesystem_preflight, own_server_started, own_server_health, health_stage10, health_no_store, own_startup_audit PASS;
- corrupt_export_rejected (503), no_partial_attachment, corrupt_source_preserved, corrupt_export_no_store PASS;
- owned_process_stopped PASS; после exit bounded RELEASE_OBSERVATION (elapsed_seconds, connect_ex) до 10 s. Успех только два последовательных явных ECONNREFUSED/WSAECONNREFUSED. Timeout/permission error не доказывают освобождение. Успешный socket connect не игнорировать;
- owned_listener_released PASS, CORRUPT_HTTP_AND_RELEASE_PASS и exit 0.

Не повторять пробу при установленном сбое. Если release assertion FAIL, сохранить полную последовательность и независимую read-only проверку LISTENING выбранного порта через штатный доступный инструмент Windows (например Get-NetTCPConnection -State Listen с фильтром только выбранного порта; фиксировать факт/число совпадений, не публиковать чужие PID или адреса). Не прекращать чужой процесс, не менять сетевые настройки; если таблица недоступна, указать точный blocker. Сверить принадлежность и завершение собственного процесса; если реально остался собственный тестовый процесс, штатно завершить только его, не скрывать исходный FAIL. Не называть отсутствие LISTENING позднее доказательством немедленного release и не подменять FAIL статусом PASS. Если сам HTTP не выполнен, отметить конкретный NOT_EXECUTED и безопасную причину. Не повторять все предыдущие тесты. Не публиковать сырой журнал, содержимое окружения, секреты и локальные пути.

## 3. Gate и передача владельцу

Текущая проверка закрывает только ранее неисполненный corrupted-log HTTP и воспроизводившуюся проверку release. При PASS оба целевых пункта подтверждены, предыдущие PASS сохраняются по неизменным входам. При FAIL или невозможности инструментального подтверждения — остановить автоматическое повторение, передать фактическое наблюдение владельцу; дальнейший подход требует анализа, не маскировать ошибку. Реальный браузер: оценить доступность разрешённых инструментов в текущей среде; при отсутствии нового доступного способа зафиксировать NOT_EXECUTED, не повторять заведомо недоступные сценарии. Если доступен, выполнить ранее согласованные журнал/экспорт, viewport 1440/320, zoom 200%, клавиатура и TD-01–TD-05 по docs/ACCEPTANCE.md с синтетическими данными. Не использовать профиль/устройства/системный ввод владельца, не устанавливать инструменты и не обходить защиты. Реальные интеграции и полная локальная приёмка остаются открыты. После результата ChatGPT останавливает автоматическую цепочку для ручной приёмки либо согласования остаточного блокера; новых функциональных задач, merge, CI/GHCR/VPS не начинать. Сохранить отчёт только в текущем attempt, машинный контракт FINAL не менять.
