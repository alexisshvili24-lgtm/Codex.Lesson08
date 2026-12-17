# Task-41 — минимальная коррекция календарного контракта и завершение автоматического gate этапа 11

Task-40 / PR #40, подтверждённый итоговый SHA 9fb4890b03a14a309c067f7376576ea7a9c657ec, RUN_ID 5581b977-05ad-4815-928f-1accc95c8bc4. Отчёт result.md и checks.log: 185 Python tests, discovery 647.804 s, 184 PASS, 1 FAIL (test_real_wednesday_partial_date_and_server_arithmetic), exit 1. Целевой повтор 5.664 s подтвердил тот же FAIL: отсутствовала явная инструкция day_offset=null в первом system prompt, при этом предыдущие assertions о канонических слотах, ответе, отсутствии брони, одном запросе, расходах и журнале прошли. Runner --timeout 600 не завершился в срок (exit 1, на STT history test). Capacity и metadata regression прошли в discovery. Оба UI builders и Node 32/32 PASS. Реальный браузер NOT_EXECUTED: IAB и shell HTTP timeout; headless Chrome -2147483645 без DOM; Playwright/Puppeteer отсутствуют; собственный процесс остановлен. Реальный провайдер и голос не входили в разрешённую работу TESTER. Manager PARTIAL_REPORT (browser и provider/voice), NO_PROGRESS по отчёту TESTER; PROGRESS_STOP, DELIVERY_ID 09e6e2ef-f2ce-4a94-b123-0d15df25fe13. Не засчитывать прошлый результат как новый PASS.

15.12.2026 владелец согласовал минимальную коррекцию и сокращение дублирующих проверок. PROGRESS_RESUME DELIVERY_ID b4c4c4c0-8153-4457-aed2-16e3694fd2d3. Task-41 наследует подтверждённый отчётный SHA 9fb4890b03a14a309c067f7376576ea7a9c657ec, target main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473; без промежуточного merge. Единственная функциональная правка — явная инструкция первому LLM: именованный день → weekday=0..6, day_offset=null; явно относительный → day_offset=0..7, weekday=null; производные поля вычисляет сервер. Не изменять тест, который выявил пропуск, и не добавлять смысловой анализ пользовательских слов в Python. Сохранить результат Task-40, все функции, модели, SDK, UI, БД, безопасность, историю, журнал и учёт расходов. Не добавлять новых функций до приёмки. Один полный unittest discovery вместо runner+discovery (185 тестов, время предыдущего запуска 647.804 s, не применять лимит runner 600 s; предусмотреть доступное окно выполнения до 1200 s без изменения runner). Не повторять отдельный целевой тест, уже входящий в discovery, если всё успешно. Повтор UI builders/Node не нужен: соответствующие файлы не меняются, подтверждённые результаты Task-40 наследуются как исторические. Реальный браузер, Polza и голосовые сценарии перенесены в ручную приёмку владельца, а не исключены из требований продукта. Не назначать эти проверки TESTER как обязательные в Task-41, не объявлять их PASS или изменять старые отчёты. TD-01–TD-06 и A-05–A-11 OPEN; TD-06 отдельно, без оптимизации сейчас. Полный gate Task-41: Git/ancestry/run.json/изоляция/зависимости PASS, один полный discovery без FAIL/ERROR/SKIP, включая исправленный календарный тест и все ранее согласованные регрессии. Только фактический результат TESTER определяет прогресс. После успешного gate остановка автоматической разработки и ручная приёмка владельцем по docs/ACCEPTANCE.md; не закрывать этап 11 и не merge до принятия. Не начинать CI/GHCR/VPS.

Читать закреплённые .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/ACCEPTANCE.md; предыдущие .bridge/tasks/task-40/task.md, result.md и test-results/attempt-01/checks.log. TESTER выполняет готовые проверки, не исправляет исходники, тесты, Git или среду. Только синтетические транспорты, никакого реального ключа, Polza, микрофона, TTS, GUI CBM или экземпляра владельца на 8768. Не изменять правила и предыдущие отчёты.

## 1. Git, run.json и среда

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 9fb4890b03a14a309c067f7376576ea7a9c657ec HEAD
git diff --name-status 9fb4890b03a14a309c067f7376576ea7a9c657ec HEAD
git diff 9fb4890b03a14a309c067f7376576ea7a9c657ec HEAD -- backend/dialog_agent.py
git diff --name-status 9fb4890b03a14a309c067f7376576ea7a9c657ec HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-40 requirements.txt tests app.js index.html styles.css backend/settings.py backend/booking_tools.py backend/restaurant_mcp.py backend/schema.py backend/database.py backend/llm_stream.py backend/llm_probe.py backend/stt.py backend/tts.py backend/main.py
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0, дерево чистое, protected diff пуст. Изменения текущего задания: одна строка в backend/dialog_agent.py, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, docs/ACCEPTANCE.md, .bridge/project_memory.md и новые task-41/task.md/run.json. Накопленные изменения относительно main наследуют прежние задания и отчёты. run.json schema_version=1, task/branch/worktree=41, launch/stop идентичны task-40 кроме идентификаторов, backend/__main__.py доступен, python -B -m backend, loopback 8768, ручная остановка только собственного процесса, без нового скрипта. Проверить строгий JSON, обязательные поля, отсутствие опасных команд, сохранность прежних run.json; не запускать GUI CBM.

Для единственного полного прогона использовать согласованный Python 3.14.10 из D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe. Запускать в свежей разрешённой PowerShell-сессии; не вычислять новый TEMP от TEMP, уже переназначенного предыдущим тестом. Выбрать существующий разрешённый базовый TEMP (не worktree), сохранить его до любых изменений env. Если фактический базовый путь уже содержит вложенные тестовые корни либо не доступен для записи, не наращивать вложенность; установить фактический разрешённый базовый путь по среде, не обходить ограничений. Проверять preflight в том же контексте, где будут запущены тесты. Preflight для единственного процесса:

~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l41-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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

В той же подготовленной изолированной среде выполнить один раз:

~~~powershell
& $py -B -m unittest discover -s tests -p 'test_*.py' -v
~~~

Обеспечить достаточное время процесса (предыдущий discovery 647.804 s; при наличии настройки времени вызова инструмента выбрать окно не менее 1200 s). Не использовать runner с 600s, не менять его и не запускать второй полный suite. При ограничении среды, мешающем завершению, зафиксировать последний подтверждённый шаг и причину, не считать неполный прогон PASS. Ожидается 185/185, exit 0, без failure/error/skip. Фактическое число, длительность и exit фиксировать в отчёте. Особо выделить:
- test_real_wednesday_partial_date_and_server_arithmetic: прежняя проверка day_offset=null теперь должна пройти вместе с каноническими слотами, ответом, отсутствием записи, одним LLM-вызовом, точным учётом и журналом. Не изменять assertion, не запускать отдельно, если полный прогон успешен.
- test_extraction_schema_and_calendar_business_rules, test_ambiguous_named_today_requests_clarification_without_proposal, test_native_semantic_tool_normalizes_date_and_interval_once: проверка относительных/именованных дат, серверной арифметики, интервалов и неопределённости.
- test_task40_real_oversize_other_single_turn, test_task40_other_preserves_slots_after_greeting_and_day, test_single_call_question_and_oversize_without_day, test_incomplete_or_impossible_native_tool_rejected_before_mcp: регрессии 15 гостей, слоты сохранены, нет лишних LLM/MCP/брони, не скрывать ошибку.
- test_automatic_metadata_refresh_and_key_replacement, test_task40_metadata_failure_does_not_fail_paid_reply и все LLM/STT/TTS/settings тесты: точный локальный расход, актуализация metadata, stale, ошибки, разделение key/provider расходов, отсутствие двойных начислений. Все внешние вызовы synthetic.
- Остальные существующие проверки, включая истинный MCP tool call, write authorization, immutable proposal, отмену, конфликт/повтор, неизвестный итог, поток, prompt/history, secret no echo, SQLite миграции, static UI, очистку журнала и аудиожизненный цикл. Ничего не исключать из Python suite.

Если FAIL, сохранить конкретное имя, ожидаемое/фактическое, traceback без секретов, exit, время; целевой повтор только для необходимой локализации, а не для формального зелёного отчёта. Не менять приложение/тесты. Не устанавливать зависимости.

## 3. Границы проверки интерфейса и реальной интеграции

В текущем diff интерфейс и DOM fixture неизменны; подтвердить по Git. Оба builders и Node 32/32 были успешно выполнены в Task-40 (исторический результат, не новый запуск). Повтор этих проверок в этом задании не назначен. По согласованному владельцем решению фактические браузерные сценарии и реальные Polza/STT/TTS перенесены в ручную приёмку владельца. Отметить актуально известные ограничения доступности браузера без повторной серии запусков, новых установок или обходов изоляции; в Task-41 не запускать реальный браузер и провайдер. Это граница текущего задания, а не невыполнение назначенного теста. Предыдущие NOT_EXECUTED не изменять и не выдавать за PASS; сохранить открытые критерии приёмки в docs/ACCEPTANCE.md §§2–9 (реальный браузер, отображение чата/настроек/расписания, отсутствие session controls, доступность, TD-01–TD-05, реальный текст и голос). Фактические проверки владельца остаются обязательными до окончательного принятия. Не добавлять отложенные ручные сценарии в перечень обязательных тестов данной автоматизированной попытки.

## 4. Итог

ON_TRACK только если фактические результаты §1–2 подтверждают выполнение минимальной коррекции и полного gate, в частности ранее упавший тест PASS; если обязательный тест не пройден или неполон — отразить факты, оценить продвижение независимо. Не считать перенос работы или прошлые PASS новым подтверждением. При PASS следующая контрольная точка — ручная приёмка владельца по docs/ACCEPTANCE.md, не автоматическое следующее задание. Этап 11 открыт, A-05–A-11 и TD-01–TD-06 OPEN, no merge/CI/GHCR/VPS. Счётчик прогресса ведёт только CBM.

TESTER сохраняет только разрешённые отчётные материалы в task-41, без секретов, личных данных, приватных путей или сырых журналов. CBM публикует отчёт и FINAL. Не менять Git и приложение.
