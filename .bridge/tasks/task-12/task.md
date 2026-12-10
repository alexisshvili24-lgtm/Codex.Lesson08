# task-12 — настройки, API-ключ и Polza

Проект project-05578ecb1c17. Ветка bridge/task-12, base main f5557c895ef15007a38e9d153d935d13cba9f4b0. DELIVERY_ID=5d7bac65-35c7-480f-b4bc-e836bc3c42c0 (MANUAL_RESUME).
ТЗ docs/TZ.md, план docs/PLAN.md, долг docs/TECH_DEBT.md, память .bridge/project_memory.md, docs/SETTINGS.md, DATABASE.md, LOGGING.md, MCP.md. Прочитать закреплённые версии. Этапы 0–3 приняты. Предыдущий task-11 / PR #11: исходный ee964db0312b2b9969a99610030f855b9bebe16a, итоговый отчёт 0a9901dcfb6734a772a08b276ba21fd28e360839, merge f5557c895ef15007a38e9d153d935d13cba9f4b0; 16/16 MCP, 64/64, FINISHED_OK / ON_TRACK, ручная приёмка 10.12.2026. Живой HTTP/listener/browser в TESTER NOT_EXECUTED, TD-01–TD-05 открыты. PR #9 не принят, не baseline.

Цель: проверить settings/usage_events v3, безопасное сохранение/замену/удаление ключа, отдельный Fernet key, строгие назначения моделей, exact Decimal и idempotent reconciliation, внешний контракт GET /key на заглушках, реальные UI/API локально, отсутствие утечки. Не делать этап 5: нет LLM/STT/TTS/промпта/платных вызовов, публичного MCP, регистрации или CI/Docker. TESTER не изменяет код/тесты, не меняет постоянное окружение владельца, не выполняет Git-публикацию, не читает реальные Credentials/ключи и не отправляет реальные запросы Polza. Не загружать чужую рабочую БД/лог, не открывать сервер на внешнем интерфейсе.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-12/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task12-"+[guid]::NewGuid())))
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
$py = 'python'
& $py -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```
Если dependencies не соответствуют requirements.txt, создать одноразовый venv вне worktree и установить именно объявленные зависимости с предусмотренным разрешением среды. Это не разрешение на глобальную установку, сторонние пакеты или изменение lesson08-runtime. Указать точный interpreter и фактические версии Python, SQLite, FastAPI/Uvicorn/tzdata/MCP/cryptography/AnyIO/Pydantic/Starlette, pip check. Если Windows socketpair/loopback блокируется, только штатный минимальный запрос разрешения §7.1 codex.md при допустимой политике. Не считать прошлый отказ действующим без проверки. Не выводить переменные окружения с секретами. Не читать реальный API-ключ, не использовать реальные данные. TESTER не делает даже metadata запрос Polza; обычные тесты используют injected transport.

## 1. Автоматические тесты

В согласованной изолированной среде:
```powershell
& $py --version
& $py -B -c "import sqlite3; from importlib.metadata import version; print('SQLite',sqlite3.sqlite_version); print({x:version(x) for x in ('mcp','fastapi','uvicorn','tzdata','cryptography','anyio','pydantic','starlette')})"
& $py -B -m pip check
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_settings --timeout 240
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```
Discovery ограничить 300 сек собственного процесса. Сохранить exit code, stdout/stderr и реальные числа. Ожидаются 16 новых тестов, 80 полный runner и discovery (64 прежних); без skip/failure/error. При ином количестве сообщить фактическое; не менять тесты. Старые тесты изменены только для stage=4/schema_version=3 и нового разрешённого fetch settings. Сценарии:
- Настройки по умолчанию: ключ отсутствует, STT/LLM по согласованному каталогу, TTS off, voice null, no model calls. Проверка без ключа отказывается до transport.
- Fernet ciphertext BLOB, отдельный MemorySource, расшифровка только в backend, сохранение после нового экземпляра, одинаковый key_id при повторном вводе того же ключа, новый для другого ключа, delete, re-add. Секреты/ключ шифрования не встречаются в DB/JSONL/HTTP, включая ошибочные запросы, лишние поля, query и provider raw metadata/HTTPError. Не печатать синтетический или реальный ключ в отчёт.
- Отказ источника/чтения/неверный Fernet key не приводит к plaintext fallback/перезаписи; явное удаление возможно; отсутствие ключа не вызывает transport.
- Отрицательные Origin/Host (DNS rebinding), отсутствие JSON, extra, неверные типы, чужой URL, произвольный ID модели и голос; только local allowed routes.
- Фиксированный GET https://polza.ai/api/v1/key, Bearer, TLS default, no redirects, timeout, bounded response, parse Decimal без float. Заглушка успешных metadata с точным usage RUB, ошибки 401/403/402/429, транспорт, неверный формат/NaN/negative, без повторного вызова, stale usage invalidated. provider request/response correlate operation_id, no raw secret, typed code/cost unknown. Нет платных вызовов.
- Реестр ролей и fixed TTS choices off/flash/lite/mai сохраняются; voice unavailable до этапа 10; сохраняется после перезапуска, не вызывает provider. Промпт/голос/LLM ещё не подключены.
- Exact Decimal usage_events: actual+estimated без округления, unknown отдельно, один call_id не дублируется, конфликт не выдаётся за успех, reconcile unknown→actual без нового начисления, история сохраняется при смене/удалении/повторном вводе ключа и рестарте.
- Добавочная миграция v2→v3 с реальной v2 fixture, 21 бронь и seed сохранены, instance_id стабилен, FK/integrity, rollback при конфликте DDL без сброса. Проверить SQLite>=3.37, FK=1, DELETE, synchronous=2, busy_timeout=3000, unknown version no reset. Существующие тесты MCP и расписания должны сохраниться.
- Нет /api/chat, /api/stt, /api/tts, /api/usage, публичного /mcp. run.json и UI IDs. Проверить реальный код redaction и отсутствие plaintext секретных полей, не считать тесты доказательством полного аудита.

## 2. Windows Credential Manager — отдельный synthetic probe

Если штатная политика и разрешение среды допускают запись одной временной Generic Credential и её удаление, выполнить из корня worktree с тем же изолированным interpreter:
```powershell
& $py -B -c "import runpy; runpy.run_path('tests/probe_credentials.py',run_name='__main__')"
```
Probe создаёт уникальный случайный ID с префиксом probe-, читает только его, шифрует синтетическое значение и проверяет независимый дочерний Python-процесс (timeout 20 s), очищает только собственную запись в finally и проверяет отсутствие. Не читать/перечислять личные Credentials; не трогать реальные lesson08 records. Запуск ограничить 60 s; если отказ политики, NOT_EXECUTED, не пытаться обходить. При отказе очистки сообщить точную безопасную диагностику и не удалять ничего массово. Фиксировать результат этого probe отдельно от 80 автотестов; синтетическое подтверждение не равно фактической доступности ключа владельца. Секреты не выводить. В живом UI при использовании синтетического ключа также не оставлять постоянную запись Credential Manager: предпочтительно не создавать её без разрешения, либо запускать только специальный изолированный fixture с injected MemorySource и transport, не менять исходники и не отправлять запросы Polza. Если такой браузерный fixture недоступен, проверить read-only экран, ввод без сохранения и явно отметить остальные UI write-сценарии NOT_EXECUTED. Не использовать реальные личные ключи.

## 3. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git merge-base --is-ancestor 0a9901dcfb6734a772a08b276ba21fd28e360839 HEAD
git diff --name-status f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git diff --name-status f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 .bridge/tasks/task-8 .bridge/tasks/task-9 .bridge/tasks/task-10 .bridge/tasks/task-11 docs/TZ.md docs/TECH_DEBT.md styles.css backend/booking_tools.py backend/restaurant_mcp.py backend/journal.py backend/contracts.py backend/__main__.py
```
HEAD совпадает с закреплённым TASK_HEAD_SHA; ancestry exit 0, защищённый diff пуст. Ожидаются только backend/secret_store.py, polza.py, settings.py, database.py, schema.py, main.py; requirements.txt, README.md, docs/SETTINGS.md/DATABASE.md/LOGGING.md/PLAN.md; .bridge/project_memory.md; index.html/app.js; tests/test_settings.py/probe_credentials.py и четыре точечных корректировки прежних тестов; .bridge/tasks/task-12/task.md/run.json. Проверить отсутствие реальных секретов, опасных команд, arbitrary внешних URL. run.json UTF-8 strict JSON schema_version=1/task=12/branch bridge/task-12/worktree task-12; python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C. Все прежние run.json неизменны. Указать фактический interpreter и возможность импорта новой зависимости; временный TESTER venv не считать окружением ручной приёмки.

## 4. Живой backend / browser регрессия

Повторить внешний isolation preflight в отдельной разрешённой сессии, запуск собственного сервера python -B -m backend --port 8768, при конфликте выбрать свободный, не завершать чужое. GET /api/health ready stage=4 external_calls=false provider_key_check_available=true; /api/settings 200, key_state absent, masked/null, TTS off, 4 choices, key_usage null; POST /api/settings/check {} без ключа -> 409, не provider; PUT invalid model/extra -> 422; Host/Origin чужой -> 403. GET/POST /mcp, /sse, /api/mcp, /api/reservations, /api/chat, /api/stt, /api/tts -> 404, личные файлы/DB/log/backend -> 404. GET /api/schedule на 7 днях, 20 seed, 76 часов, правильная вместимость, invalid query 422. GET /, CSS/JS 200, hashes локальных файлов совпадают, no-store. Listener только loopback собственного процесса, без нового публичного MCP. В живом сервере без fixture не сохранять ключ, не инициировать запрос Polza; verify no provider events/paid calls. При необходимости изолированный браузерный fixture может запустить create_app с MemorySource и fake transport, без изменения исходников; явным образом отмечать fixture вместо реального production provider. Проверять только согласованные локальные endpoints.

Browser: «Настройки» (интерфейс, маска отсутствующего/сохранённого ключа на fixture, disabled check/delete без ключа, save/replace/delete с synthetic key только в fixture, кнопки/статус ожидания/ошибки, TTS выбор, reload/restart persistence, voice disabled до этапа 10, суммы/unknown и no localStorage; отсутствие provider вызова без явной проверки, provider fixture error/ok), возврат «Промпт» и к диалогам, «Столик на среду», «Большая компания», новый/старый диалог. Клавиатура, видимый focus, 1440×900 и 320×800 без horizontal overflow, длинные значения, 200% zoom если доступно; реальные resource hashes и network trace если доступны. Не подменять отсутствие browser/loopback результатом ASGI, preview или статическим анализом. При отказе IAB/loopback оценить допустимые альтернативы, затем NOT_EXECUTED; не повторять бессмысленно и не обходить политику. Завершить собственный сервер Ctrl+C, подтвердить освобождение порта, очистить только идентифицированные временные артефакты. Сохранить безопасные наблюдения и финальный Git status.

## 5. Gate

PASS только по выполненным проверкам; FAIL — наблюдаемое нарушение; NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — новые подтверждения защищённого хранения, миграции, настроек/реестра, точных расходов, ошибок и audit. Реальный ключ/реальная проверка Polza — отдельная ручная приёмка владельца, TESTER не запрашивает ключ и не проверяет его. Если Windows Credential Manager/живой UI недоступны, не выдавать fake vault/ASGI за реальные. Сохранять TD-01–TD-05, не объявлять закрытие этапа 4 или начать этап 5 до решения ChatGPT и владельца. CBM публикует только разрешённые материалы проверки; TESTER не меняет Git.
