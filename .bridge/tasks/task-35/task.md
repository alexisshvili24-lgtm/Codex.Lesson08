# Task-35 — этап 11: диагностика отдельного probe и live HTTP

Task-34 / PR #34, RUN 5288e066-35aa-4cf2-a70d-3ea3314da440, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD 35681c2e2077db86d8b1ca64101db4eaf8cc0161, подтверждённый итоговый SHA ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2; report-only commit. result.md, все шесть логов и три diagnostic файла получены. Оба целевых теста исправления JSON PASS (8.090/8.429 s); полные runner/discovery 168/168 (469.616/470.098 s), exit 0. Node 31/31/builders task-33 применимы по проверенной идентичности. Отдельный probe 2/16 PASS, 14 ERROR при lifespan до модельного запроса: JournalUnavailable/FileNotFoundError в Journal.write (строка 123), причина ОС и конкретная операция не сохранены. Все 16 probe cases прошли в обоих полных наборах. Не считать изолированный отказ доказанным дефектом приложения либо уже устранённым сбоем среды. Live HTTP NOT_EXECUTED: единственный лог Own server readiness request failed, без стадии старта/exit/ошибки соединения. IAB ERR_CONNECTION_TIMED_OUT; PARTIAL_REPORT SAFE/INCOMPLETE. Наблюдаемые регрессии исправления LLM_FACT_MISMATCH PASS, но обязательные разногласие probe и live HTTP остаются открыты. Ручная приёмка не завершена.

Task-35 — этап 11: диагностический прогон probe и живого HTTP, без изменений приложения. NORMAL_RESULT DELIVERY_ID 04578490-6435-40c4-8919-6b9733a46af4; источник ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Новый TESTER-only tests/task35_diagnostics.py, не входит в unittest discovery: отдельная свежая разрешённая TEMP на каждую команду, вложенный write/flush/fsync preflight, длины путей без значений, сохранение исходного Journal._fail с дополнительным безопасным errno/winerror/stack и признаками parent/изоляции в тестовом процессе; один обоснованный целевой запуск существующих 16 тестов. Причина task-34 неизвестна; возможные проблемы TEMP/доступа проверяются, не утверждаются. Второй режим запускает собственный backend через тот же Python --port на свободном loopback 18768..18778, без прокси, с подтверждённым startup marker, bounded readiness, безопасными сведениями stdout/stderr/exit, полными сценариями чтения/выгрузки журнала, health/assets, no-key STT/TTS и закрытыми путями; отдельно повреждённый журнал. Останавливает исключительно собственный тестовый процесс. Не трогать 8768, рабочие данные и сеанс владельца, не обходить sandbox. Исходники и все входы ранее успешных 168 тестов и 31 Node неизменны, поэтому сохранить оба полных PASS и целевые 2/2 как исторические, не повторять ради формальности. Новый run.json отдельно сверить. Не менять fail-closed, fsync, настройки, зависимости, ТЗ, долг или модели. Если probe 16/16 и live HTTP PASS, представить владельцу для продолжения приёмки; если ошибка не воспроизводится, так и зафиксировать, не утверждать установленную первопричину. Если недоступность среды или дефект сохраняется, сохранить точную диагностику и не запускать бесконечные повторные попытки. Реальный браузер, A-05–A-11/TD-01–TD-05 открыты.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/LOGGING.md, docs/ACCEPTANCE.md, task-34/task.md и result.md по закреплённой ревизии. TESTER только исполняет готовые проверки; не исправляет приложение, тесты, Git, зависимости, CBM, защиты и рабочие данные. Никаких реальных ключей, устройств, платных запросов или обращения к существующему приложению владельца.

## 1. Git, среда, неизменность ранее проверенного кода

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2 HEAD
git diff --name-status ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2 HEAD
git diff --name-status ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2 HEAD -- backend app.js index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-34 docs/TZ.md docs/TECH_DEBT.md
git diff --name-status ab0cbe6fe702caa3bcc38a379cedcbf8a9ea12a2 HEAD -- tests
~~~

HEAD=TASK_HEAD_SHA; оба ancestry exit 0; защищённый diff пуст, tests diff только добавленный tests/task35_diagnostics.py, не обнаруживаемый unittest. Все изменения текущей итерации: tests/task35_diagnostics.py, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-35/task.md и run.json. Сохранены предыдущие task/run/result/test-results, накопленные изменения относительно main. Сверить JSON run.json v1: task/branch/worktree 35, launch/stop точно наследуют task-34, backend/__main__.py доступен, рабочий каталог ".", штатный порт 8768 не меняется. До тестов дерево чистое, после только разрешённые материалы попытки. Не запускать GUI CBM. Два полных PASS 168/168 task-34, целевые 2/2 и 31/31 Node/builders применимы только при точной идентичности входов; не выдавать за новые запуски.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l35-'+[guid]::NewGuid().ToString('N').Substring(0,10))
$prefix=$worktree.TrimEnd('\','/')+[System.IO.Path]::DirectorySeparatorChar
if ($testRoot.Equals($worktree,[System.StringComparison]::OrdinalIgnoreCase) -or $testRoot.StartsWith($prefix,[System.StringComparison]::OrdinalIgnoreCase)) { throw 'TEMP inside worktree' }
New-Item -ItemType Directory -Path $testRoot -ErrorAction Stop | Out-Null
$env:LESSON08_DB_PATH=Join-Path $testRoot 'restaurant.sqlite3'
$env:LESSON08_LOG_PATH=Join-Path $testRoot 'events.jsonl'
$env:TEMP=$testRoot
$env:TMP=$testRoot
$env:TMPDIR=$testRoot
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPYCACHEPREFIX=Join-Path $testRoot 'pycache'
$env:PIP_CACHE_DIR=Join-Path $testRoot 'pip-cache'
$py='D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { throw 'Approved interpreter unavailable' }
& $py -B -c "from pathlib import Path; import os,tempfile,sys,sqlite3; from backend.config import Config,ROOT; from importlib.metadata import version; c=Config.from_env(); assert sys.version_info[:3]==(3,14,10) and sys.prefix!=sys.base_prefix and sys.dont_write_bytecode; assert all(not x.resolve().is_relative_to(ROOT.resolve()) for x in (c.db_path,c.log_path,Path(tempfile.gettempdir()))); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); assert all(version(n)==v for n,v in pins.items()); print('ISOLATED=True'); print(sys.version.split()[0],sqlite3.sqlite_version); print('PINS=PASS')"
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
& $py -B -m pip check
if ($LASTEXITCODE -ne 0) { throw 'pip check failed' }
~~~

Не публиковать абсолютные пути, окружение, содержимое файлов, приватные ID или секреты. Безопасные диагностики: этап, errno/winerror, имена тестов, basename/function/line, длины путей, наличие родителя, exit и время. При конкретном отказе sandbox и только при доступном штатном разрешении по codex.md допустим минимальный запрос разрешения; перед запуском вновь preflight. Не менять Windows/Defender, политики, proxy, firewall, права или настройки среды глобально; не обходить защиту. Не использовать системный Python, pip install, новый venv. Если preflight FAIL, не запускать тесты в ошибочной среде. Не повторять попытки вслепую. Зафиксировать режим выполнения.

## 2. Целевой probe

В свежем разрешённом корне из §1:

~~~powershell
& $py -B tests/task35_diagnostics.py probe
~~~

Ожидается filesystem_preflight PASS (создание вложенной TemporaryDirectory, запись, flush/fsync и readback), PATH_LENGTHS без самих путей, обнаружено 16 случаев, все 16 PASS, exit 0, 16 уникальных совпадающих timing-пар. Это один целенаправленный повтор после устранения неопределённости preflight: обёртка Journal._fail в тестовом процессе только дополняет безопасную диагностику и вызывает исходную функцию; не подменяет поведение и не подавляет исключение. В некоторых намеренно негативных тестах JOURNAL_FAILURE_CONTEXT допустим вместе с PASS. При FAIL зафиксировать конкретные тесты, реальные errno/winerror, stack, наличие parent, длину и признак изоляции, до/после запуска. Если сбой не воспроизвёлся, записать причину как не установленную, не утверждать, что виноват sandbox или длина пути. При блокере не запускать слепые повторы. Outer deadline 150 s с захватом полного безопасного stdout/stderr. Исторический FAIL task-34 сохранить. Прежние полные наборы не повторять при неизменных тестовых входах.

## 3. Живой HTTP

Новая PowerShell-сессия и отдельный свежий корень §1:

~~~powershell
& $py -B tests/task35_diagnostics.py http
~~~

Harness создаёт две отдельные синтетические БД/журналы под разрешённым TEMP, запускает только собственный backend тем же интерпретатором через -B -m backend --port, выбирает свободный порт 18768..18778 (никогда 8768), не использует proxy и не делает внешних запросов. До readiness требует startup marker именно от собственного процесса, bounded 45 s, проверяет health и локальный startup audit. При ошибке сохраняет тип/errno/winerror/безопасный stack и SERVER_CONTEXT (exit, стадии старта и типы причин). Если permission/port/startup/readiness отказ, указать какие проверки NOT_EXECUTED и почему; не объявлять их FAIL приложения без доказательств, не обходить ограничения. Сохранить последовательность PASS и первый отказ, при необходимости точное безопасное пояснение к строке из исходника. Outer deadline 180 s; завершение собственного процесса обязательно; если внешняя остановка потребуется, определить только подтверждённый собственный дочерний процесс и не завершать неизвестные процессы.

Ожидается LIVE_HTTP_ALL_PASS, exit 0. Проверки: health stage10/external_calls false; 45 записей до запуска + фактические startup записи, полный стабильный snapshot, точные счётчики и порядок всех страниц, direct first, append только синтетического файла без параллельных операций, старый snapshot стабильный и refresh видит новое; export полный, хронологически и с точным Content-Length, UTF-8/JSONL, маскирование, нет рекурсивных записей, исходник неизменен; неверные параметры 422, foreign Host/Origin 403, POST 405; отдельный повреждённый экземпляр 503 без attachment. Defaults key absent/tts off/voice null/candidates unverified, assets exact/no-store; no-key STT 409 и проверки формата/размера/границ; TTS no fresh grant 409 и extra text/query/границы; нулевые расходы и отсутствие turn, metadata-only аудио, отсутствие raw/Base64, audio files, закрытые private paths и отсутствие model request. Подтвердить остановку каждого своего процесса и отсутствие listener. Не трогать существующий экземпляр на 8768 и не читать/публиковать данные владельца. Если harness сам оказался некорректен, отметить ошибку harness, TESTER его не меняет.

## 4. Реальный браузер и gate

При наличии разрешённого реально доступного изолированного браузера проверить fixture task-33/34, журнал, скачивание, viewport 1440/320, zoom 200%, клавиатуру, длинную строку. Готовый offline fixture: approved Python -B tests/build_settings_ui_fixture.py --output <новый путь под TEST_ROOT>. Не повторять при установленной невозможности доступа, зафиксировать текущий инструмент и причину NOT_EXECUTED. Node DOM-model не является реальным браузером; не использовать профиль пользователя, системный ввод, туннели или установки.

Gate: target probe 16/16, live HTTP PASS, run.json/Git PASS, подтверждённая неизменность входов предыдущих полных PASS и целевых тестов. Если не достигнут, сообщить конкретный блокер, не маскировать его и не повторять бесконечно. Если достигнут, владелец продолжит ручную приёмку на новой версии; A-05–A-11/TD-01–TD-05 и фактические Polza/микрофон/звук/браузер остаются открыты до проверки. Тестовые и отчётные данные только синтетические; не публиковать сырые stdout/stderr, SQLite, исходный журнал, ключи, значения env. Все разрешённые материалы только в текущем attempt. Не менять машинный контракт FINAL. Никаких merge, этапа 12, CI/GHCR/VPS или новых функций.
