# Task-25 — этап 8: комплексная проверка текстового агента и журнал JSONL

Task-24 / PR #24: RUN 9ed919f6-3746-41ae-92fe-555f25fbc7a0, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 928816936317f0e3992874ddd45258b271cb2998, подтверждённый итоговый SHA b440e2496af5b765ba29d5c0edd6809fcf1e3adc. Прочитаны result.md, оба лога и три файла PARTIAL_REPORT. Полный runner 134/134, OK, exit 0, 337.069 s unittest, 342.595 s процесса, 134 уникальных START/END, пары совпали. Полный raw по кейсам не сохранён, но наблюдаемая сводка, код выхода, счётчики и десять самых длительных тестов опубликованы; не выдаём отсутствующие строки за сохранённые. Task-23 discovery 134/134, Node 17/17 и HTTP 16/16 task-21 применимы по пустому diff защищённых файлов; run.json, ancestry, preflight PASS. Браузер/реальная Polza NOT_EXECUTED. PARTIAL_REPORT SAFE, технические ограничения остаются, причина замедления не установлена. Автоматический gate этапа 7 PASS; промежуточная ручная приёмка по согласованию перенесена на этап 11. Не повторять этап 7 только ради отсутствующего raw.

Task-25 — этап 8, комплексный текстовый цикл и сворачиваемый JSONL-просмотр; NORMAL_RESULT DELIVERY_ID 88163258-28ce-4119-b56b-2883359b657b. Источник b440e2496af5b765ba29d5c0edd6809fcf1e3adc, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Реализован фиксированный локальный GET /api/settings/journal?offset=...: read-only, Host/Origin/loopback, no-store, без записи собственного HTTP запроса и ответа в журнал (ТЗ §11), фиксированный файл конфигурации, ограниченные страницы до 20 событий и 4 MiB исходного текста, курсор на границе строки, повторная защитная редакция, явная ошибка при недоступном/повреждённом/слишком большом отдельном событии. Нет передачи произвольного пути, сырого файла, ротации или изменения audit. UI нативный details, форматированный JSON через textContent, чтение при раскрытии, начало/обновление/следующая страница, очистка при уходе/закрытии, защита от запоздавшего ответа, явные ошибки. Существующий CSS pre и компоненты без новых зависимостей. Этап 8 не закрыт: TESTER проверяет 4 новых backend cases, существующие сценарии точных расходов, ошибок, повторов и рестарта, 138/138 runner и discovery, Node 19/19, запуск и ancestry, live HTTP без платных вызовов. Реальный браузер при разрешённой доступности, иначе NOT_EXECUTED; ручная приёмка и A-05–A-11/TD-01–TD-05 на этапе 11. STT/TTS, БД, модели, зависимости и CI/GHCR/VPS неизменны. Не переходить к этапу 9 до gate.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, task-24/task.md и result.md. TESTER только исполняет готовые проверки; не исправлять код, не менять Git, настройки CBM, защиту, зависимости, рабочие данные. Не использовать реальные ключи и платные запросы.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l25-"+[guid]::NewGuid())))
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

## 1. Автоматические проверки

Последовательно, каждый процесс в свежем TEMP с ISOLATED=True по §0.

~~~powershell
& $py -B tests/run_suite.py --case test_journal_view --timings --timeout 90
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Целевой набор 4/4: пустой журнал, отсутствие рекурсивных записей, безопасное чтение, UTF-8/страницы/недопустимый курсор, Host/Origin/method, закрытый путь файла, повреждённый JSON и защитная редакция. Полные наборы 138/138 каждый, exit 0, без failures/errors/skips; runner 138 уникальных пар. Проверки диалога, MCP, расходов (Decimal, неизвестное не ноль, отдельные попытки, отсутствие двойного списания, восстановление, смена назначений), LLM ошибок/повторов и истории должны пройти; не удалять или ослаблять старые assertions. Stage health=8, прежние тесты стадии и статического allowlist актуализированы только по изменению функциональности. Внешний срок runner 630 s только для получения watchdog, discovery 600 s. Использовать готовый способ захвата task-24 §2, менять только режим full/probe и свежий TEMP; для discovery в args заменить tests/run_suite.py и аргументы на ["-m","unittest","discover","-s","tests","-p","test_*.py","-v"], предел 600 s. До выхода из того же tool-сеанса сохранять проверенный безопасный результат в разрешённом каталоге attempt-01: сначала код выхода/время/сводку, затем per-case строки, счётчики и безопасный стек при ошибке. Не полагаться на TEMP другого сеанса. Не использовать regex для путей; буквальная замена фактических префиксов, проверка конфиденциальности остаётся. Не повторять полный прогон вслепую. Если timeout — сохранить факты, не увеличивать лимит.

## 2. UI

В свежем TEMP:
~~~powershell
$fixtureHtml=Join-Path $testRoot "stage8-ui.html"
$fixtureTree=Join-Path $testRoot "stage8-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~
Ожидается 19/19, оба builder и Node exit 0. Прежние 17 сценариев неизменны; новые проверяют отсутствие запроса в закрытом журнале, раскрытие, JSON без HTML, переход страницы/конец, ошибка и повторное чтение, очистка при закрытии и запоздавший ответ после смены страницы. Реальный браузер при наличии разрешённого изолированного пути: тот же fixture, 1440/320, раскрыть и закрыть журнал клавиатурой, проверить длинный JSON/перенос, фокус, кнопки страниц, статус ошибок, предыдущие сценарии. IAB ранее не видел loopback; не обходить ограничения, если недоступен — NOT_EXECUTED. DOM-model не является браузером.

## 3. Live HTTP без внешних API

В изолированном корне по §0 запустить собственный backend через утверждённый Python -B -m backend; до запуска убедиться, что loopback порт свободен, не трогать чужой процесс. Проверить GET /api/health (stage 8, external_calls false), /api/settings (key_state absent), /, /styles.css, /app.js (соответствие текущим файлам, no-store). Запрос GET /api/settings/journal?offset=0 с локальным Host: JSON envelope ok, events array, offset 0, next_offset null или целочисленный возрастающий; повторить и сверить файл журнала до/после именно этих чтений (без параллельных запросов). Получить следующую страницу если есть, проверить порядок и отсутствие дублей. Host foreign, Origin foreign → 403; POST → 405; offset=1 → 422; /logs/events.jsonl, /data/restaurant.sqlite3, /.bridge/project_memory.md → 404. При ошибке сохранить код и безопасный контекст, не публиковать сам журнал/БД. Остановить только собственный сервер, проверить отсутствие его listener; при недоступном разрешённом loopback — NOT_EXECUTED, не обходить. Не выполнять платный probe или реальные реплики.

## 4. Git и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor b440e2496af5b765ba29d5c0edd6809fcf1e3adc HEAD
git diff --name-status b440e2496af5b765ba29d5c0edd6809fcf1e3adc HEAD
git diff --name-status b440e2496af5b765ba29d5c0edd6809fcf1e3adc HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-24 requirements.txt docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
~~~
HEAD=TASK_HEAD_SHA, ancestry exit 0, защищённый diff пуст. Изменения текущей итерации ограничены backend/journal.py, backend/main.py, index.html, app.js, tests/test_backend.py, tests/test_static_ui.py, tests/test_journal_view.py, tests/settings_ui_fixture.js, docs/PLAN.md, .bridge/project_memory.md, новыми task-25/task.md/run.json. Все старые отчёты неизменны. До тестов дерево чистое, после только разрешённые отчёты. run.json task-25 строгий JSON, schema_version 1, task/branch/worktree 25, launch/stop идентичны task-24, backend/__main__.py и working directory существуют, без внешнего действия, PID и секретов. StaticContract.test_offline_ui_fixture_contract проверяет наследование. Не запускать GUI CBM.

## 5. Gate

Для этапа 8 требуется 138/138 runner + discovery, 19/19 Node, 4/4 целевые, run.json, ancestry, отсутствие блокирующих регрессий, подтверждение live HTTP или явное ограничение инструментов для согласованной ручной проверки (не считать NOT_EXECUTED PASS). Не считать тестирование реального провайдера выполненным; ручная приёмка A-05–A-11 и TD-01–TD-05 этап 11. Если выявлена функциональная ошибка или неполный автоматический gate — не переходить к этапу 9. Формальный progress_status по режиму CBM; фактическое продвижение по результатам. Не менять машинный контракт FINAL. Никаких STT/TTS, CI/GHCR/VPS, промежуточного merge.
