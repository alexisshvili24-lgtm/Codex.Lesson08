# Task-27 — этап 9: проверяемый STT backend и финансовый учёт

Task-26 / PR #26: RUN e5604157-b729-47ba-9c49-c38ebda72e15, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 2b3421215865aaf1bceb6b8db2ae2d188bb94629, подтверждённый итоговый SHA df68d0d142182977f09acf155b5a49a8a49b82be; report-only commit, result, 6 логов, 3 diagnostic файла прочитаны. Static 7/7 (0.026 s), builder HTML/DOM JSON PASS, Node 19/19 (4.273 s), run.json/ancestry PASS. Сценарий 19 подтверждает реальную навигацию в DOM-model, сброс и игнорирование позднего ответа, новый read при возврате без платного turn. Применимость Task-25 target 4/4, runner/discovery 138/138, live HTTP PASS подтверждена точным diff. Реальная браузерная проверка NOT_EXECUTED: IAB connection refused при локальном HTTP 200; headless Chrome exit 0 без DOM/result marker. PARTIAL_REPORT SAFE, ручная приёмка остаётся на этапе 11. Автоматический gate этапа 8 PASS. Формальный NOT_EVALUATED неизменен, фактическое продвижение подтверждено.

Task-27 — первая реализационная итерация этапа 9: независимый STT backend с учётом расходов; NORMAL_RESULT DELIVERY_ID e8f16d9a-f370-46f1-b561-62410817ad15. Источник df68d0d142182977f09acf155b5a49a8a49b82be, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Сверен фактический код предыдущего проекта Codex.Lesson07 main app/pipeline.py blob e02ea5f129405e66409ca6bbbee6bf8ea4588294, Polza.transcribe: multipart /api/v1/audio/transcriptions, usage.cost_rub первично, до/после история /api/v1/history/generations, исключение старых ID, фильтр модели/типа STT/времени, completed и уникальный кандидат. Не копируем хранение файлов или 8-значное округление. Текущий официальный каталог https://polza.ai/collections/stt (проверен 13.12.2026) подтверждает GigaAM-v3 ai-sage/gigaam-v3 и endpoint. Реальный контракт истории/полей стоимости и поддержка браузерного контейнера требуют фактической приёмки; без платных вызовов в TESTER. При точном provider ID история actual, единственный кандидат только по времени estimated (не точная корреляция), неоднозначность/нет данных unknown, после транспортного повтора только точный ID, повторная атрибуция ID запрещена. История не считается отдельной генерацией. Новая raw audio граница POST /api/dialogs/stt?dialog_id=...&fragment_id=..., MIME WebM/Ogg/MP4/WAV, сигнатура и 8 MiB предел, loopback/Host/Origin, no-store, не писать и не логировать аудиобайты. Polza multipart в памяти, фиксированный TLS URL, no redirects, 90 s на попытку, ограниченный ответ; общий model lock с LLM/probe, текущий ключ/модель проверять перед каждой попыткой, durable usage row до отправки, одна повторная попытка только transport, idempotent fragment rejection после рестарта, cost/error audit. Существующая схема SQLite без миграций, без новых зависимостей. Разделяем проверку нового платного адаптера и подключение микрофона: UI пока остаётся проверенным этапом 8, mic/session disabled; health stage9 stt_api_available, не заявлять готовый голосовой цикл. После подтверждённых проверок подключить в той же стадии 9 запись, последовательные фрагменты, отправку из записи, состояния/освобождение аудио и тесты UI, не переходить к этапу 10. Это граница одной итерации, не новый этап ТЗ. A-05–A-11/TD-01–TD-05 остаются открыты.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, task-26/task.md/result.md. TESTER только исполняет готовые тесты. Не изменять исходники, тесты, Git, CBM, защиту, зависимости, рабочие данные. Не использовать реальные API-ключи, аудио пользователя или платные запросы. Не менять модель. Проверки синтетические.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l27-"+[guid]::NewGuid())))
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

## 1. Автоматические тесты

В каждом свежем TEMP, ISOLATED=True; без внешней сети, provider transport в тестах подменён доверенной синтетической реализацией.

~~~powershell
& $py -B tests/run_suite.py --case test_stt --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Ожидается target 9/9, full runner и discovery 147/147 каждый, exit 0, без failures/errors/skips, 147 уникальных пар. Проверить реальные тесты success/Decimal/restart/idempotent duplicate, direct usage, history unique estimate/exact ID/повторная атрибуция/ambiguity unknown, отдельные попытки transport, отсутствие повторов HTTP/невалидного JSON, key missing/invalid MIME/контейнер/размер/ID/extra query, Host/Origin/общий lock, secret reflection/journal failure, отсутствие аудио и ключа в журнале/ответе/файлах, старые текстовые сценарии и финансы. Не считать новый STT функционал подтверждённым при ошибке старого набора. Применить захват task-24 §2, как в успешном task-25: сохранить exit/time и весь безопасный per-case вывод до завершения tool-сеанса, свежий TEMP для каждого, outer deadline 630 s только для получения runner watchdog; discovery 600 s. Никаких слепых повторов, дальнейшего повышения timeout или отключения fsync/audit. Зафиксировать причины FAIL с безопасным стеком. Не публиковать raw audio, реальные логи/БД и секреты.

## 2. UI и сохранение текстового режима

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage9-backend-ui.html"
$fixtureTree=Join-Path $testRoot "stage9-backend-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 19/19, оба builder exit 0, Node exit 0. Приложение пока показывает прежний этап 8, микрофон и сеанс ещё не подключены; ручной текст, история, MCP, расходы, журнал должны оставаться работоспособными. Это не проверка голосового UI. При наличии доступного разрешённого браузера выполнить тот же fixture, проверить 1440/320, фокус, JSONL. Если инструмент недоступен — конкретная актуальная причина NOT_EXECUTED. Без установки, системного ввода, пользовательского профиля, сетевых обходов. Реальный микрофон/Polza не запускать.

## 3. Live HTTP без платных запросов

Свежий TEMP, свободный loopback порт 8768, запустить только собственный процесс утверждённым Python -B -m backend; никаких реальных ключей. GET /api/health: stage 9, stt_api_available true, external_calls false; GET /api/settings: key_state absent; GET /, /styles.css, /app.js: SHA текущих файлов, no-store. Создать только синтетический диалог через POST /api/dialogs {} и использовать его id и новый uuid hex fragment. POST /api/dialogs/stt с query dialog_id/fragment_id и локальным Host, Content-Type audio/webm, телом из 4 байт hex 1A45DFA3 + 16 произвольных ASCII байт (не настоящая запись): ожидается 409 KEY_MISSING до внешнего вызова. Неверный MIME 415; пустой/невалидный контейнер 422; foreign Host/Origin 403; лишний query 422. Не использовать ключ или реальный аудиофайл. GET диалог: нет сообщений и расходов; журнал содержит только метаданные audio_bytes, не синтетические байты или их Base64. GET /api/settings/journal?offset=0: no-store; /logs/events.jsonl и /data/restaurant.sqlite3 404. Сверить отсутствие аудиофайлов в изолированном корне, не публиковать сам журнал/БД. Остановить только собственный процесс, проверить освобождение listener. При отказе разрешённого loopback — NOT_EXECUTED; не обходить.

## 4. Git и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor df68d0d142182977f09acf155b5a49a8a49b82be HEAD
git diff --name-status df68d0d142182977f09acf155b5a49a8a49b82be HEAD
git diff --name-status df68d0d142182977f09acf155b5a49a8a49b82be HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-26 requirements.txt docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md app.js index.html styles.css backend/schema.py backend/database.py
~~~

HEAD=TASK_HEAD_SHA, ancestry exit 0, защищённый diff пуст, изменения только backend/stt.py, backend/main.py, backend/settings.py, tests/test_stt.py, tests/test_backend.py, tests/test_static_ui.py, docs/PLAN.md, .bridge/project_memory.md и новые task-27/task.md/run.json. Накопленные изменения относительно main и все прежние отчёты сохранены. До тестов дерево чистое, после только разрешённые отчёты. run.json task-27 schema=1, launch/stop точно наследуют task-26, task/branch/worktree обновлены; backend/__main__.py существует, без опасных команд/внешнего действия; проверяется в StaticContract.test_offline_ui_fixture_contract. Не запускать GUI CBM.

## 5. Критерии

Task-27 PASS только 9/9 target, 147/147 оба полных набора, 19/19 Node, builder/run.json/ancestry PASS и live HTTP подтверждён либо конкретно недоступен разрешённой среде; нет блокирующих дефектов. Реальный STT/LLM/TTS NOT_EXECUTED, реальные стоимость/история Polza и медиаформаты требуют владельца на этапе 11. Полный gate этапа 9 ещё открыт независимо от результата этой итерации: после успешного backend добавить микрофон, пользовательскую диктовку, последовательные фрагменты, отправку во время записи, освобождение аудио, ошибки, тесты UI и интеграцию со штатным turn. Не считать новую функциональность UI выполненной. Не начинать этап 10, CI/GHCR/VPS или merge. Формальный progress_status по режиму CBM; фактическое продвижение по подтверждённым проверкам. Не изменять контракт FINAL.
