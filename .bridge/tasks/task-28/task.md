# Task-28 — этап 9: диктовка и полный автоматический gate STT

Task-27 / PR #27: RUN fcd7e942-8d03-4932-85b2-46671da6892f, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 95b272b59e801d22b62e81477b497d245966a03b, подтверждённый итоговый SHA 7e01467606d32bed452942f08a798a01d19d73d6; report-only commit. result.md, все 8 файлов attempt-01 и три диагностических файла прочитаны. В сообщении путь manifest ошибочно содержит часть RUN_ID вместо episode_id; по каталогу подтверждённого SHA найден фактический episode af09b424-ecb1-4ce5-80ae-82cc5a894f06, identity совпадает. Среда/preflight/capture PASS, целевой STT 9/9 (26.056 s), runner 147/147 (361.584 s, 147 уникальных пар), discovery 147/147 (364.808 s), оба exit 0. Первичная команда discovery использовала системный Python, не считается результатом; затем подтверждён утверждённый runtime. Node 19/19, оба builder, run.json и ancestry PASS; 21 live HTTP проверка PASS, включая no-key, Host/Origin, MIME/контейнер, отсутствие аудио/Base64/файлов, приватные пути и освобождение listener. PARTIAL_REPORT SAFE только для реального браузера и реальных STT/микрофона NOT_EXECUTED. Фактическое продвижение подтверждено; backend STT gate PASS, полный этап 9 открыт до UI.

Task-28 — завершение автоматического этапа 9: браузерная диктовка через уже проверенный STT API. NORMAL_RESULT DELIVERY_ID c5f900e1-2cb9-49cb-8b87-fd3c91899586; источник 7e01467606d32bed452942f08a798a01d19d73d6, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Сверены MDN MediaRecorder stop/dataavailable/isTypeSupported и getUserMedia (https://developer.mozilla.org/en-US/docs/Web/API/MediaRecorder/stop, https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia). Нативный MediaRecorder, только явное нажатие mic запрашивает audio=true/video=false; старт сеанса не записывает. Остановка собирает финальный chunk до stop event, один POST raw Blob с dialog_id и уникальным fragment_id; последовательно один активный фрагмент/распознавание, ручные правки сохраняются, текст добавляется в конец, отправка из записи/ожидания ждёт успешного STT и вызывает штатный turn один раз. Ошибка не запускает LLM, сохраняет черновик, сверяет расходы через GET dialog (POST read-only); лимит 8 MiB и 120 s на запись, 5 s завершение recorder и 250 s ожидание HTTP, при превышении нет автоматической платной отправки. Отмена/смена/выход освобождает tracks, удаляет chunks, эпоха диалога блокирует позднее разрешение/текст/автоотправку; уже начатая операция может тарифицироваться, до её завершения новый STT/turn заблокирован. Никаких localStorage/IndexedDB, файлов, object URL, новых зависимостей или реальной записи в TESTER. Backend и SQLite неизменны; оригинальный STT и окончательный текст turn коррелируются по dialog_id и операциям существующего журнала. UI использует существующие токены, status и иконки. Новые 8 синтетических сценариев добавлены к прежним 19; тесты используют Blob и заменённые mediaDevices/MediaRecorder/fetch, не фактический микрофон. Повторить все 15 затронутых Python static/preview/task4 проверок, оба builder, Node 27/27, live HTTP текущих assets и no-key границы, Git/run.json. При точной неизменности backend/прочих Python-тестов/зависимостей использовать task-27 147/147 runner/discovery и target 9/9 как ранее подтверждённые, не выдавать за новый полный прогон. Реальные STT, форматы/история Polza, браузер, микрофон A-09 и A-05–A-11/TD-01–TD-05 остаются на этапе 11. Этап 10 только после подтверждения полного автоматического gate и нового NORMAL_RESULT.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-27/task.md/result.md. TESTER только исполняет готовые проверки. Не изменять приложение, тесты, Git, CBM, защиту, зависимости, рабочие данные. Не использовать реальный микрофон, аудио пользователя, ключи или платные запросы. Fixture подменяет mediaDevices, MediaRecorder и fetch до загрузки app.js; CSP запрещает реальные соединения. Не открывать настоящий UI для взаимодействия с mic через системный ввод.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l28-"+[guid]::NewGuid())))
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

## 1. Git, применимость прежних проверок

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 7e01467606d32bed452942f08a798a01d19d73d6 HEAD
git diff --name-status 7e01467606d32bed452942f08a798a01d19d73d6 HEAD
git diff --name-status 95b272b59e801d22b62e81477b497d245966a03b HEAD -- backend requirements.txt tests
git diff --name-status 7e01467606d32bed452942f08a798a01d19d73d6 HEAD -- backend requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-27 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0. Последний diff пуст. Отличия исходников относительно Task-27: app.js, index.html, styles.css, tests/test_static_ui.py, tests/settings_ui_fixture.js, tests/run_settings_ui_node.js. Кроме них только docs/PLAN.md, .bridge/project_memory.md, task-28/task.md/run.json. Сохранены все накопленные изменения и прежние отчёты относительно main. До тестов дерево чистое, после только разрешённые материалы попытки. При подтверждённой неизменности backend, requirements и прочих Python-тестов и runtime использовать task-27 147/147 runner и discovery, target STT 9/9 как ранее подтверждённые. Изменённые static/fixture и зависимости от assets проверяются заново. Если защищённый diff или runtime не совпадает — не переносить результат на иной контракт, сообщить конкретное препятствие. Не повторять оба полных набора только ради нового отчёта.

## 2. Затронутые Python-проверки

Каждый самостоятельный процесс в свежем TEMP, ISOLATED=True.

~~~powershell
& $py -B tests/run_suite.py --case test_static_ui --timings --timeout 90
& $py -B tests/run_suite.py --case test_preview_contract --timings --timeout 90
& $py -B tests/run_suite.py --case test_task4_contract --timings --timeout 90
~~~

Ожидается 7/7 + 4/4 + 4/4, exit 0 каждый, уникальные пары timing, без errors/failures/skips. Сохранить безопасный полный вывод, фактическое время и exit в текущем сеансе. Проверка нового run.json в существующем StaticContract.test_offline_ui_fixture_contract: строго равен предыдущему с task/branch/worktree 28, schema 1, launch/stop без изменения, backend/__main__.py существует. Дополнительно проверить эти поля отдельно чтением JSON, без запуска GUI CBM.

## 3. UI regression

В новом TEMP, ISOLATED=True:
~~~powershell
$fixtureHtml=Join-Path $testRoot "stage9-ui.html"
$fixtureTree=Join-Path $testRoot "stage9-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 27/27, оба builder и Node exit 0. Сохранить все 27 имён/статусов. Старые 19 сценариев сохраняются: настройки, ошибки ключа, история, поток, MCP, расходы, журнал, отмена/повторная бронь. Новые восемь проверяют: (1) начало сеанса без записи, две записи с ручными исправлениями, отсутствие STT при отправке готового текста, точный итоговый текст turn и расход; (2) отправка из записи при пустом поле ждёт STT; (3) отправка во время pending с ручной правкой, блокировка дубля; (4) ошибка STT и чужой response ID, сохранение черновика и стоимости, нет LLM; (5) отказ разрешения, unsupported, пустая/слишком большая запись, ошибка recorder, освобождение tracks и текстовый fallback; (6) конец сеанса, уход в настройки, позднее разрешение микрофона; (7) поздний STT после смены диалога и завершения сеанса, нет старого текста или автоотправки, старые расходы доступны при открытии; (8) суммарный текст >4000 не усечён и не отправлен, правка восстанавливает отправку, pagehide освобождает tracks. Проверить, что fixture действительно подменяет API и не использует реальный микрофон/сеть. Не выдавать DOM-model за настоящий браузер.

Оценить доступность разрешённого изолированного браузера сейчас. Если доступен, выполнить этот же offline fixture без реальных устройств, проверить 27 сценариев и 1440/320, zoom 200%, фокус клавиатуры, статус записи и accessible label/aria-pressed, длинный текст и прежние страницы. Не применять пользовательский профиль, системный ввод, сетевой обход, установки. При недоступности — конкретный NOT_EXECUTED, не считать PASS. Не повторять неуспешный Chrome headless без нового факта, что он действительно может вернуть результат.

## 4. Live HTTP без ключа и микрофона

В свежем изолированном корне запустить только собственный backend через утверждённый Python -B -m backend на свободном loopback8768. Проверить stage 9, stt_api_available true, external_calls false и key_state absent. Сверить SHA и no-store index.html/app.js/styles.css, в HTML этап 9, voice-status, mic aria-pressed false, session controls и отсутствие нового внешнего ресурса. Повторить синтетическую no-key границу Task-27 §3 (не настоящий аудиофайл): 409 KEY_MISSING до внешнего вызова, MIME 415, пустой/невалидный контейнер 422, лишний query 422, foreign Host/Origin 403, диалог без реплик/расходов, журнал только метаданные audio_bytes, нет байтов/Base64 или аудиофайлов, /logs/events.jsonl и /data/restaurant.sqlite3 404. Не публиковать журнал или БД. Остановить только собственный процесс, проверить освобождение listener. Если разрешённый loopback недоступен, зафиксировать NOT_EXECUTED, не обходить.

## 5. Gate

Для этапа 9 требуются подтверждённые task-27 147/147 обоих полных Python наборов, target STT 9/9, применимость по точному diff и runtime, новые 15/15 статических проверок, оба builder и Node 27/27, run.json/ancestry, live HTTP PASS либо конкретное ограничение инструментов для согласованной ручной проверки, отсутствие блокирующих регрессий. Реальные браузер/микрофон/Polza остаются NOT_EXECUTED, обязательная ручная приёмка на этапе 11; A-05–A-11/TD-01–TD-05 OPEN. Не переходить к TTS в этой итерации. Если FAIL — сохранить имя, ошибку и фактический шаг, не исправлять код в TESTER. Формальный progress_status по режиму CBM, не изменять машинный контракт FINAL. Без промежуточного merge, CI/GHCR/VPS и платных вызовов.
