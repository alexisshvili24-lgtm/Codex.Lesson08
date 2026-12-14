# Task-39 — этап 11: интеллектуальное ядро диалога

Task-38 / PR #38: подтверждённый итоговый SHA 9c367c1793dbed9cda76ee91482a388b9fe77066, FINISHED_OK / NOT_EVALUATED по Manager, TESTER result.md ON_TRACK. 7/7 static, 4/4 preview, 4/4 task4, оба builders, Node 32/32, live HTTP clear и остановка собственного процесса PASS; позднее 0 LISTENING не доказывает немедленное освобождение, прежний FAIL открыт. Реальный браузер NOT_EXECUTED (ERR_CONNECTION_REFUSED из IAB при работающем health оболочки). 174/174 runner/discovery task-37 — исторические PASS, не новые. Владелец в ручной приёмке выявил: «Бронируй»/«Согласен» не признавались подтверждением (лексический whitelist), группа 15 при отсутствии подходящих столиков получала вопрос о времени; Python задавал фиксированные вопросы и требовал дословного повторения ответа моделью. Владелец согласовал интеллектуальную переработку и отдельный технический долг по объёму журнала. Этап 11 не принят.

Task-39 / MANUAL_RESUME DELIVERY_ID ca390254-bd9d-409e-aa59-4654424ba27c, source 9c367c1793dbed9cda76ee91482a388b9fe77066, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. PROJECT_INITIALIZATION/REFRESH DELIVERY_ID 1317789a-75f1-4d99-a001-52d5f210c053 сохранил разрешение и ручную паузу WAIT_PR, активная попытка отсутствовала. Новая итерация того же этапа от отчётного HEAD, без merge. Согласовано: LLM интерпретирует намерения и даты, выбирает вопросы/инструменты, формулирует естественный ответ; Python — вычисления, типы, бизнес-ограничения, допуск конкретной операции; MCP — факты и исполнение. Реализация: auto один вызов без MCP, два с реальным MCP, semantic tool args → canonical args, точный immutable offer/ID/expiry/active + transactional WriteGrant, no lexical classifiers, ранняя capacity guard, маркер авторитетного факта + естественный разговорный текст, новый factory prompt с сохранением custom. Не меняются провайдер/модель, SDK, STT/TTS, UI, SQLite schema, журнал/учёт и run launch. Реальная комбинация auto + JSON + SSE и качество языка ещё не проверены; не считать синтетические тесты доказательством семантической надёжности. Остаточный риск неправильной интерпретации свободного текста в учебном приложении, проверка владельцем по ACCEPTANCE §7 обязательна. Оптимизация журнала TD-06 OPEN. TESTER запускает целевые новые/изменённые диалоговые тесты, полный runner/discovery (входы изменены), остальной UI gate и разрешённые браузерные проверки без платных вызовов; при PASS переход к повторной ручной приёмке, не к CI/GHCR/VPS. A-05–A-11/TD-01–TD-06 OPEN. Никаких merge до приёмки.

Читать закреплённые .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md, docs/CHAT.md, docs/LLM.md, docs/MCP.md, docs/LOGGING.md и предыдущие task-38/task.md/result.md. TESTER только выполняет подготовленные проверки, не исправляет приложение/тесты, не меняет Git, зависимости и рабочие данные. Никаких реальных ключей, устройств, платных вызовов, доступа к экземпляру владельца на 8768. Синтетические SSE transport fixtures не доказывают смысловое качество реального DeepSeek. Фактические результаты отдельно PASS/FAIL/NOT_EXECUTED; не выдавать предыдущие результаты за новый прогон.

## 1. Git, run.json и среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 9c367c1793dbed9cda76ee91482a388b9fe77066 HEAD
git diff --name-status 9c367c1793dbed9cda76ee91482a388b9fe77066 HEAD
git diff --name-status 9c367c1793dbed9cda76ee91482a388b9fe77066 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-38 requirements.txt app.js index.html styles.css backend/booking_tools.py backend/restaurant_mcp.py backend/llm_stream.py backend/llm_probe.py
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
~~~

HEAD=TASK_HEAD_SHA, ancestry exit 0. Защищённые пути и прежние задания/отчёты неизменны. Текущие изменения: backend/dialog_agent.py, dialog_store.py, schema.py, database.py; tests/test_dialog_agent.py; docs/TZ.md, PLAN.md, TECH_DEBT.md, ACCEPTANCE.md, CHAT.md, LLM.md, MCP.md; .bridge/project_memory.md; task-39/task.md/run.json. Накопленные изменения относительно main легитимно наследуют предыдущую цепочку; отдельно проверять текущий diff. run.json v1, task/branch/worktree=39, launch/stop идентичны task-38 кроме идентификаторов, backend/__main__.py доступен, GUI Manager не запускать. Точка входа python -B -m backend, loopback 8768, ручная остановка собственного процесса, без нового скрипта/команд. Проверить JSON и безопасность контракта.

Перед каждым режимом использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Пример для каждого отдельного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l39-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

## 2. Целевые автоматизированные проверки

В свежем разрешённом TEMP с preflight из §1:

~~~powershell
& $py -B tests/run_suite.py --case test_dialog_agent --timeout 600 --timings
~~~

Все тесты выбранного модуля PASS, exit 0. Не менять их в TESTER. Обратить внимание на:
- test_info_native_tool_mcp_streaming_cost_and_history: auto/none, native call ID и фактический SDK MCP, стоимость двух вызовов 0.00580246803 RUB, реальный stream с проверенным фактом и естественным суффиксом, не три запроса.
- test_clarification_and_resume_updated_prompt, test_reply_order_replays_real_tomorrow_single_content_frame, test_real_wednesday_partial_date_and_server_arithmetic, test_extraction_schema_and_calendar_business_rules, test_ambiguous_named_today_requests_clarification_without_proposal: одна логическая LLM попытка без MCP для вопроса, отсутствие принудительного schedule ради панели, известные поля сохраняются, канонические день/сдвиг и интервалы вычислены сервером, неоднозначность не угадывается, строгие поля и invalid JSON отвергаются.
- test_native_semantic_tool_normalizes_date_and_interval_once: weekday=2, start=20,duration=3, canonical offset=2/end=23; в assistant native tool args исходное семантическое состояние, в MCP результате вычисленные поля; всего два вызова, нет брони.
- test_schedule_and_oversize_group, test_single_call_question_and_oversize_without_day, test_incomplete_or_impossible_native_tool_rejected_before_mcp: для 15 гостей нет запроса времени/даты и нет MCP, один вызов; даже неправильная вопросительная фраза модели заменяется фактом capacity. Недопущенный/incomplete tool не выполняется; info без MCP отвергается. Явное расписание остаётся доступным.
- test_natural_confirmation_and_cancellation_use_native_semantics: «Бронируй», «Согласен» в синтетических native intent, после действительного предложения/ID — одна запись; свободная формулировка отмены, только текущая бронь, атомарный reset кроме имени; нет словарей/regex анализа пользовательских слов.
- test_offer_refusal_and_question_do_not_write и test_offer_mixed_change_requires_new_proposal: отказ, отсрочка, вопрос — ноль processed_operations; смешанное согласие с изменением — новый proposal ID и точный новый час, прежний не исполняется.
- test_wrong_confirmation_evidence_or_proposal_id_is_rejected, все booking tests: неверное/чужое/просроченное предложение и ID, подмена сохранённых аргументов, состояние/повтор, изменение доступности в транзакции, сохранённый результат при ошибке финальной модели. Ни один отказ не создаёт лишней записи.
- Все cancel tests: plain JSON action=cancel не является допуском; неверный ID/evidence/день/час, чужой диалог, несовпадение/неясность, отсутствие активной брони, запись результата и атомарный reset при final error. Негативные смысловые fixtures — проверка поведения оркестратора при таком ответе модели, не доказательство правильности классификации реальной моделью.
- test_reply_order_streams_late_field_and_rejects_changed_slots, test_wrong_facts_never_stream_or_persist_as_reply, test_asgi_partial_before_finish_and_concurrent_turn_blocked: marker + реальные фрагменты, отсутствие неверного фактического блока, финальные action/slots/stream обязательны, несовпадение завершает ошибкой; не обещать детерминированную проверку произвольного естественного текста.
- Replay, 401, missing key, invalid plan/tool, unknown cost, secret/Origin, pending restart, migrations v3/v4, factory prompt upgrade, TTS fresh/disabled/error/replay и journal clear — сохраняются. Сверить новые точные суммы с числом фактических попыток, не считать неизвестный расход нулём.

Если целевой gate FAIL, зафиксировать все выполненные случаи, конкретные test names, traceback без секретов, exit, время; не править исходники, не повторять тот же тест без причины. Если целевой gate PASS, полный регрессионный gate ввиду изменения центрального backend и fixtures.

## 3. Полный regression gate

Отдельные свежие разрешённые сессии/TEMP, preflight §1 для каждой:

~~~powershell
& $py -B tests/run_suite.py --timeout 600 --timings
& $py -B -m unittest discover -s tests -p 'test_*.py' -v
~~~

Оба набора полностью PASS, без skip/failure/error, exit 0; фактическое количество и timings сообщить. Никаких платных обращений. Если ограничение среды препятствует тесту, указать NOT_EXECUTED и конкретный этап; не выдавать исторические 174/174 за текущие.

## 4. UI и реальные локальные сценарии без платных вызовов

Backend и frontend API контракт сохранён, но центральный агент изменён. После PASS §2–3 оба builders и DOM-model в изолированном TEMP:

~~~powershell
& $py -B tests/build_settings_ui_fixture.py --output (Join-Path $testRoot 'fixture.html')
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output (Join-Path $testRoot 'fixture.json')
node tests/run_settings_ui_node.js (Join-Path $testRoot 'fixture.json')
~~~

32/32 Node, оба builders exit 0. DOM-model не является реальным браузером. Для реального браузера использовать штатный разрешённый изолированный инструмент, не управлять системным рабочим столом; только собственный локальный backend с синтетическими путями и отдельным доступным loopback портом (не 8768), health и идентичность ассетов; не запускать реальные STT/LLM/TTS. Проверить: загрузка и новый диалог; правая панель/Prompt/Settings; no-key текстовый turn с понятной ошибкой и без платного вызова; журнал/очистка confirm cancel без запроса, затем разрешённая очистка только своего synthetic journal, history/cost сохранены; доступные TD-01–TD-05 из ACCEPTANCE §4. Сценарии фактической передачи tool_calls и text stream подтверждаются ASGI fixtures §2, реальные платные сценарии владельца не выполнять. Если браузер изолирован от loopback, проверить допустимую альтернативу при наличии, без обходов; при невозможности NOT_EXECUTED, не повторять старые попытки вслепую. Остановить исключительно собственный процесс, факт отдельно, не считать исторический немедленный listener release FAIL исправленным. Уже подтверждённый independent HTTP clear task-38 не дублировать без причины.

## 5. Итог и критерий продвижения

ON_TRACK только по наблюдаемому продвижению; PASS функционального gate требует §2–3, отсутствие нарушений данных и авторизации, действующий run.json и корректный UI synthetic gate §4. Реальные Polza/голос/визуальные ограничения отмечать отдельно; не считать NOT_EXECUTED PASS. Семантическая надёжность свободной речи и реальная auto + JSON + SSE совместимость остаются OPEN до владельца по ACCEPTANCE §7, включая отрицания/условия/цитаты/изменения/ложные фактические утверждения, время, число вызовов и фактическую стоимость. Не выполнять реальные платные вызовы для доказательства. Если PASS, следующая контрольная точка — повторная ручная приёмка владельцем, не новые автоматические задания ради недоступного браузера. A-05–A-11/TD-01–TD-06 OPEN, этап 11 не закрыт, no merge/CI/GHCR/VPS.

TESTER сохраняет только разрешённые отчётные материалы в task-39, без секретов, исходного личного журнала, локальных данных/аудио/путей и лишних файлов. CBM публикует отчёт и FINAL. Не менять приложение или Git.
