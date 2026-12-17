# Task-45 — внедрение проверенных V5 + S1, этап 11
 
MANUAL_RESUME DELIVERY_ID 3feb4bad-5926-4b8c-8d05-c8a060c3622c. Источник Task-44 / PR #44, подтверждённый итоговый SHA a1214ce2c46e137d1bf23ca89ec96207b39ebf60, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Прежняя цепочка и отчёты наследуются без промежуточного merge. Предыдущий Task-44 целевой 7/7 PASS; исторический Task-43 193 tests (192 PASS, 1 исправленный в Task-44 FAIL), Node 33/33. Реальный провайдер и ручная приёмка ещё OPEN.
 
16.12.2026 владелец принял V5 + S1 для учебного проекта и прекратил дальнейшую оптимизацию промпта. MANUAL_RESUME DELIVERY_ID 3feb4bad-5926-4b8c-8d05-c8a060c3622c. Task-45 наследует Task-44 / PR #44, подтверждённый итоговый SHA a1214ce2c46e137d1bf23ca89ec96207b39ebf60, целевая main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473; прежний PR не сливать. Автоматический gate Task-44: 7/7 PASS, exit 0; полный discovery и отдельный Node не повторялись; runtime и остальные тесты сохранены по diff. PARTIAL_REPORT относится к неназначенным повторам и ручной приёмке, не к дополнительной ошибке. Проверены task-44 task.md/result.md/checks.log и три файла диагностики.
 
Реализация Task-45: неизменённый текст экспериментального V5 в backend/prompt_v5.txt, используется только первым LLM-запросом; старый FIRST_CONTRACT заменён, динамический snapshot и история остаются. Сохранён единственный редактируемый общий промпт и все его сохранённые значения: заводской DIALOG_PROMPT уже покрыт V5 и не дублируется в первом запросе, пользовательский текст сохраняется и добавляется перед обязательным V5. Во втором запросе прежний общий промпт и проверенный план/факт/[[FACTS]] без V5; короткая явная инструкция о приоритете финального JSON. Для совместимости с действующим формированием предложения добавлена отдельная краткая инструкция action=visit при намерении оформить бронь, action=availability при отдельном вопросе о доступности. Это отличие фактического запроса приложения от стендового V5 и требует реальной приёмки; текст V5 не редактирован.
 
S1: схема native respond и трёх read tools требует все 6 полей CalendarSlots (name, guests, date, start_hour, end_hour, duration_hours), nullable сохраняется. Формирование required и проверка наличия полей первого ответа используют одну модель CalendarSlots; отсутствие поля не превращается в null. Старые final JSON, canonical MCP/SQLite, create/cancel intent, ограничения, проверки разрешений, календарь и арифметика не меняются. Никаких новых словарей/regex семантики, скрытых запросов или fallback. Сохраняются model deepseek/deepseek-v4.1-flash, auto routing, reasoning по умолчанию, max_tokens=2048, stream=true, first required без response_format; final none + JSON mode; 30/90 секунд, stop, учёт расходов, журнал, UI, STT/TTS и данные. Диагностический стенд и сырые логи в приложение не переносить.
 
Подготовлены три новые проверки (точный V5/S1, отклонение отсутствующих полей до MCP с сохранением состояния, разделение custom prompt/фаз); имеющиеся успешные fixtures Task-42 дополнены явными null по изменённому контракту без ослабления ожидаемых бизнес-результатов. Один полный discovery TESTER (ожидается 196 тестов: 193 прежних +3 новых), окно >=1200 s, без отдельного повторного прогона неизменённых UI builders/Node. Реальное приложение, Polza, браузер и голос — ручная приёмка владельца по ACCEPTANCE; не объявлять их PASS. После успешного gate остановить автоматическую работу; этап 11 закрывается только после принятия сквозных сценариев владельцем. Дополнительные эксперименты reasoning/routing/компактизации необязательны, сейчас не проводить; не переносить обязательные функциональные и защитные FAIL в долг. TD-01–TD-06/A-05–A-11 OPEN; CI/GHCR/VPS не начинать. Тесты приложения ChatGPT не запускал.
 
Читать .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, .bridge/project_memory.md (последние актуальные разделы, исторический checkpoint отдельно), docs/TECH_DEBT.md, docs/LLM.md, docs/ACCEPTANCE.md, Task-44 task.md/result.md и checks.log. TESTER исполняет подготовленные проверки, не изменяет код/тесты/документы или Git. Только синтетические transport/key, изолированные данные. Без платного API, ключа владельца, запуска его экземпляра или новых зависимостей.
 
## 1. Git, границы изменений и run.json
 
~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor a1214ce2c46e137d1bf23ca89ec96207b39ebf60 HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git diff --name-status a1214ce2c46e137d1bf23ca89ec96207b39ebf60 HEAD
git diff --name-status a1214ce2c46e137d1bf23ca89ec96207b39ebf60 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-44 app.js index.html styles.css requirements.txt
git diff a1214ce2c46e137d1bf23ca89ec96207b39ebf60 HEAD -- backend/dialog_agent.py tests/test_dialog_agent.py
~~~
 
HEAD соответствует TASK_HEAD_SHA; обе ancestry exit 0, дерево чистое, protected diff пуст. Накопленные изменения относительно main включают всю предыдущую разрешённую цепочку, не считать их новыми правками Task-45. Точный перечень текущего diff от подтверждённого Task-44, без удалений:
- .bridge/project_memory.md
- .bridge/tasks/task-45/run.json
- .bridge/tasks/task-45/task.md
- backend/dialog_agent.py
- backend/prompt_v5.txt
- docs/ACCEPTANCE.md
- docs/LLM.md
- docs/PLAN.md
- docs/TECH_DEBT.md
- docs/TZ.md
- tests/fixtures/s1_tools.json
- tests/test_dialog_agent.py
 
Сверить сохранность всех предыдущих task.md/result.md/test-results/run.json, неизменность прочих backend, UI, зависимостей, MCP, схемы БД и правил. run.json строгий UTF-8 JSON schema_version=1, task/branch/worktree=45, launch/stop идентичны Task-44 кроме идентификаторов, backend/__main__.py доступен, python -B -m backend, loopback 8768, ручная остановка только собственного процесса, без нового скрипта. Проверить обязательные поля, отсутствие опасных команд, сохранность прежних run.json; не запускать GUI CBM.
 
## 2. Изолированная среда
 
Использовать согласованный Python 3.14.10 в существующем изолированном venv, свежую разрешённую PowerShell-сессию и один полный discovery. Не вычислять TEMP от TEMP, уже переназначенного предыдущим тестом. Если базовый путь недоступен или уже вложен, установить фактический разрешённый базовый путь вне worktree, не обходить ограничения. Сохранить исходные env до изменений; cleanup только своего временного каталога после завершения процессов.
 
~~~powershell
$worktree=(Resolve-Path '.').Path
$baseTemp=[System.IO.Path]::GetFullPath([System.IO.Path]::GetTempPath())
$testRoot=Join-Path $baseTemp ('l45-'+[guid]::NewGuid().ToString('N').Substring(0,10))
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
 
При конкретном отказе sandbox и только при доступном штатном разрешении по codex.md допустим минимальный запрос разрешения с повторным preflight. Не менять Windows/Defender, политики, proxy, firewall, права или настройки среды глобально; не обходить защиту. Не использовать системный Python, pip install, новый venv. При FAIL preflight не запускать suite в неверной среде. Не публиковать абсолютные пути, ключи, частные идентификаторы или содержимое личных журналов; безопасная диагностика: basename/функция/строка, код, имя теста, expected/actual, время, exit.
 
## 3. Один полный автоматический Python gate
 
~~~powershell
& $py -B -m unittest discover -s tests -v
~~~
 
Предусмотреть доступное окно выполнения не менее 1200 секунд (исторический discovery Task-43 716.963 s), не применять старый лимит runner 600 s. Ожидается 196 tests (193 прежних +3), exit 0, без failure/error/skip. Не повторять отдельный целевой модуль при успехе полного discovery. Отдельно в отчёте выделить:
 
- test_task45_exact_v5_and_s1_required_nullable_contract: SHA-256 текста V5 совпадает с исходным, декларации 4 tools совпадают с S1 fixture, nullable допускает явный null, отсутствие любого из шести полей отвергается первой валидацией, старый final parser и write schemas остаются.
- test_task45_missing_slots_rejected_before_mcp_and_state_preserved: отсутствующее поле respond и check_availability даёт типизированную ошибку, состояние прежнее, MCP/запись/повтор отсутствуют, стоимость всех попыток учтена.
- test_task45_custom_prompt_applies_to_both_phases_without_v5_final и test_info_native_tool_mcp_streaming_cost_and_history: custom сохраняется, V5 только first, default не дублируется, final JSON/факт/stream/ID без V5, параметры 2048/stream/required/none сохранены, нет новых routing/reasoning. Существующий тест редактирования и восстановления промпта после перезапуска проходит.
- test_task42_friday_context_and_native_only_protocol: прежние ожидаемые слоты/арифметика/порядок вызовов сохранены, положительные fixtures явно содержат null вместо прежнего пропуска; отрицательные fixtures не маскируют дефект. Проверить все прежние тесты календаря, ограничения вместимости, отказа, предложения, создания/отмены, отрицательных/изменённых/чужих/устаревших подтверждений, нарушения формата, length, таймаутов 30/90, stop, unknown/actual cost, журнала и секретов. Тесты применяют синтетический transport и реальный локальный MCP/SQLite; не доказывают смысловое понимание реальной модели.
- Проверить сохранность статического теста 10 fetch/один stop endpoint и всех остальных регрессий, отсутствие пропусков. Фактический count/exit/время; при FAIL имя и безопасный traceback, TESTER не исправляет.
 
## 4. Приёмка и границы
 
UI builders/Node отдельным запуском не назначены при доказанной неизменности UI и fixtures и подтверждённом историческом Node 33/33; в полном Python discovery остаются все существующие проверки, включая static. Реальный браузер, Polza, STT/TTS и фактическое исполнение диалога — ручная приёмка владельца по ACCEPTANCE §§2–12. Сохранить их как NOT_EXECUTED для TESTER, не как PASS; это согласованная граница этапа, а не причина запускать новые платные серии. Gate PASS только если §§1–3 подтверждены; ON_TRACK при выполнении целевого исправления и всех назначенных проверок, FAIL/NOT_EXECUTED с фактической причиной в противном случае. После PASS остановка автоматической работы для ручной приёмки; не merge и не закрывать этап 11 до принятия владельцем. CI/GHCR/VPS, необязательная оптимизация reasoning/routing/промпта и TD-06 не входят в task. TESTER сохраняет только разрешённые отчётные материалы в task-45; CBM публикует и подтверждает FINAL, без Git-операций TESTER.
