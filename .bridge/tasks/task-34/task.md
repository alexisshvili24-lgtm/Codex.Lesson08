# Task-34 — этап 11: исправление порядка JSON-полей и live HTTP журнала

Task-33 / PR #33, RUN b5d3f7a6-f5fe-4f46-8d00-9d8ee4be310d, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 09823207661aae6c9a0f83283ea32170bd890ab7, report 731f82f36c96747f7625423788411fa0bdaf1b5e; десять файлов attempt-01 и три diagnostic файла проверены при обработке результата. Target journal 7/7, runner/discovery 166/166 (464.336/464.019 s), Node 31/31, оба builder, Git/run.json PASS. Live HTTP/реальный браузер NOT_EXECUTED: порт 8768 занят. Владелец подтвердил, что Task-32 продолжает работать, предоставил локальную выгрузку 6123 событий через read-only API. Воспроизведённая по записи 14.12.2026 09:42:18 +05:00 причина LLM_FACT_MISMATCH: корректный final JSON с action=visit, slots weekday=1/day_offset=1 и reply_text «Сколько будет гостей?» пришёл одним content frame, reply_text последним. HTTP 200, finish stop, MCP get_day_schedule weekday=1 успешен, серверный grounding совпадает с фактическим JSON; reply_prefix в llm_probe.py извлекал только первое поле, поэтому shown пуст и проверка dialog_agent.py ошибочно отклонила реплику. Создания брони не было. Финальный вызов actual 0.01875357 RUB. Исходный журнал, приватные ID и сырые ответы не публикуются. Автоматический gate предыдущего исправления частичный, ручная приёмка остаётся открытой.

Task-34 — этап 11: исправление блокирующего дефекта обработки корректного JSON. NORMAL_RESULT DELIVERY_ID 884979c9-6297-430a-87ca-8471606d585a; источник 731f82f36c96747f7625423788411fa0bdaf1b5e, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. В рамках прежнего согласованного исправления ручной приёмки: reply_prefix разбирает только верхнеуровневые поля, пропускает полные предшествующие значения JSONDecoder, поддерживает reply_text в любом месте, фрагментацию и escapes; выдаёт только реально полученный совпадающий с серверным ожидаемым текстом префикс. Промпт рекомендует первое поле, но порядок не является условием валидности. Финальная строгая schema, запрет дублирующихся ключей, сравнение action/slots/reply/stream и write grants неизменны. Для LLM_FACT_MISMATCH журнал содержит безопасные признаки конкретного несовпадения. Одиночный content frame нормальная реплика, не доказательство постепенного потока; probe сохраняет требование минимум двух реальных обновлений. Нет искусственной печати, изменения модели, повторного оплачиваемого запроса, смены БД, зависимостей или UI. 2 новых Python теста, расширены существующие prefix и wrong-facts, ожидаются 168/168 оба полных набора. TESTER воспроизводит обезличенный JSON без обращения к Polza. В эту же итерацию включить не выполненные live HTTP проверки task-33 на отдельном свободном loopback-порту через существующий --port, не трогать работающий экземпляр владельца. Node 31/31 и builders task-33 применимы при идентичности входов; не повторять ради формальности. A-05–A-11/TD-01–TD-05 OPEN, ручная приёмка после успешного отчёта.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, docs/CHAT.md, docs/LOGGING.md, .bridge/project_memory.md и task-33/task.md/result.md. TESTER только исполняет готовые проверки. Не изменять приложение, тесты, Git, зависимости, рабочие данные. Никаких реальных ключей, провайдеров, аудио или платных вызовов. Не читать, копировать или останавливать работающий Task-32 и не обращаться к его HTTP-порту. Не запускать GUI CBM.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l34-"+[guid]::NewGuid())))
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

## 1. Git, run.json, неизменность прочих компонентов

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 731f82f36c96747f7625423788411fa0bdaf1b5e HEAD
git diff --name-status 731f82f36c96747f7625423788411fa0bdaf1b5e HEAD
git diff --name-status 731f82f36c96747f7625423788411fa0bdaf1b5e HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-33 docs/TZ.md docs/TECH_DEBT.md requirements.txt backend/main.py backend/journal.py backend/llm_stream.py backend/dialog_store.py backend/schema.py backend/database.py backend/stt.py backend/tts.py backend/settings.py app.js index.html styles.css tests/settings_ui_fixture.js tests/build_settings_ui_fixture.py tests/run_settings_ui_node.js tests/test_journal_view.py
~~~

HEAD=TASK_HEAD_SHA; оба ancestry exit 0; последний diff пуст. Изменения только backend/llm_probe.py, backend/dialog_agent.py, tests/test_llm_probe.py, tests/test_dialog_agent.py, tests/test_static_ui.py, docs/PLAN.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-34/run.json и .bridge/tasks/task-34/task.md. Предыдущие отчёты сохранены. run.json task/branch/worktree 34, запуск/остановка точно наследуются, проверка StaticContract и отдельная read-only сверка. Никаких CI/Docker/GHCR/VPS/merge. Входы UI Node/builders task-33 идентичны; их 31/31 и два builder PASS учитывать как исторические, не новый запуск. До тестов дерево чистое, после только разрешённые материалы попытки.

## 2. Автоматические тесты

В каждом свежем TEMP, ISOLATED=True; без внешней сети.

~~~powershell
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_reply_order --timings --timeout 120
& $py -B tests/run_suite.py --case test_llm_probe --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Целевой набор двух новых dialog tests 2/2 (если runner требует точное имя, выполнить оба отдельно: test_reply_order_replays_real_tomorrow_single_content_frame и test_reply_order_streams_late_field_and_rejects_changed_slots), probe suite 16/16, полные наборы 168/168 каждый, exit 0, без FAIL/error/skip; 168 уникальных совпадающих пар timing. Для воспроизведения исходного дефекта допускается отдельная проверка текущего нового теста с оригинальной функцией из закреплённого отчётного SHA task-33 только через временную in-memory подмену функции в процессе TESTER, без изменения файлов, checkout, Git или сетевых запросов; если безопасно недоступно — явный NOT_EXECUTED. Основные тесты на неизменном новом коде обязательны. Убедиться, что single content frame с reply_text последним после action/slots корректно отображается (1 update, без искусственной генерации), Monday→Tuesday, реальный MCP read-only, состояние и расходы, нет брони и повторных вызовов; разбитый поток late reply_text реально даёт >=2 updates; nested fake reply_text/escaped keys/escaped strings/Unicode split и неполные значения; неверные факты не показываются/не сохраняются; корректный текст с изменёнными слотами не проходит финальную проверку, в failed audit видна конкретная validation группа. Сохраняются проверка схемы/дубликатов, строгие факты, write grants, no fake stream, probe минимум 2, одноразовые операции, расходы и защита. Проверить все прежние тесты, включая 7/7 journal, STT 9, TTS 11, SQLite/MCP/booking/отмена. Фактические exit, per-case, timing, безопасный стек; захват как task-33, outer deadline 630 s runner, discovery 600 s. Никаких слепых повторов, повышения тайм-аутов или отключения fsync/audit.

## 3. Закрыть live HTTP task-33 на независимом свободном loopback-порту

Использовать существующий поддерживаемый --port из backend/__main__.py. Не занимать 8768. Выбрать свободный локальный порт из 18768..18778, проверив отсутствующий listener; при необходимости выбрать другой свободный порт, не подключаться к неизвестному процессу. Перед стартом повторно проверить; запустить только собственный backend через утверждённый $py -B -m backend --port <выбранный порт> со свежим TEMP и утверждённым окружением. Связать readiness с собственным процессом и портом; при bind error остановить только собственный процесс, выбрать свободный порт и зафиксировать причину. Для всех HTTP URL/Host использовать выбранный порт (не менять run.json и штатный launcher). Не отправлять запросы к работающему Task-32, не изменять его файлы, настройки, БД или журналы. При невозможности разрешённого локального доступа конкретный NOT_EXECUTED, не обходить защиту.

Повторить полный §4 task-33: синтетические 45 строк до запуска, реальные counts с учётом startup, newest-first, stable snapshot + append, numbered navigation и границы, экспорт всех записей в порядке записи с exact Content-Length, UTF-8/JSONL, защита известных синтетических секретов и отсутствие рекурсивных записей, исходный файл неизменен после чтения; foreign Host/Origin 403, POST 405, export query 422, private path 404; повреждённый журнал на отдельном свежем экземпляре 503 без attachment. Health stage10/assets/no-store/no-key STT/TTS и закрытые private paths task-32. Никаких модельных вызовов. Для append к синтетическому журналу отсутствие активных операций обязательно; не подменять целевой файл владельца. Для реального разрешённого изолированного браузера проверить журнал/выгрузку, viewport 1440/320, zoom 200%, клавиатура и длинная строка; отдельно NOT_EXECUTED для недоступных частей. DOM-model не является браузером. Сохранить безопасные строки всех наблюдений/счётчиков, не полный локальный лог. Остановить собственный процесс, подтвердить свободный listener выбранного порта. Не трогать 8768.

## 4. Gate

Новые тесты 2/2, probe 16/16, оба полных 168/168, Git/run.json PASS, унаследованные Node 31/31/builders PASS при идентичности, live HTTP журнала и no-key границ PASS (или конкретное ограничение инструментов для владельца), отсутствие блокирующих дефектов. Реальный провайдер, устройства, TD/A и ручная приёмка ещё открыты. Не воспроизводить платный запрос. После отчёта владелец продолжит приёмку на новой версии; старый файл уже выгружен, не переносить или удалять рабочие данные автоматически. Не начинать этап 12 и не выполнять merge/CI/GHCR/VPS. Формальный progress_status по режиму CBM, машинный контракт FINAL не изменять.
