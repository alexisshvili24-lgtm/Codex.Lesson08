# Task-31 — этап 10: актуализация теста миграции SQLite и полный автоматический gate

Task-30 / PR #30: RUN 8f885b1a-1aa8-4a02-9f25-9812fb51e963, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED, содержательная оценка TESTER ON_TRACK. Авторский HEAD eca6f52fcf70fc1cbbd300eb45e11172d732a71a, подтверждённый итоговый SHA dd2e372c2648f7f02cbd5bd85c798a3914219912; report-only commit. result.md, все шесть логов и три diagnostic файла проверены. Среда/Git/run.json PASS по отчёту; target TTS 11/11 (48.568 s), Node 31/31, оба builder, live HTTP 32/32 PASS. В обоих полных Python наборах 162/163 (runner 472.670 s, 163 совпадающие уникальные пары timing; discovery 454.343 s), exit 1, один и тот же FAIL test_mcp.MigrationTests.test_v1_migration_preserves_rows_and_restart, tests/test_mcp.py:356: ожидается user_version=5, получено 6. Остальные проверки этого теста после assertion не выполнены, поэтому сохранность v1 данных до рестарта именно этим тестом пока не подтверждена. Все пять новых тестов интеграции TTS и v5→v6 PASS. Причина единственного обнаруженного FAIL — оставшееся старое ожидание в тесте после согласованной миграции схемы до v6, пропущенное разработчиком при task-30. SCHEMA_VERSION=6 и цепочка v1→v6 подтверждены исходниками. PARTIAL_REPORT SAFE только для реального браузера (IAB ERR_CONNECTION_TIMED_OUT, Playwright/Puppeteer недоступны) и реальных Polza/устройств/звука NOT_EXECUTED. Автоматический gate этапа 10 пока открыт. Не менять формальный NOT_EVALUATED и исторические FAIL.

Task-31 — точечное завершение автоматического gate этапа 10. NORMAL_RESULT DELIVERY_ID 112e0092-cde5-4df9-a480-545720b490f0; источник dd2e372c2648f7f02cbd5bd85c798a3914219912, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. В tests/test_mcp.py исправлено только устаревшее ожидаемое значение конечной версии 5→6. Все исходные проверки сохранения 21 брони, диалогов, processed_operations, integrity_check, foreign_key_check, повторного initialize и rollback остаются без изменений. Дополнен существующий статический контракт run.json (число тестов не увеличено). Никаких изменений приложения, схемы, SQL, TTS, STT, UI, зависимостей, ТЗ, технического долга, старых заданий и отчётов. Проверить обе MigrationTests 2/2, полный runner и независимый discovery 163/163 каждый. Task-30 TTS 11/11, Node 31/31, оба builder, HTTP 32/32 использовать как уже полученные доказательства при точной неизменности всех их входов/кода; не выдавать за новый прогон и не повторять без причины. Реальный браузер, устройства, три модели/голоса Polza и реальные расходы остаются ручными проверками этапа 11. Переход к этапу 11 — после успешного автоматического gate и нового NORMAL_RESULT. Никаких merge/CI/GHCR/VPS до приёмки. A-05–A-11/TD-01–TD-05 OPEN.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, .bridge/tasks/task-30/task.md и result.md. TESTER только исполняет готовые проверки. Не изменять приложение, тесты, Git, CBM, защиту, зависимости или рабочие данные. Не использовать реальные ключи, платные запросы и физические аудиоустройства.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l31-"+[guid]::NewGuid())))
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
& $py -B -c "from pathlib import Path; import os,tempfile,sys; from backend.config import Config,ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED=True')"
& $py --version
& $py -B -c "import sys,sqlite3; from pathlib import Path; from importlib.metadata import version; expected=Path(r'D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe').resolve(); assert Path(sys.executable).resolve()==expected; assert sys.version_info[:3]==(3,14,10); assert sys.prefix!=sys.base_prefix; print('Interpreter verified'); print('SQLite:',sqlite3.sqlite_version); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); actual={name:version(name) for name in pins}; print('Direct dependencies:',actual); assert actual==pins; print('Transitive:',{name:version(name) for name in ('anyio','pydantic','starlette','opentelemetry-api')}); import fastapi,uvicorn,tzdata,mcp,cryptography,httpx,anyio,pydantic,starlette"
& $py -B -m pip check
~~~

Ожидается exit 0 каждой команды, Python 3.14.10, SQLite 3.50.4 (если отличается — сообщить, не менять), pins fastapi==0.165.1, uvicorn==0.55.0, tzdata==2026.6, mcp==1.30.0, cryptography==51.0.1, httpx==0.29.0. Срок каждой preflight команды до 30 секунд собственного процесса. В новой shell/elevated-сессии заново установить/проверить переменные и изоляцию, не полагаться на предыдущий вызов. Перед каждым отдельным тестом выполнить проверку ISOLATED=True с его свежим корнем; версии и pip check повторять при фактической смене интерпретатора/контекста. Если preflight FAIL, не запускать функциональные тесты в ошибочной среде. При конкретном отказе песочницы и только если политика разрешает, использовать штатный минимальный запрос разрешения §7.1 codex.md; не считать прежний допуск универсальным. Зафиксировать режим исполнения каждого прогона и причину изменения режима. Не менять защиту Windows, Defender, sandbox, политики или файловую систему.

Отчёты: сохранять диагностически достаточные stdout/stderr, имена тестов, фактические длительности, exit codes, стек с относительными именами файла/функции/строками и итоговые счётчики. Не публиковать реальные ключи, значения env, пользовательские профили, приватные ID/пути с локальными именами и sandbox ID, полные локальные журналы/БД или служебные журналы CBM. Локальные абсолютные пути в разрешённых логах обозначить нейтральными метками TEST_ROOT/WORKTREE/TEST_RUNTIME; не скрывать фактическую ошибку, код и строку. Если материал нельзя безопасно опубликовать, зафиксировать ограничение и безопасное диагностическое резюме штатным способом, не обходить проверку конфиденциальности. Не удалять или редактировать прежние отчёты. Все отчётные файлы этой попытки только в разрешённом каталоге текущего task.

## 1. Git и неизменность функциональности, run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor dd2e372c2648f7f02cbd5bd85c798a3914219912 HEAD
git diff --name-status dd2e372c2648f7f02cbd5bd85c798a3914219912 HEAD
git diff --name-status dd2e372c2648f7f02cbd5bd85c798a3914219912 HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-30 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
git diff dd2e372c2648f7f02cbd5bd85c798a3914219912 HEAD -- tests/test_mcp.py tests/test_static_ui.py
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0. Предпоследний diff пуст. Изменения только tests/test_mcp.py (одна строка, ожидание версии 6), tests/test_static_ui.py (добавление контракта нового run.json), docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-31/task.md/run.json. Накопленные изменения относительно main и все прежние отчёты сохранены. До тестов дерево чистое, после только разрешённые материалы попытки. run.json schema 1, task/branch/worktree 31, launch/stop точно наследуют task-30, backend/__main__.py доступен, StaticContract.test_offline_ui_fixture_contract плюс отдельная read-only проверка JSON. Не запускать GUI CBM. Убедиться, что тесты/fixtures/builders, используемые ранее в TTS target, Node и live HTTP, а также приложение и requirements.txt побайтно не изменены относительно подтверждённого отчёта task-30. При этом сохранить 11/11 target, 31/31 Node и 32/32 HTTP как исторически подтверждённые результаты, не как новые запуски. Если проверка идентичности не проходит, остановить gate и сообщить конкретное расхождение.

## 2. Целевой тест миграции и оба полных набора

В каждом свежем TEMP, ISOLATED=True; без внешней сети.

~~~powershell
& $py -B tests/run_suite.py --case test_mcp.MigrationTests --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Целевой набор 2/2 (сохранение v1 и rollback); после устранения старого assertion должны реально выполниться последующие проверки сохранения всех 21 исходных и пользовательских броней, диалогов, пустого processed_operations, integrity_check, foreign_key_check и повторной инициализации без пересоздания данных. Оба полных набора 163/163, exit 0, без failures/errors/skips; для runner 163 уникальных совпадающих пар timing. Подтвердить также новые тесты TTS HTTP и v5→v6, прежние тесты бронирований, MCP, расходы, журнал, static contract run.json. Сохранить фактические exit, время, полные безопасные per-case строки. Захват task-24 §2 как в task-29/30, в том же tool-сеансе, fresh TEMP для каждого, outer deadline 630 s только для получения runner watchdog; discovery 600 s. Никаких слепых повторов, дальнейшего повышения timeout или отключения fsync/audit. Зафиксировать причины FAIL с безопасным стеком. Не публиковать реальные логи/БД, аудио/Base64, ключи. Миграции только на синтетических временных БД, не на рабочей.

## 3. Браузер и подтверждённые регрессии

Если идентичность §1 подтверждена, не повторять успешные target TTS, Node или live HTTP из task-30 только ради повторения. Полный Python включает target TTS. Для актуальной оценки доступности изолированного браузера проверить доступные разрешённые средства; при доступности построить offline HTML fixture из неизменных файлов через:

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage10-final-ui.html"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
~~~

Выполнить те же 31 сценарий §3 task-30 в реальном изолированном DOM, 1440/320, zoom 200%, клавиатура/фокус, длинный текст. Fixture подменяет микрофон, Audio, URL и transport; реального звука/сети нет. При актуальной недоступности конкретный NOT_EXECUTED, не обходить ограничения, не использовать пользовательский профиль, системный ввод, прокси/туннели и новые установки. Не считать Node DOM-model настоящим браузером. Если для fixture требуется временный loopback сервер, использовать только собственный разрешённый временный сервер, остановить его и подтвердить освобождение listener.

## 4. Gate

Для автоматического gate этапа 10 необходимы 2/2 MigrationTests, оба полных набора 163/163 без ошибок/пропусков, run.json/ancestry PASS, подтверждённая неизменность входов task-30 TTS/Node/HTTP и их уже полученные PASS, отсутствие блокирующих дефектов. Реальные браузер, микрофон, звук, действительные TTS голоса, расходы и Polza не проверены и остаются на этапе 11. A-05–A-11/TD-01–TD-05 остаются открыты до владельца. Не считать NOT_EXECUTED PASS. При FAIL зафиксировать имя, ошибку и фактический шаг, не исправлять код в TESTER. Не начинать этап 11 в этой итерации и не выполнять merge/CI/GHCR/VPS. Формальный progress_status по режиму CBM, машинный контракт FINAL не изменять.
