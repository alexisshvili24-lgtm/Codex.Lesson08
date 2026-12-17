# Task-40 — исправление ручной приёмки интеллектуального агента и расходов

Task-39 / PR #39, подтверждённый итоговый SHA 82792e0bb16a991d1037a66c287b4d9ca768f2fa, FINISHED_OK / NOT_EVALUATED / PUSHED. TESTER: 51/51 dialog, 181/181 полный runner и 181/181 discovery, оба builders, Node 32/32, проверки ancestry/run.json/pins PASS. Реальный браузер NOT_EXECUTED: IAB loopback ERR_CONNECTION_TIMED_OUT, headless Chrome DevTools endpoint недоступен из изолированной оболочки. Manager PARTIAL_REPORT (один неисполненный browser matrix), не ошибка приложения и не подтверждение UI. Реальная Polza и голос не проверялись TESTER. Владелец 15.12.2026 отклонил ручную приёмку: два LLM_FACT_MISMATCH для 15 гостей (в том числе новая беседа сразу со всеми параметрами); модель корректно вернула guests=15, weekday=3 и action=other, а сервер заменил slots предыдущим состоянием и потребовал неуместный [[FACTS]]. В другой реплике «четверг» модель вызвала get_restaurant_info вместо простого уточнения. По присланному обезличенно проанализированному журналу: 5 реальных LLM-вызовов на 4 реплики, 0.30918729 RUB, prompt_tokens 3413/3391/3458/2705/3544; 2 ошибки на серверном render_reply, ни одной новой брони. Журнал 10 610 938 байт против 8 182 470 ранее; прежние записи сохранены. Исходный журнал, значения ключей, внутренние ID и сырые ответы провайдера в Git не переносить. Отдельно пользователь обнаружил отсутствие накопленного расхода по ключу при локальной сумме 0.31 RUB; settings ранее обновляла key_usage_rub только явным POST check. Замечание по показу ключа владелец снял.

Task-40 / MANUAL_RESUME DELIVERY_ID fc3a128c-91fe-42ca-9ab3-a8e690896b75. Источник 82792e0bb16a991d1037a66c287b4d9ca768f2fa, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473; продолжение этапа 11 без промежуточного merge. Владелец согласовал 15.12.2026: устранить потерю слотов и ошибку фактического маркера, ненужные read MCP, сократить служебные инструкции/схемы, убрать верхнюю строку с кнопками начала/завершения голосового сеанса, автоматически обновлять расход ключа Polza. TD-06 отдельно, без изменения глубины журнала и схемы SQLite. 
Реализация: LLM по-прежнему определяет смысл, никаких словарей/regex анализа пользовательских реплик. Other сохраняет извлечённые параметры вместо принудительного восстановления старых; для visit/availability/other >10 детерминированная capacity guard без MCP и второго вызова, даже если модель выбрала недопустимый read tool; это штатный ответ, а не техническая ошибка. Для прямого JSON серверный факт жёсткого ограничения не зависит от [[FACTS]], одиночный старый маркер в начале обычной реплики удаляется; для настоящего MCP авторитетный фактический блок и проверка потока/слотов остаются строгими. Нельзя признать произвольный текст доказанным фактом. Инструкции модели явно различают продолжение заполнения слотов и явный запрос info/schedule; сокращены повторяющиеся правила, JSON Schema без presentation-only title/description/default, компактный JSON, финальный запрос содержит только проверенный план/факт и реальную assistant/tool пару, декларацию уже вызванного инструмента (choice=none), пользовательский промпт не перезаписывается. Настоящие native tool_calls и реальные 1/2 логических запроса сохранены; семантика выбора инструментов и экономия токенов на реальном провайдере требуют повторной ручной проверки, не гарантируются тестовой заглушкой.
Финансы: GET settings и PUT key автоматически читают metadata GET Polza /api/v1/key для сохранённого доступного ключа, без генераций. После завершённых фактических попыток LLM/STT/TTS (успешных и ошибочных, включая транспортный retry) обновляется provider usage отдельным bounded metadata read после durable settlement, для LLM локальный cost event перед этим запросом; probe получает key_usage отдельным событием. Синхронный адаптер metadata выполняется в worker thread после модельной попытки. Дополнительный GET может увеличить задержку; не повторять metadata автоматически при ошибке. Сумма provider usage не суммируется с локальными, не создаёт вторую usage_events запись, каждый запрос журналируется с отдельным call_id; ранее согласованный HTTPS endpoint, TLS, no redirect, timeout 8s и numeric validation сохранены. Тариф самого metadata метода повторно не подтверждён; прежний cost_status unknown в provider audit сохранён, не считать бесплатным без данных. При ProviderError/SecretUnavailable сохраняется последняя успешная сумма/дата с признаком stale; при замене/удалении старый снимок очищен и старое завершение не может записать сумму другого ключа. Перезапуск считает сохранённый снимок историческим до обновления. При неизвестном результате прерванной попытки обновить при следующем открытии настроек. Ошибка обязательного журнала/БД остаётся реальной ошибкой, не маскируется. UI показывает сумму и дату/неактуальность; явная «Проверить подключение» сохраняется. Старый ключ не раскрывается. Голос: микрофон и отправка доступны непосредственно в диалоге, отдельные кнопки/состояние session удалены; внутренний epoch, releaseCapture/releaseSpeech, защита от stale результатов, stop/play, блокировка дублей, pagehide/навигация сохранены. 
Gate: новые regression fixtures из фактической формы LLM ответа + полный Python и UI regression; TESTER только synthetic metadata/LLM/STT/TTS, не реальные платные обращения и не запуск GUI CBM. A-05–A-11/TD-01–TD-06 OPEN. После успешных программных тестов повторная ручная приёмка, не автоматическое слияние, не CI/GHCR/VPS.

Читать закреплённые .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, docs/CHAT.md, docs/LLM.md, docs/MCP.md, docs/SETTINGS.md, docs/LOGGING.md, task-39/task.md/result.md. TESTER только выполняет подготовленные проверки, не исправляет код, тесты, Git или среду. Никаких реальных ключей/Polza/микрофона/озвучивания, даже metadata на реальном провайдере: все транспорты, включая GET key, synthetic. Не трогать экземпляр владельца на 8768. Отдельно фиксировать PASS/FAIL/NOT_EXECUTED, не засчитывать прошлые результаты как текущие.

## 1. Git, run.json, среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 82792e0bb16a991d1037a66c287b4d9ca768f2fa HEAD
git diff --name-status 82792e0bb16a991d1037a66c287b4d9ca768f2fa HEAD
git diff --name-status 82792e0bb16a991d1037a66c287b4d9ca768f2fa HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-39 requirements.txt backend/booking_tools.py backend/restaurant_mcp.py backend/schema.py backend/database.py backend/polza.py
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0. Worktree clean до запуска; protected diff пуст. Отличать текущие изменения task-40 от накопленной истории base main. Не менять Git. run.json schema_version=1, task/branch/worktree=40, launch/stop идентичны task-39 кроме идентификаторов, backend/__main__.py доступен, python -B -m backend, loopback 8768, ручная остановка только собственного процесса. GUI Manager не запускать. Проверить JSON, соответствие и безопасность декларативного запуска, сохранность исторического run.json.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l40-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

## 2. Обязательные автоматизированные regression gates

В свежем изолированном TEMP preflight §1 для каждого режима:
~~~powershell
& $py -B tests/run_suite.py --timeout 600 --timings
& $py -B -m unittest discover -s tests -p 'test_*.py' -v
~~~

Оба режима: все тесты PASS, exit 0, без skip/error/failure; сообщить фактическое количество, время и результаты. Не повторять весь suite без причины. Если runner достиг своего максимального 600s, сохранить вывод, конкретный последний тест, подтвердить/локализовать через независимый discovery или целевой case (только когда нужна диагностика); не считать timeout PASS. Если FAIL, TESTER не исправляет код/тесты, сохраняет traceback без секретов, имя, exit. 
В частности проверить и выделить в отчёте:
- test_task40_real_oversize_other_single_turn и test_task40_other_preserves_slots_after_greeting_and_day: форма actual LLM JSON action=other/guests=15/weekday=3, в первом случае duration_hours=5, в другом история приветствия/четверга. Сохранённые извлечённые slots, canonical offset, корректное сообщение об ограничении, нет LLM_FACT_MISMATCH, нет read/write MCP, одна логическая попытка на реплику, нет proposal/reservation. Старый [[FACTS]] в обычном вопросе не показывается. Синтетическая реплика «четверг» вызывает только JSON, не info. Это проверка orchestration, не реальной модели.
- test_single_call_question_and_oversize_without_day, test_schedule_and_oversize_group, test_incomplete_or_impossible_native_tool_rejected_before_mcp: невозможный tool при >10 приводит к штатному capacity сообщению, без второй попытки; incomplete tool и неподтверждённый info сохраняют типизированную ошибку, реальный запрос расписания работает.
- test_info_native_tool_mcp_streaming_cost_and_history: auto/none, native ID и реальный SDK MCP, финальный payload содержит одну декларацию, schema не содержит presentation-only title, финальный system короче, точная стоимость 0.00580246803 RUB в синтетике, 2 фактические модельные попытки, 3 metadata вызова (save + 2). test_wrong_facts_never_stream_or_persist_as_reply, final mismatch, cancellation/confirmation/state/expiry, no lexical classifier, concurrent, write unknown, fail closed, real partial stream и no replay: существующая защита не ослаблена для фактического MCP, маркер скрыт. Проверить остальные прежние диалоговые сценарии.
- test_automatic_metadata_refresh_and_key_replacement, test_provider_errors_not_retried_and_no_stale_success, test_key_check_exact_usage_and_redacted_provider_metadata: metadata на save и GET, exact usage отдельно от local totals, при отказе сохраняется прежняя сумма и дата, stale=true; invalid/expired/unavailable/no key — нет ложного успеха; новый key_id не получает прежнюю сумму, старое completion не обновляет новый key. Только numeric allowlist, secret no echo, fixed URL/TLS/no redirect, timeout, no new usage_events metadata, одно обращение на trigger.
- test_task40_metadata_failure_does_not_fail_paid_reply: отказ metadata после paid LLM не теряет текст/расход и не запускает повтор модели; следующий GET settings может восстановить актуальность. test_real_mcp_streaming_json_and_exact_costs: probe передаёт отдельный key_usage после cost, 2 metadata updates; не добавляет модельную попытку. STT test_success_exact_cost_and_restart_duplicate и TTS test_three_models_exact_request_and_cost: после каждой завершённой фактической попытки metadata обновляется, повторы/ошибки/unknown учитываются отдельно, duplicate не вызывает повторную генерацию. Off/отсутствие ключа/непрошенный audio — без модельного вызова. Тестовые транспорты обязаны перехватывать все внешние обращения; никаких реальных API.
- SettingsService сохраняет cache только для активного ключа, без SQL transaction во время сетевого чтения; usage_events и точный Decimal не изменены. Проверить миграции SQLite v6 и отсутствие новых изменений схемы.
- Static UI: отсутствуют start-session/end-session/session-state, сохраняются mic/send/speech-play/speech-stop, pagehide/навигация освобождают ресурсы, без новых зависимостей.

## 3. UI synthetic и реальный браузер

После PASS §2 выполнить оба fixture builder и Node в отдельном свежем TEMP:
~~~powershell
& $py -B tests/build_settings_ui_fixture.py --output (Join-Path $testRoot 'fixture.html')
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output (Join-Path $testRoot 'fixture.json')
node tests/run_settings_ui_node.js (Join-Path $testRoot 'fixture.json')
~~~

32/32 named UI scenarios, оба builders exit 0. DOM-model не является реальным браузером. В fixture проверить отсутствие session controls и непосредственное нажатие mic; release capture на pagehide/навигации; late STT/permission/audio не попадают в иной диалог, draft и cost сохранены, TTS stop/play, нет автоотправки/автоповтора; настройки автоматически отображают metadata при save/open (нет лишнего ручного POST), отдельный probe key_usage event обновляет сумму, не сбрасывая draft или локальный расход; при отказе отображается прежнее значение со stale, при смене другое значение; старая история не удаляется. 
Для реального браузера оценить доступность штатного разрешённого инструмента (IAB, уже доступные Playwright/другая разрешённая изолированная автоматизация). Если доступен, открыть offline fixture или собственный синтетический backend (отдельный loopback порт, не 8768, отдельные временные данные, health и идентичность ассетов; реальный ключ не вводить), проверить визуально отсутствие верхней полосы session, кнопки/доступность/фокус, настройки, no-key error, диалог/расписание/журнал и TD-01–TD-05 по ACCEPTANCE. Автоматический fixture не подтверждает настоящие Polza/STT/TTS. Если loopback/DevTools недоступны, использовать допустимую альтернативу при наличии, без системного ввода, обходов изоляции или установки новых пакетов. Зафиксировать конкретные текущие причины NOT_EXECUTED, не повторять без причины уже подтверждённые HTTP clear task-38 и старые browser попытки. Остановить только собственный процесс; прежний немедленный listener release FAIL не считать исправленным без наблюдения.

## 4. Итог

ON_TRACK только по фактическому продвижению: функциональный gate требует PASS §2, §3 synthetic, точные данные и отсутствие нарушений безопасности. Реальный DeepSeek не запускать. Смысловую ошибку реального провайдера, реальную экономию токенов, задержку metadata и фактическую доступность браузера должен проверить владелец по ACCEPTANCE §7–8; A-05–A-11/TD-01–TD-06 OPEN. Не считать PARTIAL_REPORT или NOT_EXECUTED PASS. После PASS программных gates следующая точка — ручная приёмка, не новый автоматический task ради недоступного браузера. No merge, CI/GHCR/VPS.

TESTER сохраняет только разрешённые отчётные материалы в task-40, не публикует реальные секреты, личные логи, локальные данные, аудио или приватные идентификаторы. CBM публикует результат и FINAL. Не менять Git и приложение.
