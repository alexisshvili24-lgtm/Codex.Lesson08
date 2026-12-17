# Task-32 — этап 11: финальная локальная регрессия и материалы приёмки

Task-31 / PR #31: RUN 2426fa64-3170-4318-ba72-ecafc2d74309, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 9eb357493caab8aa7ca900870f27a13fc88f218e, подтверждённый итоговый SHA a993570d21f86c0f6782ad5d167ecf1a57126096; report-only commit. result.md, все восемь логов и три diagnostic файла проверены. Среда Python 3.14.10, SQLite 3.50.4, pins/pip check, изоляция, Git/run.json PASS. MigrationTests 2/2 (3.401 s), runner 163/163 (458.301 s, 163 уникальных совпадающих пар), независимый discovery 163/163 (457.786 s), все exit 0, без FAIL/error/skip. Исправление старого ожидания версии схемы подтверждено; сохранность v1 данных, rollback и повторная инициализация теперь PASS. TTS 11/11, Node 31/31, оба builder и HTTP 32/32 из task-30 применимы по проверенной идентичности входов; не новые запуски. Offline HTML builder PASS, фактический браузер NOT_EXECUTED: новый временный loopback 62890 недоступен IAB (ERR_CONNECTION_TIMED_OUT); собственный сервер остановлен. PARTIAL_REPORT SAFE/INCOMPLETE для реального браузера и фактических провайдеров/устройств/расходов, не для завершённых автоматических проверок. Автоматический gate этапа 10 принят, ручная приёмка всех 5–10 остаётся открытой. Формальный NOT_EVALUATED не переписываем.

Task-32 — этап 11: финальная локальная регрессия и материалы ручной приёмки. NORMAL_RESULT DELIVERY_ID 119a9d0a-2a3c-4798-a11b-3a586f49b7f0; источник a993570d21f86c0f6782ad5d167ecf1a57126096, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Не добавлять функции, не менять приложение, схему, модели, зависимости, настройки безопасности и согласованные требования. Актуализированы README и единая инструкция docs/ACCEPTANCE.md с матрицей §14 ТЗ, TD-01–TD-05 и A-05–A-11, демонстрацией и разделением TESTER/владельца. Обязательный финальный runner и discovery 163/163, 31/31 Node, оба builder, live HTTP без ключа, изолированный браузер при доступности, проверка документации/run.json и сохранности истории. Реальные платные вызовы, устройства, проверка ключа пользователя и фактическая ручная приёмка — только владелец, после отчёта. Непроведённые проверки не считать PASS. Не закрывать записи технического долга без доказательств, не менять список голосов без проверки фактической совместимости. При FAIL исправить текущий этап; при PASS представить владельцу результат и сценарии приёмки, остановить автоматическую разработку до решения владельца. Не выполнять merge до явной приёмки; этапы 12–13 только после отдельного согласия.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, README.md, docs/ACCEPTANCE.md, .bridge/tasks/task-31/task.md и result.md. TESTER исполняет готовые проверки, не меняет код, тесты, Git, CBM, защиту, зависимости или рабочие данные. Никаких реальных ключей, платных запросов и физических аудиоустройств.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l32-"+[guid]::NewGuid())))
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

## 1. Git, документация и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor a993570d21f86c0f6782ad5d167ecf1a57126096 HEAD
git diff --name-status a993570d21f86c0f6782ad5d167ecf1a57126096 HEAD
git diff --name-status a993570d21f86c0f6782ad5d167ecf1a57126096 HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-31 docs/TZ.md docs/TECH_DEBT.md
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0, последний diff пуст. Изменения относительно task-31 report только README.md, docs/ACCEPTANCE.md, docs/PLAN.md, .bridge/project_memory.md, tests/test_static_ui.py (добавление контракта task-32 без нового метода), .bridge/tasks/task-32/task.md/run.json. Накопленные изменения относительно main и все прежние отчёты сохранены. До тестов дерево чистое, после только разрешённые материалы попытки. run.json schema 1, task/branch/worktree 32, launch/stop точно наследуют task-31, backend/__main__.py доступен, StaticContract.test_offline_ui_fixture_contract плюс отдельная read-only проверка JSON. Не запускать GUI CBM. Сверить README/ACCEPTANCE с фактическими исходниками и ТЗ: пути/команды, назначения моделей, выключение TTS, невыдуманные статусы, полная матрица §14 и TD/A, локальный запуск/остановка, расходы/unknown и отсутствие реальной приёмки, ограничения секретов. Ссылки на локальные документы существуют. Не исправлять самостоятельно расхождения, фиксировать FAIL. Нет новых CI/Docker/GHCR/VPS файлов; не создавать поставку.

## 2. Финальная автоматическая регрессия

В каждом свежем TEMP, ISOLATED=True; без внешней сети. Повторная полная регрессия предусмотрена этапом 11, не цикл улучшений.

~~~powershell
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Оба набора 163/163, exit 0, без failures/errors/skips; для runner 163 уникальных совпадающих пар timing. Включая миграции v1/v5→v6 и rollback, бронь/отмена/конкуренция/MCP, поток/валидация, STT 9, TTS 11, TTS HTTP и v5 migration, расходы, журнал, секреты и run.json. Сохранить фактические exit, время, полные безопасные per-case строки. Захват task-24 §2 как в task-31, в том же tool-сеансе, fresh TEMP для каждого, outer deadline 630 s только для получения runner watchdog; discovery 600 s. Никаких слепых повторов, дальнейшего повышения timeout или отключения fsync/audit. Зафиксировать причины FAIL с безопасным стеком. Не публиковать реальные логи/БД, аудио/Base64, ключи.

## 3. UI regression

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage11-ui.html"
$fixtureTree=Join-Path $testRoot "stage11-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Оба builder PASS, Node 31/31, все имена. Повторить все 31 синтетических сценариев task-30 §3. При доступности текущего разрешённого изолированного браузера открыть свежий offline HTML и выполнить те же 31 сценарий реального DOM. При наличии доступных возможностей браузера выполнить TD-01–TD-05 по docs/ACCEPTANCE.md §4, 1440/320, zoom 200%, keyboard/focus, контраст, длинный текст, reduced-motion и временное изменение токена только в изолированном fixture/стенде без изменения файлов. Сохранить конкретные измерения/наблюдения, при отсутствии инструмента — отдельный NOT_EXECUTED каждого пункта, не объединять всё в неподтверждённый PASS. Использовать текущую доступность, не считать прежний IAB timeout запретом других разрешённых браузеров. Не устанавливать новые зависимости, не использовать пользовательские профили, системный ввод, прокси/туннели. DOM-model не является браузером. Fixture подменяет микрофон, Audio, URL и транспорт, не использует реальный звук или сеть.

## 4. Live HTTP без ключа

Повторить точные сценарии task-30 §4 на свежих синтетических путях, свободный loopback8768, только собственный backend через утверждённый Python -B -m backend. Ожидается 32/32 ранее согласованных проверок, включая health stage10, defaults off/voice null/absent key, catalog voices_verified=false, assets SHA/no-store, чистый диалог, TTS no fresh grant/extra text/extra query/foreign Host/Origin, no-key STT, MIME/container/query validation, private paths, структурный metadata-only audit без raw/Base64, отсутствие аудиофайлов, остановку и свободный listener. Использовать ровно синтетические байты и данные, без ключа/моделей/микрофона. Дополнительно при доступном реальном браузере открыть этот же no-key стенд, проверить фактический network trace TD-01, навигацию и сохранённые синтетические диалоги; не делать внешних платных запросов. При ограничении инструмента — конкретный NOT_EXECUTED; не обходить. Сохранять отдельные безопасные строки по каждому сценарию. Собственный сервер остановить, подтвердить освобождение listener.

## 5. Gate этапа 11

Проверяемая готовность к ручной приёмке: оба Python 163/163, оба builder, Node 31/31, live HTTP 32/32, run.json/Git и документация PASS, отсутствие блокирующих дефектов; если инструмент недоступен, фиксировать ограничение без ложного PASS и отдельно оценивать готовность. Для браузера и TD-01–TD-05 сохранить результаты каждого фактически проверенного критерия. Реальные ключи, Polza, устройства, качество голосов, фактическая тарификация и ручная приёмка не входят в TESTER — NOT_EXECUTED с причиной. A-05–A-11/TD-01–TD-05 не закрывать автоматически, ChatGPT сопоставит факты с требованиями и предложит владельцу проверку по docs/ACCEPTANCE.md после отчёта. Не считать этап 11 завершённым без решения владельца. Не создавать функции, не выполнять merge/CI/GHCR/VPS. При FAIL зафиксировать имя/ошибку/шаг; TESTER не исправляет. Формальный progress_status по режиму CBM, машинный контракт FINAL не изменять.
