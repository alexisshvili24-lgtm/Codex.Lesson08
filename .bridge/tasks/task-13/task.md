# task-13 — устранение незакрытых SQLite-соединений в тестах настроек

Проект project-05578ecb1c17. DELIVERY_ID=cd0f45a7-56fe-441a-b348-de486580f0c0 (NORMAL_RESULT). Ветка bridge/task-13, целевая base main f5557c895ef15007a38e9d153d935d13cba9f4b0, источник ветки — подтверждённый CBM отчётный SHA task-12 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 (PR #12, RUN 1ea861f6-fcb5-4d75-9097-e51c593cc057).

Актуальные docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/SETTINGS.md, DATABASE.md, LOGGING.md, MCP.md и унаследованные .bridge/tasks/task-12/task.md, result.md, все attempt-01. Прочитать из закреплённой ревизии. Этапы 0–3 приняты, этап 4 открыт.

Task-12 / PR #12: RUN 1ea861f6-fcb5-4d75-9097-e51c593cc057, FINISHED_WITH_FAILURE / ON_TRACK / PUSHED. Проверяемый HEAD 0142e3c7d73266638afc24a92411cc22f9d0a3a1, подтверждённый итоговый SHA 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91. Отчёт и все 10 файлов attempt-01 прочитаны. Python 3.14.10, SQLite 3.50.4, cryptography 51.0.1, MCP 1.30.0, pip check и probe runner PASS. Все 64 прежних теста ok в обоих полных прогонах. Целевой набор 7/16 ok, 9 ERROR (10.081 s); полный runner 72/80 ok, 8 ERROR (21.193 s); discovery 70/80 ok, 10 ERROR (20.693 s). Все traceback указывают на TemporaryDirectory.cleanup и WinError 32 при удалении data.sqlite3; отдельных assertion failures нет. Синтетический Windows Credential Manager probe PASS: создание, чтение, расшифрование в независимом процессе и удаление только собственной записи. Live HTTP/browser NOT_EXECUTED: timeout на loopback, включая разрешённый elevated health, IAB ERR_CONNECTION_TIMED_OUT; реальной Polza проверки не было. Gate не пройден; ручная приёмка не проводилась. С оценкой ON_TRACK согласны.

Причина по статическому анализу: четыре with sqlite3.connect(self.cfg.db_path) as c в tests/test_settings.py не закрывали соединение. Контекст транзакции sqlite3 не является контекстом закрытия. Production Database.connection уже использует finally conn.close(); приложение не изменялось. Исправление проверяем новым тестом и повтором неуспешных наборов, не выдаём гипотезу за результат до тестирования. Новый helper fixture_connection использует closing и транзакционный контекст. Не добавлять функциональность этапа 5, не выполнять платные и реальные Polza-запросы, не читать реальные credentials. Не изменять код/тесты, постоянный runtime, Git или предыдущие отчёты. Исторические материалы task-12 являются частью baseline нового задания, а не новыми локальными файлами.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-13/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task13-"+[guid]::NewGuid())))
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
Discovery ограничить 300 сек собственного процесса. Сохранить exit code, stdout/stderr и реальные числа. Ожидаются 17 целевых тестов, 81 полный runner и discovery (64 прежних + 16 task-12 + 1 новая проверка); без skip/failure/error. При ином количестве сообщить фактическое; не менять тесты. Относительно task-12 изменён только tests/test_settings.py: fixture lifetime, новый regression и проверка run.json task-13. Все бизнес-assertions сохранены. Повтор всех трёх ранее неуспешных прогонов обязателен. Дополнительно сохранить строки результата нового test_fixture_connection_closes_on_success_and_exception. Ошибки cleanup, ResourceWarning незакрытых SQLite соединений, скрытые ошибки, skip и неполное завершение не являются PASS. Сценарии:
- Новый lifetime regression: реальный SQLite, strong references удерживаются после выхода; соединение закрыто на нормальном и исключительном путях, commit первого INSERT, rollback второго INSERT, после повторного чтения остаётся только первая строка. Удаление именно своего файла без gc.collect, retry, ignore_cleanup_errors или подавления ошибки. Все TemporaryDirectory cleanup проходят без WinError 32. Проверить четыре прямых использования helper в прежних тестах и отсутствие изменений исходных бизнес-проверок.
- Настройки по умолчанию: ключ отсутствует, STT/LLM по согласованному каталогу, TTS off, voice null, no model calls. Проверка без ключа отказывается до transport.
- Fernet ciphertext BLOB, отдельный MemorySource, расшифровка только в backend, сохранение после нового экземпляра, одинаковый key_id при повторном вводе того же ключа, новый для другого ключа, delete, re-add. Секреты/ключ шифрования не встречаются в DB/JSONL/HTTP, включая ошибочные запросы, лишние поля, query и provider raw metadata/HTTPError. Не печатать синтетический или реальный ключ в отчёт.
- Отказ источника/чтения/неверный Fernet key не приводит к plaintext fallback/перезаписи; явное удаление возможно; отсутствие ключа не вызывает transport.
- Отрицательные Origin/Host (DNS rebinding), отсутствие JSON, extra, неверные типы, чужой URL, произвольный ID модели и голос; только local allowed routes.
- Фиксированный GET https://polza.ai/api/v1/key, Bearer, TLS default, no redirects, timeout, bounded response, parse Decimal без float. Заглушка успешных metadata с точным usage RUB, ошибки 401/403/402/429, транспорт, неверный формат/NaN/negative, без повторного вызова, stale usage invalidated. provider request/response correlate operation_id, no raw secret, typed code/cost unknown. Нет платных вызовов.
- Реестр ролей и fixed TTS choices off/flash/lite/mai сохраняются; voice unavailable до этапа 10; сохраняется после перезапуска, не вызывает provider. Промпт/голос/LLM ещё не подключены.
- Exact Decimal usage_events: actual+estimated без округления, unknown отдельно, один call_id не дублируется, конфликт не выдаётся за успех, reconcile unknown→actual без нового начисления, история сохраняется при смене/удалении/повторном вводе ключа и рестарте.
- Добавочная миграция v2→v3 с реальной v2 fixture, 21 бронь и seed сохранены, instance_id стабилен, FK/integrity, rollback при конфликте DDL без сброса. Проверить SQLite>=3.37, FK=1, DELETE, synchronous=2, busy_timeout=3000, unknown version no reset. Существующие тесты MCP и расписания должны сохраниться.
- Нет /api/chat, /api/stt, /api/tts, /api/usage, публичного /mcp. run.json и UI IDs. Проверить реальный код redaction и отсутствие plaintext секретных полей, не считать тесты доказательством полного аудита.


## 2. Windows Credential Manager

Task-12 synthetic Credential Manager probe подтверждён PASS в опубликованном отчёте 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 и 06-credential-probe.log. Реализация secret_store.py, probe_credentials.py и requirements.txt неизменны. При сопоставимых OS, версии Python/cryptography и правах не повторять успешную проверку без причины; указать, что используется подтверждение предыдущего задания, а не новый PASS. При существенной смене среды/прав или необходимой диагностике и только при штатном разрешении запустить прежний синтетический probe из task-12, timeout 60 s; очистить только его уникальную тестовую запись. Реальные credentials не читать. Никаких внешних запросов.

## 3. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git merge-base --is-ancestor 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 HEAD
git diff --name-status f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git diff --name-status 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 HEAD
git diff --name-status 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 HEAD -- backend index.html app.js styles.css requirements.txt README.md .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 .bridge/tasks/task-8 .bridge/tasks/task-9 .bridge/tasks/task-10 .bridge/tasks/task-11 .bridge/tasks/task-12 docs/TZ.md docs/TECH_DEBT.md docs/SETTINGS.md docs/LOGGING.md docs/DATABASE.md
```

HEAD совпадает с закреплённым TASK_HEAD_SHA; обе ancestry exit 0. Накопленный diff от main: исходные 23 файла реализации task-12, 11 файлов опубликованного отчёта task-12, два новых task-13/task.md и run.json; уже существовавшие в task-12 tests/test_settings.py, docs/PLAN.md, .bridge/project_memory.md дополнительно изменены. Diff текущей итерации от report head task-12 — ровно пять файлов: tests/test_settings.py, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-13/task.md и run.json. Защищённый diff пуст, исторический task-12 включая result.md и все test-results неизменен. Приложение, зависимости, тесты других модулей не изменены. Проверить run.json UTF-8 strict JSON schema_version=1/task=13/branch bridge/task-13/worktree task-13; python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C; предыдущие run.json неизменны. Не считать опубликованные прежние отчёты грязным деревом. Отдельно проверить отсутствие секретов.

## 4. Живой backend / browser регрессия

Повторить внешний isolation preflight в отдельной разрешённой сессии, запуск собственного сервера python -B -m backend --port 8768, при конфликте выбрать свободный, не завершать чужое. GET /api/health ready stage=4 external_calls=false provider_key_check_available=true; /api/settings 200, key_state absent, masked/null, TTS off, 4 choices, key_usage null; POST /api/settings/check {} без ключа -> 409, не provider; PUT invalid model/extra -> 422; Host/Origin чужой -> 403. GET/POST /mcp, /sse, /api/mcp, /api/reservations, /api/chat, /api/stt, /api/tts -> 404, личные файлы/DB/log/backend -> 404. GET /api/schedule на 7 днях, 20 seed, 76 часов, правильная вместимость, invalid query 422. GET /, CSS/JS 200, hashes локальных файлов совпадают, no-store. Listener только loopback собственного процесса, без нового публичного MCP. В живом сервере без fixture не сохранять ключ, не инициировать запрос Polza; verify no provider events/paid calls. При необходимости изолированный браузерный fixture может запустить create_app с MemorySource и fake transport, без изменения исходников; явным образом отмечать fixture вместо реального production provider. Проверять только согласованные локальные endpoints.

Browser: «Настройки» (интерфейс, маска отсутствующего/сохранённого ключа на fixture, disabled check/delete без ключа, save/replace/delete с synthetic key только в fixture, кнопки/статус ожидания/ошибки, TTS выбор, reload/restart persistence, voice disabled до этапа 10, суммы/unknown и no localStorage; отсутствие provider вызова без явной проверки, provider fixture error/ok), возврат «Промпт» и к диалогам, «Столик на среду», «Большая компания», новый/старый диалог. Клавиатура, видимый focus, 1440×900 и 320×800 без horizontal overflow, длинные значения, 200% zoom если доступно; реальные resource hashes и network trace если доступны. Не подменять отсутствие browser/loopback результатом ASGI, preview или статическим анализом. При отказе IAB/loopback оценить допустимые альтернативы, затем NOT_EXECUTED; не повторять бессмысленно и не обходить политику. Завершить собственный сервер Ctrl+C, подтвердить освобождение порта, очистить только идентифицированные временные артефакты. Сохранить безопасные наблюдения и финальный Git status.


## 5. Gate

PASS только по фактически выполненным проверкам, FAIL — наблюдаемое нарушение, NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — 17/17 и 81/81 без WinError 32 или других ошибок, явное освобождение тестовых SQLite соединений, сохранность commit/rollback и прежних проверок. Если WinError 32 сохраняется, не удалять чужие файлы, не игнорировать cleanup, сохранить точную диагностику и не повторять бессмысленно. Live/UI ограничения не подменять автоматическим PASS. TD-01–TD-05 остаются открыты, реальная проверка Polza и ручная приёмка владельцем ещё предстоят. Этап 5 не начинать. CBM публикует только допустимые текущие отчётные материалы; TESTER не изменяет Git.
