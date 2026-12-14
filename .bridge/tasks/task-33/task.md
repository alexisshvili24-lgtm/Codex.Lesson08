# Task-33 — этап 11: исправление просмотра и полной выгрузки JSONL

Task-32 / PR #32, RUN fd3eb5be-dd43-4613-ac27-fb1a39adae5f, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD b1879a148705cc40627813acd0e05a12f3b8adcf, подтверждённый итоговый SHA f804f89f60a40db46aa914f0576c66968580e965; report-only commit. Все 14 логов и 3 diagnostic файла проверены: Python runner/discovery 163/163 (458.071/455.004 s, 163 совпадающие пары timing), Node 31/31, оба builder, HTTP 32/32 после исправления ошибочных полей harness, Git/run.json/docs PASS. Браузер IAB timeout и реальные провайдеры/устройства NOT_EXECUTED; PARTIAL_REPORT SAFE/INCOMPLETE, A-05–A-11/TD-01–TD-05 OPEN. В ручной приёмке владелец увидел LLM_FACT_MISMATCH после «Давай на завтра». По исходникам возможны несовпадение action/slots/reply_text или потока; точная причина ждёт фактических событий. Журнал открывается, но сортируется от старых, нет общего числа страниц/перехода и экспорта. Папка logs в открытом worktree не видна; точный LESSON08_LOG_PATH неизвестен. Владелец 14.12.2026 прямо согласовал исправление диагностики: новые сверху, нормальная навигация, весь JSONL одним действием без новых платных вызовов. Ручная приёмка не принята.

Task-33 — этап 11: исправление просмотра и экспорта JSONL по замечанию владельца. Основание неиспользованное NORMAL_RESULT DELIVERY_ID e58aaae8-81d4-4a71-a1f0-2c7b6ccebbad и последующее явное согласование объёма владельцем; источник f804f89f60a40db46aa914f0576c66968580e965, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Новый нумерованный newest-first снимок, до 20 записей/4 MiB на страницу, точные total_pages/total_events, первая/предыдущая/следующая/последняя/произвольная, refresh с первой. Полный безопасный streaming attachment в порядке записи, без silent truncation, с проверкой каждой записи и Content-Length до выдачи. Нет дополнительных вызовов Polza, рекурсивного аудита, изменений формата записей, БД, моделей, LLM-валидации или зависимостей. Старые данные не удалять/не переносить автоматически; задача не гарантирует перенос живого журнала task-32 в новый worktree. 7 целевых Python JournalViewTests (3 новых), 166/166 полная регрессия, Node 31/31 (расширены действующие сценарии), оба builder, live HTTP локальная выгрузка. После отчёта владельцу проверить обновлённый журнал и предоставить безопасные записи LLM_FACT_MISMATCH; не создавать дальнейший task без применимого разрешения.

Читать docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, docs/LOGGING.md, .bridge/project_memory.md, docs/ACCEPTANCE.md и task-32/task.md/result.md по закреплённой ревизии. TESTER только исполняет готовые проверки, не меняет код, Git, зависимости, рабочие данные. Никаких реальных ключей, внешних запросов, аудио или платных вызовов. Не читать или переносить рабочий журнал владельца. Не запускать GUI CBM.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l33-"+[guid]::NewGuid())))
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

## 1. Git, run.json, неизменность приложения вне диагностики

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor f804f89f60a40db46aa914f0576c66968580e965 HEAD
git diff --name-status f804f89f60a40db46aa914f0576c66968580e965 HEAD
git diff --name-status f804f89f60a40db46aa914f0576c66968580e965 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-32 docs/TECH_DEBT.md requirements.txt backend/dialog_agent.py backend/dialog_store.py backend/schema.py backend/database.py backend/stt.py backend/tts.py backend/settings.py
~~~

HEAD=TASK_HEAD_SHA; оба ancestry exit 0; последний diff пуст. Изменения относительно подтверждённого report только backend/journal.py, backend/main.py, index.html, styles.css, app.js, tests/test_journal_view.py, tests/settings_ui_fixture.js, tests/test_static_ui.py, docs/TZ.md, docs/LOGGING.md, README.md, docs/ACCEPTANCE.md, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-33/run.json и .bridge/tasks/task-33/task.md. Предыдущие отчёты сохранены. run.json task/branch/worktree 33, запуск/остановка точно наследуются, проверка StaticContract и отдельная read-only сверка. Никаких CI/Docker/GHCR/VPS/merge. До тестов дерево чистое, после только разрешённые материалы попытки.

## 2. Автоматические тесты

В каждом свежем TEMP, ISOLATED=True; без внешней сети.

~~~powershell
& $py -B tests/run_suite.py --case test_journal_view --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Ожидается 7/7 target JournalViewTests, полные наборы 166/166 каждый, exit 0, без FAIL/error/skip; 166 уникальных совпадающих пар timing. Проверить целевые сценарии: пустой журнал; 41 событие в обратном порядке (20/20/1), прямой переход и возврат, точное число страниц/событий, Unicode; append между страницами сохраняет снимок, refresh видит новое; страницы ограничены 4 MiB, экспорт более 4 MiB полностью; файл JSONL хронологически и с корректным Content-Length, все записи, маскирование known secret/password/api_key/audio, неизменность исходного файла, отсутствующий журнал — пустой attachment без создания файла; повреждение — 503 без attachment; неверные параметры, foreign Host/Origin, POST 405, no-store, отсутствие рекурсивного audit и прямой выдачи /logs/events.jsonl. Проверить отсутствие новых зависимостей и сохранность остальных 159 тестов. Сохранить фактические exit, полные безопасные per-case строки, время; захват task-24 §2 как в task-32, outer deadline 630 s runner, discovery 600 s. Никаких слепых повторов или повышения тайм-аутов.

## 3. UI

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage11-journal.html"
$fixtureTree=Join-Path $testRoot "stage11-journal.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

31/31, оба builder PASS. Расширенные прежние journal-сценарии: новые события на первой, число страниц/событий, next/prev/last/first/direct, неверный номер, refresh, ошибочный ответ, закрытие/навигация и поздний ответ, literal JSON (без HTML), ссылка полной выгрузки. Остальные сценарии без регрессий. В доступном изолированном реальном браузере выполнить те же сценарии, дополнительно 1440/320, zoom 200%, клавиатура и фокус, длинная JSON строка, переход по Enter, действия в узком экране; при реальном отсутствии инструмента конкретный NOT_EXECUTED. Не использовать системный ввод, пользовательские профили, установки, туннели или реальные устройства. DOM-model не является браузером.

## 4. Live HTTP: полный локальный экспорт

Свежий TEMP, свободный loopback, только собственный backend через утверждённый Python -B -m backend. До запуска синтетический JSONL с 45 короткими записями {"i":0..44,"text":"fixture Ж","api_key":"synthetic-only"} в LESSON08_LOG_PATH. Backend добавляет startup и свои SQL audit события, поэтому считать фактический снимок после startup, не фиксировать общее число 45. GET /api/settings/journal?page=1 с Host локального стенда: 200, no-store, newest-first по порядку записей, page 1, snapshot и реальные total_pages/total_events. Сохранить snapshot; GET page=2 и last с тем же snapshot; проверить, что страницы не дублируют события (сверить фактические записи синтетического файла), произвольный номер, page=0, page=last+1, snapshot=1, дублирующиеся параметры 422. Добавить одну синтетическую строку в тестовый журнал только при отсутствии активных операций; проверить прежний snapshot и новый page1. GET /api/settings/journal/export: attachment events.jsonl, no-store, length совпадает с фактическими байтами; каждая строка JSON, все записи на начало выгрузки в порядке записи, точные i 0..44, маскирование synthetic-only; исходный файл неизменен после обоих чтений. Никаких model calls, raw secrets или аудио. Foreign Host/Origin 403, POST 405, export?path=private 422; /logs/events.jsonl 404. Ошибка при повреждённой записи на отдельном синтетическом экземпляре: 503 без attachment. При доступном браузере выполнить фактическое скачивание синтетического файла, сверить число и JSONL; при недоступности конкретный NOT_EXECUTED. Повторить health/assets/no-key STT/TTS и закрытые private paths из task-32, без внешних API. Остановить собственный процесс, listener free; при недоступности loopback не обходить. Не публиковать реальные журнал/ключ/БД; отчёты только безопасные результаты.

## 5. Gate

Target 7/7, полные 166/166 оба, Node 31/31, builders, live HTTP export и границы, run.json/ancestry PASS. Реальный браузер, A-05–A-11/TD-01–TD-05 и фактический провайдер ещё не приняты. LLM_FACT_MISMATCH не объявлять исправленным, не отключать строгую проверку и не повторять реальный запрос. После отчёта владелец получает возможность проверить исправление и передать нужную часть старого журнала. Не менять исходные данные, не переносить их в новый worktree, не публиковать новый task в TESTER. Формальный progress_status по режиму CBM, машинный контракт FINAL не изменять.
