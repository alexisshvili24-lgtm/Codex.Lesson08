# Task-30 — этап 10: интеграция TTS, playback и автоматический gate

Task-29 / PR #29: RUN dc5361ec-7b06-44e5-ae5f-cd24f757dd54, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 454ff7e01c6e7400d6e10acdf0e919cb689a9fdc, подтверждённый итоговый SHA 8f3567d25acb1941208f3178ac91c6b748c4f29a; report-only commit. result.md, все десять логов и три diagnostic файла прочитаны. Runtime PASS; TTS target 11/11 (50.825 s), runner 158/158 (404.958 s, 158 уникальных совпадающих пар), discovery 158/158 (406.610 s), все exit 0. Node 27/27, оба builder, Git/run.json PASS; 22 live HTTP PASS, включая точную структурную проверку STT metadata и отсутствие payload/Base64, отсутствие TTS маршрута на прежнем этапе 9, no-store, private paths, listener free. PARTIAL_REPORT SAFE только для реального браузера и реальных провайдера/аудио/стоимости NOT_EXECUTED; IAB ERR_CONNECTION_REFUSED и изолированная Chrome вкладка недоступна. Внутренний TTS adapter gate PASS, полный этап 10 открыт. Фактическое продвижение подтверждено без изменения формального NOT_EVALUATED.

Task-30 — интеграция этапа 10: настройка голоса, новый завершённый turn и playback. NORMAL_RESULT DELIVERY_ID f159d773-c277-40b4-be03-82498b832d87; источник 8f3567d25acb1941208f3178ac91c6b748c4f29a, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Схема SQLite v6 транзакционно перестраивает только независимую singleton settings с расширенным CHECK voice; сохраняет instance_id, encrypted key/id, назначения, расходы/проверку ключа и остальные таблицы, прежний null не включает TTS автоматически. Единый registry кандидатов из task-29, off по умолчанию, выбор голоса явный, UI и API честно обозначают непроверенную Polza совместимость. Сохранённая модель без голоса не синтезирует, выдаёт подсказку. Только terminal result успешно завершённого LLM turn выдаёт одноразовое серверное право на новый POST /api/dialogs/tts (dialog_id/turn_id, не произвольный текст), 120 s, одно в процессе, сброс при новом turn/перезапуске; потребление до await, проверка assignment и persisted turn, общий model lock и durable usage сохраняются. Ответ binary MP3/WAV no-store, metadata-only HTTP audit, без секретов/аудио/Base64 в журнале. Текст отображается до TTS; отдельный in-memory audio lifecycle, проверка MIME/length/ID, Blob URL только до конца/отмены/ошибки/истечения, revoke и освобождение, блок mic/send, late epoch игнорируется, уже отправленная операция может тарифицироваться. Autoplay denial (MDN HTMLMediaElement.play / URL.revokeObjectURL, сверено 14.12.2026) даёт кнопку воспроизведения готового аудио без нового платного вызова. Ошибка TTS сохраняет ответ и расходы, нет повторов STT/LLM, пользователь может начать новый сеанс. Без изменений моделей, зависимостей или инфраструктуры. 5 новых Python тестов (4 dialog HTTP + 1 v5 migration), 4 новых UI сценария; ожидается 163/163 оба полных набора и Node 31/31. Реальные голоса, Polza и playback остаются на этапе 11. Не объявлять окончательную приёмку по синтетике. A-05–A-11/TD-01–TD-05 OPEN.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-29/task.md/result.md. TESTER только исполняет готовые тесты, не меняет код, тесты, Git, CBM, защиту, зависимости и рабочие данные. Не использовать реальные ключи, платные запросы, микрофон, динамики или аудио пользователя. Provider и playback только синтетические подмены.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l30-"+[guid]::NewGuid())))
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

## 1. Git, схема и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 8f3567d25acb1941208f3178ac91c6b748c4f29a HEAD
git diff --name-status 8f3567d25acb1941208f3178ac91c6b748c4f29a HEAD
git diff --name-status 8f3567d25acb1941208f3178ac91c6b748c4f29a HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-29 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md requirements.txt styles.css backend/dialog_agent.py backend/dialog_store.py backend/stt.py
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0. Последний diff пуст. Разрешённые изменения относительно предыдущего report: backend/schema.py, backend/database.py, backend/settings.py, backend/tts.py, backend/main.py, app.js, index.html, tests/test_database.py, tests/test_settings.py, tests/test_dialog_agent.py, tests/test_backend.py, tests/test_static_ui.py, tests/run_settings_ui_node.js, tests/settings_ui_fixture.js, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-30/run.json и task.md. Накопленные изменения относительно main и все прежние отчёты сохранены. До тестов дерево чистое, после только разрешённые материалы попытки. run.json schema 1, task/branch/worktree 30, launch/stop точно наследуют task-29, backend/__main__.py доступен, StaticContract.test_offline_ui_fixture_contract плюс отдельная read-only проверка. Не запускать GUI CBM. Все миграции только на синтетических временных БД; не трогать рабочую БД.

## 2. Автоматические тесты

В каждом свежем TEMP, ISOLATED=True; без внешней сети.

~~~powershell
& $py -B tests/run_suite.py --case test_tts --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Ожидается target TTS 11/11, полный runner и discovery 163/163 каждый, exit 0, без failures/errors/skips; для runner 163 уникальных совпадающих пар. Включены 4 новых DialogTests.test_tts_* и SettingsTests.test_voice_migration_and_model_specific_selection, а также все прежние проверки. Проверить реальные тесты: off/нет голоса/нет grant → без вызова, свежий результат и один бинарный POST после текста, сохранение точного Decimal/истории, чужие Host/Origin/ID/extra query/произвольный text, изменение assignment, restart/no replay, явный TTS error без повторов STT/LLM, no audio/Base64/secret in log, shared lock и retry/accounting из 11 target. Миграция v5→v6 сохраняет encrypted key/identity, модели, null не включает TTS, voice allowlist/рестарт, FK/quick_check; остальные миграции и брони сохраняются. Сохранить результат с фактическим exit, временем, полными безопасными per-case строками. Захват task-24 §2 как в task-29, в том же tool-сеансе, fresh TEMP каждого, outer deadline 630 s только для получения runner watchdog; discovery 600 s. Никаких слепых повторов, дальнейшего повышения timeout или отключения fsync/audit. Зафиксировать причины FAIL с безопасным стеком. Не публиковать raw audio, Base64, реальные логи/БД и секреты.

## 3. UI regression

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage10-ui.html"
$fixtureTree=Join-Path $testRoot "stage10-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 31/31, оба builder и Node exit 0, сохранить все имена. Прежние 27 сценариев сохраняются, только прежнее ожидание disabled voice заменено проверкой явного выбора помеченного кандидата. Новые четыре: model-specific кандидаты/сохранение и off без синтеза; текст до завершения TTS, один запрос и точный UI cost, mic/send lock, освобождение при ended, история без replay; autoplay denied и ручной play уже полученного audio без повторной оплаты, stop/revoke; TTS error/сохранённый текст и стоимость, late после нового диалога, pagehide. Fixture подменяет mediaDevices/MediaRecorder, fetch, Audio и URL.createObjectURL/revokeObjectURL, не воспроизводит звук и не использует реальный микрофон или сеть. При текущей доступности разрешённого изолированного браузера выполнить тот же fixture, 1440/320, zoom 200%, клавиатура/фокус и статус, длинный текст; конкретное актуальное NOT_EXECUTED для недоступных частей. DOM-model не является настоящим браузером. Не использовать пользовательский профиль, системный ввод, прокси/туннели, новые установки.

## 4. Live HTTP без ключа и устройств

Свежий TEMP, свободный loopback8768, только собственный backend через утверждённый Python -B -m backend. GET health stage10, stt_api_available и tts_api_available true, external_calls false; GET settings absent, off и voice null, model-specific candidates и voices_verified false. Сверить SHA/no-store index.html/app.js/styles.css, stage10, mic aria-pressed false, speech-play/stop hidden disabled, отсутствие внешних ресурсов. Синтетический диалог и новый uuid turn: POST /api/dialogs/tts с JSON dialog_id/turn_id и локальным Host без fresh result → 409 TTS_NOT_FRESH, лишний text → 422, foreign Host/Origin → 403, никаких расходов/реплик. Повторить no-key STT Task-29 §4 с точной структурной проверкой request.body и raw/Base64, Decimal сравнение; private paths 404, отсутствие аудиофайлов, только синтетические байты. Не создавать реальный ключ и не запускать настоящий turn/микрофон/синтез. Проверить остановку собственного процесса и освобождение listener. При отказе разрешённого loopback — NOT_EXECUTED, не обходить.

## 5. Gate

Для автоматического gate этапа 10 обязательны 11/11 target, 163/163 оба полных набора, 31/31 Node, оба builder, run.json/ancestry PASS, live HTTP PASS либо конкретное ограничение инструментов для согласованной ручной проверки, отсутствие блокирующих дефектов. Реальные браузер, микрофон, звук, действительные TTS голоса, расходы и Polza NOT_EXECUTED, A-05–A-11/TD-01–TD-05 остаются открыты до владельца на этапе 11. Не считать candidate voices проверенным списком. При FAIL зафиксировать имя/ошибку/фактический шаг, не исправлять код в TESTER. Не начинать этап 11 в этой итерации и не выполнять merge/CI/GHCR/VPS. Формальный progress_status по режиму CBM, машинный контракт FINAL не изменять.
