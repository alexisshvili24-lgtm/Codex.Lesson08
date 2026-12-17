# Task-43 — ограничение ожидания, остановка генерации и сохранение расходов

Task-42 / PR #42: подтверждённый итоговый SHA b8c55efbcdc0bb93d8611abd0cd1ac8299eb8216, RUN ef5a26d3-93f8-4d8c-9981-7a61b0ca509d, attempt-01, FINISHED_OK / NOT_EVALUATED / PUSHED. TESTER: один discovery 189/189, 682.104 s, exit 0, Git/run.json/изоляция/pins PASS, ON_TRACK; UI 32/32 из Task-40 исторически, не новый запуск. В ручной приёмке 15.12.2026 первая реплика «Привет. Мне нужен столик на пятницу на 12 человек на 3 часа дня» не получила содержательного ответа. По ранее разобранному экспортированному JSONL: одна LLM-попытка в 22:05:08 YEKT, HTTP 200, статусы waiting_provider до ~110 s, ни одного content/tool argument, MCP не вызывался, стоимость неизвестна (не ноль); дальнейший запрос не подтверждён, приложение остановлено владельцем. Не доказано, что новый протокол либо выбранная модель виноваты; реальные сценарии Task-42 и STT cost остаются открытыми. Исходный журнал и локальные идентификаторы не переносить в Git. Повторный поиск фрагмента файла в текущем обращении не дал индексированного результата; выводы инцидента основаны на ранее выполненном анализе, не на новом полном прочтении.

Task-43 / MANUAL_RESUME DELIVERY_ID 999eeaa6-729f-4301-9494-5a7d2fd3e25e. Владелец согласовал 15.12.2026 ограничение ожидания содержательного начала 30 s, общий deadline реплики 90 s, отключение автоматических повторов LLM, остановку генерации, фазу и время ожидания. Наследовать b8c55efbcdc0bb93d8611abd0cd1ac8299eb8216, PR в main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Не менять архитектуру Task-42, модель, параметры маршрутизации/reasoning, календарь, схемы/смысловую обработку, SDK, STT/TTS или схему SQLite. Не добавлять финансовый бюджет.
Сервер: одна оплачиваемая попытка на каждый логический шаг LLM (включая диагностический probe); transport timeout/ошибка/неполный поток не инициируют повтор. Первый deadline 30 s с момента отправки, включая подключение/headers; SSE keepalive, пустые дельты, имя инструмента без аргументов и reasoning сами по себе не считаются содержательным началом. Только непустой content либо tool arguments до срока переводят ожидание на остаток абсолютного 90 s deadline вызова. Для диалога дополнительно один общий monotonic deadline 90 s от начала принятой операции, не сбрасывать после MCP/метаданных, проверять перед новыми модельными шагами, MCP connect/execute и финальным сохранением. Таймауты ограничивают асинхронное ожидание и запуск следующих операций; не обещать жёсткое прерывание системного fsync/SQL, блокирующей синхронной операции или уже начавшегося внешнего списания. При 30 s без данных закрыть поток, сохранить cost actual/unknown, показать фазу обновления метаданных (существующий bounded GET; не генерация) и терминальную ошибку LLM_FIRST_RESPONSE_TIMEOUT. Общий TURN_TIMEOUT, LLM_TIMEOUT и TURN_STOPPED отличаются от транспортного отказа. Никаких новых скрытых генераций.
Остановка: UI отправляет POST /api/dialogs/turn/stop только с текущими dialog_id/turn_id, сервер сопоставляет точную активную операцию в единственном процессе и отменяет только её producer task. Повтор/stale/mismatch не останавливают другие реплики, проверка Host/Origin и строгой схемы сохранена. Отдельный producer владеет scope таймаута, очищает async generator/лок при завершении/отключении; поток отправки не используется как произвольная цель cancel. Успешная запись брони/отмена не откатываются из-за прекращения генерации; при подтверждённом commit прежний BOOKING_*_REPLY_FAILED, при неизвестном результате записи прежний MCP_WRITE_UNKNOWN, не повторять write. До сетевой попытки остаётся durable usage row, после отмены фиксируются доступные usage или unknown; в уже завершённом шаге известная сумма не теряется. Обновление provider metadata после прерванного запроса может быть отложено до следующего открытия настроек; уже отправленный запрос может быть тарифицирован.
UI: доступная кнопка «Остановить генерацию» только во время текущей реплики, блокировка повторного stop, реальный статус LLM/MCP/финала/обновления расходов, прошедшее время от отправки (отдельный визуальный счётчик без ежесекундного aria-live), после terminal сверять SQLite/расходы, не запускать TTS для остановленной реплики. При отказе stop запроса прервать клиентское ожидание и явно сообщить, что состояние не подтверждено; 5 s timeout stop POST, клиентский watchdog 95 s (90 + cleanup grace), без автоматического paid retry. Остановка не гарантирует отмену тарификации. CSS tokens/стек прежние, новый вид использует существующий actions/button.
Хранение на VPS (согласовано владельцем, отложено до этапов 12–13): CBM использует общий постоянный каталог application-data/<project-id> вне worktree, найден через фактический CreateFile при экспорте; журнал JSONL читается с диска, не строится из SQLite. Общий файл доступен в разных Task. Локальный абсолютный путь и приватные данные не публиковать. В Config уже есть LESSON08_LOG_PATH и LESSON08_DB_PATH. При контейнеризации явно задать оба абсолютных пути внутри контейнера, например /persistent/logs/events.jsonl и /persistent/data/restaurant.sqlite3, bind mount в выделенный постоянный каталог VPS вне образа, с правами учётной записи сервиса и независимым защищённым runtime secret (Fernet). Конкретные host paths согласовать с действующим VPS Deploy. При приёмке проверить создание/запись/экспорт, сохранность БД и JSONL после остановки, обновления, пересоздания контейнера и перезапуска, документировать фактические пути, защиту и резервное копирование; показывать абсолютный путь только в локальной/операторской диагностике, не через общедоступный endpoint. Оптимизация объёма TD-06 отдельно, без новой инфраструктуры сейчас. Не включать личный ключ/локальные данные в демонстрационный образ.
Проверки: один полный Python discovery с окном >=1200 s (189 + 4 новых = 193 ожидается), целевые timeout/cancel/financial/write regression в составе suite. Из-за изменения UI оба builders и Node (33 сценария, +1 stop) выполнить заново. Реальный браузер, Polza, STT/TTS, качество модели и фактические расходы остаются ручной приёмкой владельца, не назначены TESTER. Не повторять прошлые недоступные browser attempts. A-05–A-11/TD-01–TD-06 OPEN. После PASS снова ручная приёмка с одним ограниченным запросом, не автоматически новый Task. Без merge, CI/GHCR/VPS.

Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, docs/CHAT.md, docs/LLM.md, docs/LOGGING.md; .bridge/tasks/task-42/task.md/result.md/test-results/attempt-01/checks.log. TESTER только исполняет подготовленные проверки, не исправляет код, тесты, Git и среду. Все внешние транспорты synthetic; никакого реального ключа, Polza (включая GET metadata/history), микрофона, TTS, GUI CBM или экземпляра владельца на 8768.

## 1. Git, run.json, среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor b8c55efbcdc0bb93d8611abd0cd1ac8299eb8216 HEAD
git diff --name-status b8c55efbcdc0bb93d8611abd0cd1ac8299eb8216 HEAD
git diff --name-status b8c55efbcdc0bb93d8611abd0cd1ac8299eb8216 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-42 requirements.txt backend/schema.py backend/database.py backend/booking_tools.py backend/restaurant_mcp.py backend/dialog_store.py backend/polza.py backend/settings.py backend/stt.py backend/tts.py backend/llm_probe.py
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0, дерево чистое, protected diff пуст. Изменения текущей задачи: backend/llm_stream.py, backend/dialog_agent.py, backend/main.py, app.js, index.html, tests/test_dialog_agent.py, tests/test_llm_probe.py, tests/settings_ui_fixture.js, tests/test_static_ui.py, документация и task-43/task.md/run.json. Накопленные изменения относительно main наследуют прежние задачи и отчёты. run.json schema_version=1, task/branch/worktree=43, launch/stop идентичны task-42 кроме идентификаторов, backend/__main__.py доступен, python -B -m backend, loopback 8768, ручная остановка только собственного процесса, без нового скрипта. Проверить строгий JSON, обязательные поля, отсутствие опасных команд, сохранность прежних run.json; не запускать GUI CBM.

Для единственного полного прогона использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Preflight для единственного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l43-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

## 2. Единственный полный Python gate

~~~powershell
& $py -B -m unittest discover -s tests -p 'test_*.py' -v
~~~

Предыдущий 189/189 занял 682.104 s; окно выполнения не менее 1200 s при доступной настройке инструмента. Не использовать runner 600 s и не дублировать suite. Ожидается 193 теста, exit 0, без failure/error/skip; фиксировать фактические числа и время. При незавершённом прогоне не считать PASS.
Особо выделить:
- test_task43_heartbeat_reasoning_not_first_answer: heartbeat и reasoning не считаются первым ответом, synthetic shortened timeout, LLM_FIRST_RESPONSE_TIMEOUT, один фактический LLM, неизрасходованный следующий fixture, поток закрыт, unknown cost не ноль, состояние ошибки сохранено, lock освобождён, нет записи.
- test_task43_shared_turn_deadline_after_first_argument: полезные аргументы пришли, затем ожидание; общий monotonic срок не продлевается, TURN_TIMEOUT, один вызов, поток закрыт, статус реального прогресса, сохранены неизвестная стоимость и история. Статически проверить единый scope 90 s и проверки перед каждым новым paid/MCP шагом, 30 s first response в llm_stream, отсутствие перезапуска таймера из-за heartbeat/reasoning/последующих чанков.
- test_task43_stop_matches_exact_active_turn_and_releases_lock: конкурентный HTTP stop на точные IDs, другой диалог/ID/foreign Origin не останавливают операцию, ровно один LLM, TURN_STOPPED, закрытие потока и освобождение lock, повторный stop ничего не делает, следующий явно отправленный запрос работает.
- test_task43_stop_after_verified_create_keeps_booking_and_cost: остановка после реального локального MCP commit, BOOKING_CREATED_REPLY_FAILED, запись и фактически полученная стоимость не теряются, не повторять операцию. Остальные существующие проверки отмены, commit/unknown write, idempotency, конкурентности, stream before completion, replay, secret no echo, schema v6, CalendarSlots, native tool protocol и финансовый учёт сохраняются.
- test_transport_failure_is_one_separate_unknown_attempt, test_second_step_transport_failure_stops_without_retry: первый и второй шаг probe без авто retry, pending/unknown и actual учтены, следующий fixture не потреблён. Не ослаблять STT/TTS транспортные регрессии: их прежние повторы сохраняются. Явные HTTP ошибки, length/invalid JSON и provider mismatch не повторяются.
- Static UI: нативная кнопка, скрыта в idle, доступна при генерации, отдельное elapsed значение, клиентский watchdog, stop не выдаёт ложного успешного результата, корректная сверка server state. Не изменять код для прохождения.
Если FAIL сохранить имя, ожидаемое/фактическое, traceback без секретов, exit, время; целевой повтор только для необходимой локализации. Не устанавливать зависимости и не повторять весь suite без причины.

## 3. UI synthetic regression (назначено, поскольку UI изменён)

В той же изолированной среде:
~~~powershell
& $py -B tests/build_settings_ui_fixture.py --output (Join-Path $testRoot 'fixture.html')
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output (Join-Path $testRoot 'fixture.json')
node tests/run_settings_ui_node.js (Join-Path $testRoot 'fixture.json')
~~~

Оба builder exit 0, 33/33 named UI scenarios. Новый stop exact generation: при held stream доступны elapsed и stop, два click дают один stop POST с точными IDs, нет новой paid генерации/TTS, после terminal контролы скрыты и снова доступен ввод, история/notice сообщают остановку. Прежние 32 сценария настроек, чата, расписания, записи, воспроизведения, pagehide, навигации и расходов сохраняются. DOM model не реальный браузер. Не устанавливать browser tooling, не повторять недоступные browser attempts. Реальные браузер/Polza/голос и качество модели — согласованная ручная приёмка владельца по ACCEPTANCE §§2–11, не назначенные тесты текущего задания. Не выдавать историческое NOT_EXECUTED за PASS. Не выполнять реальный провайдерский запрос.

## 4. Итог

ON_TRACK при PASS §1–3, подтверждении новых ограничений/остановки и сохранности прежних регрессий. Синтетика не подтверждает реальную поддержку Task-42, тарификацию или доставку cancellation провайдеру. При PASS следующая точка — ручная приёмка владельца, сначала один контролируемый запрос; не создавать новый task ради повторения проверок. Этап 11 открыт, A-05–A-11/TD-01–TD-06 OPEN; хранение VPS зафиксировано для этапов 12–13. No merge/CI/GHCR/VPS, счётчик прогресса только CBM.

TESTER сохраняет только разрешённые отчётные материалы в task-43, без ключей, личных данных, приватных путей или сырых пользовательских журналов. CBM публикует отчёт и FINAL. Не менять Git и приложение.
