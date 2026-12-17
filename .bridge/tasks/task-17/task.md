# task-17 — полноценный сохраняемый текстовый диалог (этап 5)

DELIVERY_ID=19b85a66-8494-49f0-a2c4-aa7412b4413f (MANUAL_RESUME).
Проект project-05578ecb1c17. Ветка bridge/task-17, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Источник подтверждённый CBM report head task-16 dbf32ef977493a74c444c6f914c8aa30e8863e76 (PR #16).
Читать из закреплённой ревизии .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, docs/LLM.md, docs/DATABASE.md, docs/LOGGING.md, предыдущее task-16/task.md, result.md и все восемь файлов attempt-01.

Task-16 / PR #16: RUN 313db741-801a-48c2-86c3-30031fc03af2, FINISHED_OK / ON_TRACK / PUSHED. Авторский HEAD 7c4de884055f59473bbacaa518ce1a553cf8ab62, подтверждённый итоговый SHA dbf32ef977493a74c444c6f914c8aa30e8863e76. Все 8 файлов attempt-01 прочитаны при разборе FINAL; report-only commit. Подготовленный test-runtime Python 3.14.10 и все pins подтверждены, pip check PASS, новых установок не было. Целевые LLM 16/16, полный runner и discovery 100/100, runner probe PASS. Live HTTP PASS: health/settings/schedule/assets/no-store/private paths/invalid-consent/Host/Origin; без платных вызовов. 9/9 Node DOM-model — унаследованный результат task-15, не повторялся, реальный браузер NOT_EXECUTED (IAB loopback refused/timeout). С ON_TRACK согласны. Credential Manager synthetic PASS task-12 — прежний результат. TD-01–TD-05 открыты.

10.12.2026 владелец выполнил отдельную реальную платную проверку DeepSeek в приложении task-16 и прислал два скриншота: зелёный статус «Tool Calling, MCP и JSON подтверждены; обновлений текста: 4, модельных попыток: 2. Стоимость подтверждена.»; ответ «Ресторан открыт с 12:00 до 24:00. Вместимость столиков: 2, 4 и 10 гостей.»; последняя попытка отображена 0,02 ₽, итог LLM приложения 0,03 ₽, STT/TTS 0,00 ₽, метаданные ключа 20,48 ₽ на 23:04:25 +05:00 до обновления. Это округлённые UI данные, не точная исходная стоимость и не независимый просмотр raw provider logs. Реальная совместимость в выполненном сценарии подтверждена ручным запуском, не новым PASS TESTER. Модель/провайдер не менять, платный probe не повторять без причины и согласия. Этап 5 не закрыт; PR 15/16 не сливать отдельно.

Task-17 — полноценный сохраняемый read-only текстовый диалог этапа 5, MANUAL_RESUME DELIVERY_ID 19b85a66-8494-49f0-a2c4-aa7412b4413f. Источник ветки: подтверждённый report head task-16 dbf32ef977493a74c444c6f914c8aa30e8863e76, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. SQLite additive v4: agent_prompt (один), dialog_context (валидированные слоты и дата отсчёта), dialog_turns (пользовательская реплика, финальный ответ или ошибка, уникальный turn_id, pending), индекс usage_by_dialog; сохранить все прежние таблицы/строки/ключ/расходы/seed и миграции v1–3. Диалоги создаются явно, демо-реплики и стоимость убраны из production UI, восстановление из SQLite, промпт общий для всех последующих вызовов. Один read-only агент использует PolzaLLM, native tools для трёх разрешённых MCP read tools. Техническое решение: 2 модельных шага для уточнения без инструмента (JSON plan и final JSON), 3 при необходимости MCP (plan, точный tool_call, final). Каждый вызов/транспортный повтор имеет собственный call_id, общий dialog_id/turn_id, стоимость Decimal или unknown, обновление UI после каждого; повтор запроса с тем же turn_id запрещён. Консервативная фактическая формулировка reply_text формируется по плану и авторитетному MCP, модель генерирует этот текст в реальном потоке; допускаются только соответствующие префиксы, финальные action/slots/reply_text строго проверяются, не обещать свободный стиль текста или полную семантическую безошибочность извлечения. Промпт влияет на модель и извлечение, не может отменить доверенные ограничения. 16 новых Python тестов, 116 ожидаемых всего, 12 JS сценариев; тесты ChatGPT не запускал. Настоящее бронирование/отмена, STT/TTS, просмотр логов и CI не входят в task-17. Gate этапа 5 требует успешных автотестов и ручного текстового диалога владельцем, отдельно от уже принятого probe.

TESTER только запускает готовые проверки. Не изменять исходники, тесты, требования, правила, Git, прежние отчёты, постоянные окружения. Не обращаться к Polza даже для проверки ключа или LLM; не читать рабочую БД/журналы/credentials; только injected synthetic transport и временные данные. Не выполнять реальные платные запросы. Не изменять архитектуру или модель. Не начинать этап 6.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-17/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l17-"+[guid]::NewGuid())))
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
& $py -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```

**Подготовленная среда — обязательный явный интерпретатор для всех Python-команд этой попытки, включая отдельные/разрешённые elevated сессии.** Не использовать системный python, py launcher или lesson08-runtime. Владелец разрешил доступ к отдельному test-runtime для этих проверок; это не разрешение обходить sandbox. При отказе ОС/песочницы использовать штатный минимальный запрос разрешения §7.1 codex.md, если политика допускает. Если доступ/импорты/версии не подтверждаются, сообщить конкретную причину, не повторять бессмысленно и не переключаться молча на другое окружение. Пакеты уже подготовлены, в этой попытке установки и изменения среды не требуются. Никакого сетевого pip, глобальных установок, нового venv или активации чужого окружения. Не изменять настройки CBM.

Проверить фактический интерпретатор, Python и объявленные версии. В том же изолированном контексте:
```powershell
& $py --version
& $py -B -c "import sys,sqlite3; from pathlib import Path; from importlib.metadata import version; expected=Path(r'D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe').resolve(); assert Path(sys.executable).resolve()==expected; assert sys.version_info[:3]==(3,14,10); assert sys.prefix!=sys.base_prefix; print('Interpreter:',sys.executable); print('SQLite:',sqlite3.sqlite_version); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); actual={name:version(name) for name in pins}; print('Direct dependencies:',actual); assert actual==pins; print('Transitive:',{name:version(name) for name in ('anyio','pydantic','starlette','opentelemetry-api')}); import fastapi,uvicorn,tzdata,mcp,cryptography,httpx,anyio,pydantic,starlette"
& $py -B -m pip check
```
Каждая команда exit 0. requirements.txt должен соответствовать task-15 (fastapi==0.165.1, uvicorn==0.55.0, tzdata==2026.6, mcp==1.30.0, cryptography==51.0.1, httpx==0.29.0). Указать фактические версии и exit code; один только pip check недостаточен. Если какая-либо проверка preflight не прошла, не запускать функциональные тесты в ошибочной среде. Не выводить environment dump или значения секретов. Срок каждой команды preflight 30 секунд собственного процесса. Сохранить только безопасные логи.



## 1. Автоматические Python тесты

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_dialog_agent --timeout 240
& $py -B tests/run_suite.py --case test_static_ui --timeout 60
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```

Discovery ограничить 300 сек собственного процесса. Ожидается 16/16 target, 7/7 static, 116/116 runner и discovery (100 прежних + 16 новых), без skip/error/failure/ResourceWarning. Проверить фактические числа и полные stdout/stderr/exit codes. Не повторять credential probe task-12 без конкретной причины; прежний PASS не новый. В прежних тестах изменены только ожидания schema v4, флаг явно доступных model calls, восстановление исходного v2 fixture и whitelist frontend API. 
Сценарии target:
- Native read-only Tool Calling, настоящий SDK MCP, корректная связка assistant/tool ID, итоговый JSON, реальное ASGI частичное событие до окончания provider response, без ложного текста; строго 3 шага для info/tool и 2 для clarify без инструмента. Параллельная реплика другого диалога блокируется, без новых вызовов.
- Сохранение пользователя/ответа/слотов, restart старого диалога, редактируемый глобальный промпт фактически в следующем LLM payload старого диалога, чистый новый диалог, независимая стоимость.
- Расписание дня и проверка свободного на весь интервал столика, >10 гостей не делить, прошедшее сегодня время отвергается, относительный день по Екатеринбургу; отсутствуют реальные изменения брони и write tools; отмена пока не поддержана. Строгие slot type/диапазон/интервал/offset.
- Ошибка missing key сохраняет user_text без paid call, невалидные JSON/plan и запрещённый tool отклоняются, ошибочные факты не стримятся и не сохраняются как success, расходы сохраняются. Повтор turn_id в том же или другом диалоге без новой оплаты. Unknown cost не ноль, отдельные call_id, exact Decimal totals; HTTP/SQL/LLM/MCP audit с dialog/turn ID.
- Защита известных секретов в тексте/промпте, no echo/no logs/DB cleartext; чужой Origin, неверный body, нет публичного MCP и write API. Pending после restart становится error, не возобновляется автоматически. v3->v4 миграция сохраняет настройки, ключ, usage, брони, диалоги и foreign keys, неудачная миграция rollback без сброса. Запуск и stop наследуют task-16.

## 2. UI JavaScript и настоящий браузер

```powershell
$fixtureHtml=Join-Path $testRoot "settings-ui.html"
$fixtureTree=Join-Path $testRoot "settings-ui-dom.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```
Ожидается 12 PASS: 9 прежних сценариев settings/probe (история теперь synthetic server fixture, не production demo), 3 новых:
- глобальный промпт загрузился, сохранился и восстановился после выхода/входа, нет оплачиваемого POST;
- отправка текста ровно один POST, cleared input после accepted, блокировка повторной отправки и навигации, частичный ответ и стоимость до terminal, итоговый ответ/контекст/день, новый диалог чистый и 0 ₽, старый восстановлен;
- error без повторного paid POST, сохранён user_text/error_code, доступный composer.
Node v24.22.3 ранее подтверждён. Node DOM model — не реальный браузер. Не устанавливать новый Node/браузер/пакеты. При наличии разрешённого браузера открыть offline HTML fixture из временной папки с CSP connect-src none. Результат pre#ui-regression-result[data-result="PASS"] и 12 PASS; отсутствие фактического DOM результата не PASS. Дополнительно при доступности реального DOM проверить focus, keyboard, 1440×900/320×800, 200% zoom/длинные данные, pending/error/success, перенос текста, отдельную прокрутку навигации, скрытие правой панели в промпте/настройках. Проверки TD-01–TD-05 не закрывать автоматически, фиксировать фактические наблюдения; полный инструментальный gate этапа 11 сохранён. Исторический отказ loopback/file не постоянный запрет: оценить актуальные разрешённые способы, не обходить политику. Не захватывать системную мышь/клавиатуру без разрешения. Если нет способа — конкретный NOT_EXECUTED.

## 3. Live HTTP / browser (при доступности)

Собственный изолированный сервер & $py -B -m backend --port 8768 (при занятости другой свободный loopback, не завершать чужие процессы). Везде тот же test-runtime, временные DB/log. Проверить GET /api/health stage=5, external_calls=false (нет автоматических вызовов), text_chat_available=true, llm_probe_available=true; /api/settings без ключа и с model_calls_enabled=true (явная функция, не сеть), schedule прежнее. GET /api/dialogs пустой до явного создания; POST /api/dialogs {} создаёт один пустой диалог; GET list и POST /api/dialogs/get с полученным ID возвращают тот же ID, пустую историю, 0, все слоты null; GET /api/prompt и PUT /api/prompt с синтетическим текстом, повторный GET и restart сохраняют. POST /api/dialogs/turn только invalid body/invalid ID для negative HTTP validation; не отправлять валидную реплику в реальный transport. Положительные LLM сценарии исключительно отдельный injected synthetic app/ASGI suite. Проверить no-store, private-path denial, /api/mcp и /api/reservations отсутствуют, чужой Origin/Host для новых API и прежних settings, assets GET. При настоящем браузере проверить реальные локальные UI list/create/prompt/restore/empty states, не вводить ключ и не отправлять платную реплику; для positive chat использовать offline fixture или изолированный injected synthetic transport, не рабочие данные. HTTP и браузер отдельно от ASGI/Node. При сбое зафиксировать актуальное ограничение. Остановить только свои процессы, проверить порт и чистоту дерева.

## 4. Git / run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor dbf32ef977493a74c444c6f914c8aa30e8863e76 HEAD
git merge-base --is-ancestor efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git diff --name-status dbf32ef977493a74c444c6f914c8aa30e8863e76 HEAD
git diff --name-status dbf32ef977493a74c444c6f914c8aa30e8863e76 HEAD -- .bridge/rules .bridge/project_context.json requirements.txt docs/TZ.md docs/TECH_DEBT.md backend/booking_tools.py backend/restaurant_mcp.py .bridge/tasks/task-15 .bridge/tasks/task-16
```
HEAD=TASK_HEAD_SHA; ancestry exit 0; защищённый diff пуст, все task-1–16 и отчёты неизменны. Относительно main — унаследованный код/отчёты task-15/16 плюс текущая итерация. run.json task=17, branch=bridge/task-17, worktree=task-17, schema_version=1, launch/stop идентичны task-16; python -B -m backend loopback 8768 readiness /api/health manual Ctrl+C. Нет новых зависимостей, секретов, CI, Docker или VPS. Только допустимые отчёты task-17 текущей попытки в конце. 
## 5. Gate

PASS только выполненных проверок; NOT_EXECUTED при конкретном ограничении. Реальная совместимость probe подтверждена ручным запуском владельца task-16, не новым PASS TESTER; не повторять оплачиваемый probe. Gate stage 5 — полноценный текстовый диалог с реальным ключом после FINAL и отдельного согласия владельца (несколько реплик с информацией, уточнениями, расписанием и доступностью; история, промпт, новый диалог, расход, restart). Ручная проверка не заменяет реальный браузерный автотест; не считать этап принятым до владельца. Технический долг TD-01–TD-05 остаётся; не переносить критичные ошибки. Не начинать stage 6, не сливать PR. 
