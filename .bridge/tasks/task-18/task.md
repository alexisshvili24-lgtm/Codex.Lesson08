# task-18 — диагностика ошибок ключа и завершение regression gate этапа 5

DELIVERY_ID=1c4e042f-de60-40b9-a098-d8d9115a4b27 (NORMAL_RESULT).
Проект project-05578ecb1c17. Ветка bridge/task-18, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Источник подтверждённый CBM report head task-17 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c (PR #17).
Читать из закреплённой ревизии .bridge/project_context.json, docs/TZ.md (§8.2, §12), docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-4/task.md (C5), task-17/task.md, result.md и все 13 файлов attempt-01.

Task-17 / PR #17: RUN abee244a-676f-43ae-8c67-0a1d3c7dfa74, FINISHED_WITH_FAILURE / ON_TRACK / PUSHED. Авторский HEAD 7510718e41da91930ac337e60b2f1f2f5f6b6add; подтверждённый итоговый SHA 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c. Отчёт и 13 файлов attempt-01 опубликованы отдельным report-only коммитом. Test-runtime Python 3.14.10, SQLite 3.50.4, pins, imports, pip check, runner probe PASS; новых установок нет. 16/16 target dialogue (68.814s), 7/7 static, 12/12 Node v24.22.3 DOM-model; live HTTP и собственный restart PASS, включая хранение диалога/промпта, no-key/no-paid, assets SHA/no-store, private API, Origin/Host. Full runner 115/116 (169.918s), discovery 115/116 (170.920s), одна и та же ошибка Task4Contract.test_demo_error_action, остальные 115 PASS. Старый статический assertion ожидает буквальную фразу «Проверьте подключение и API-ключ» в app.js. Новая реализация удаляла демонстрационное состояние, но живые KEY_MISSING/LLM_INVALID_KEY показывали код и причину без указания нужного действия; в истории отображался только код. Task-4 C5 был про макет. ТЗ §8.2 и §12 требуют фактической причины и уместного действия, не универсального совета и не безусловного повторения платной отправки. С ON_TRACK согласны, но полный regression gate не пройден. Реальный браузер NOT_EXECUTED: актуальный запрет file:// у IAB и обхода этого ограничения; DOM-model не является браузером. Реальный Polza для task-17 NOT_EXECUTED по заданию; probe task-16 ранее подтверждён вручную. Этап 5 не принят.

Task-18 — ограниченное исправление диагностики ошибки текстового диалога, NORMAL_RESULT DELIVERY_ID 1c4e042f-de60-40b9-a098-d8d9115a4b27. Ветка от подтверждённого отчётного head task-17 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Не возвращать макет. Один форматтер turnErrorText для фактического KEY_MISSING/LLM_INVALID_KEY в текущем потоке, HTTP-ошибке и восстановленной истории: «Ошибка LLM», код, конкретная причина, рекомендация проверить подключение и API-ключ в Настройках. Для других ошибок не выдавать ошибочный диагноз ключа; для LLM_/MCP_ сохранять название этапа и код, без автоматического paid replay. Сохранены textContent, история, расход и разблокировка UI. Прежний статический тест C5 переведён на актуальный контракт, не удалён; остальные три проверки task-4 неизменны. Добавлены два исполняемых DOM-сценария по реальным error event и один Python-сценарий явного 401 с оборванным телом в настоящем ASGI turn (synthetic transport): ровно одна попытка, unknown cost, сохранённый код и реплика, без ложного ответа и повтора. Ожидается 17/17 dialog target, 4/4 Task4, 117/117 full/discovery, 14/14 Node. Backend, схема, зависимости, правила, ТЗ, долг и прежние отчёты не меняются. Тесты выполняет только TESTER. После чистого regression gate — ручная проверка владельцем обычных текстовых реплик, истории/промпта/стоимости и UI; не повторять оплаченный probe без необходимости и согласия. Этап 6 не начинать, PR 15–17 отдельно не сливать. TD-01–TD-05 открыты.

TESTER выполняет готовые проверки, не исправляет исходники/тесты, не меняет правила/ТЗ/план/память/историю/Git/постоянную среду. Никаких реальных ключей, внешних запросов Polza, установки зависимостей. Только injected synthetic transport и временные данные. Не повторять платный probe; задача не расширяет этап.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-18/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l18-"+[guid]::NewGuid())))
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





## 1. Автоматические Python проверки

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_task4_contract --timeout 60
& $py -B tests/run_suite.py --case test_dialog_agent.DialogTests.test_invalid_key_real_turn_does_not_retry_and_keeps_history --timeout 60
& $py -B tests/run_suite.py --case test_static_ui --timeout 60
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```
Ожидается 4/4 Task4 (включая обновлённый C5; статическая проверка не заменяет runtime), 1/1 новый ASGI case, 7/7 static, 117/117 full и discovery (116 прежних с заменой устаревшего ожидания + 1 новая проверка). Набор test_dialog_agent (17 cases) полностью входит в оба полных прогона; отдельно повторять все 17 без необходимости не нужно. Discovery — deadline 300 секунд своего процесса. Сохранить exit code, числа и полные stdout/stderr. Не выдавать ожидаемое за фактическое; без skip/failure/error/ResourceWarning. Новый сценарий проверяет явный HTTP 401 с оборванным телом на реальном ASGI dialogue turn через fake provider: терминальный LLM_INVALID_KEY, сообщение Polza отклонила API-ключ, одна попытка, один cost event и unknown cost, сохранённый user_text/error_code, нет ответа или создания брони, replay того же turn_id отклоняется без новой оплаты. Прежний KEY_MISSING — без model request. Другие функциональные Python тесты сохранены.

## 2. UI: исполняемая регрессия

```powershell
$fixtureHtml=Join-Path $testRoot "settings-ui.html"
$fixtureTree=Join-Path $testRoot "settings-ui-dom.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```
14/14 ожидаемых PASS: прежние 12 (settings/probe, chat/prompt, реальный stream contract на synthetic DOM, история, общая стоимость, UI error без повтора) и два новых.
- KEY_MISSING: явная реплика принята и сохранена, стоимость 0, вывод «Ошибка LLM», KEY_MISSING, «API-ключ не настроен.», совет проверить подключение и ключ в Настройках в notice и history. После перехода в настройки и возвращения к диалогу тот же текст остаётся. Ни повтора платной отправки, ни автоматической проверки подключения. Поле очищено по accepted, вновь доступно, отправка пустого поля disabled.
- LLM_INVALID_KEY: explicit synthetic error, стоимость неполная (unknown), «Ошибка LLM», LLM_INVALID_KEY, «Polza отклонила API-ключ.», та же рекомендация в notice и history; навигация доступна, нет автоматического повтора/проверки подключения.
- LLM_FORMAT из прежнего сценария: код и причина, нет ложного совета про ключ; другие ошибки не выдавать за credential failure. Все сообщения выводятся текстом, не HTML. Никаких демонстрационных переключателей или фиктивного успеха.

Отрицательный контроль нового runtime сценария на неизменном app.js из подтверждённого task-17 (read-only извлечение из Git во временный каталог, не изменять checkout):
```powershell
$oldJs=Join-Path $testRoot "task17-app.js"
& $py -B -c "import subprocess,sys; from pathlib import Path; Path(sys.argv[1]).write_bytes(subprocess.check_output(['git','show','27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c:app.js']))" $oldJs
node tests/run_settings_ui_node.js $fixtureTree $oldJs
```
Ожидается exit 1 по причине отсутствия в живом KEY_MISSING сообщения «Ошибка LLM»/подсказки о ключе, после прежних 12 PASS. Иной сбой не считается доказательством исправления. Для исправленного app.js — только exit 0. Если read-only Git object недоступен, зафиксировать NOT_EXECUTED контроля, не изменять Git. Node DOM model не реальный браузер.

## 3. Live HTTP и браузер

Backend, схема, запуск и зависимости неизменны относительно task-17. Успешный live HTTP/restart task-17 остаётся прежним PASS, не считать новым. В текущей задаче проверить минимум живую отдачу изменённого app.js и остальных статических ресурсов (200/no-store, SHA-256 соответствует checkout), health stage 5, no-key settings, list/create/get dialog, prompt, schedule и отсутствие публичных MCP/DB/резерваций. Собственный изолированный сервер & $py -B -m backend --port 8768 (при занятости — другой свободный loopback), временная база/лог и тот же $py. Без реального key/Polza. Не отправлять валидные реплики на реальный provider transport. Положительные и 401 сценарии — только синтетический fixture или injected app.
При наличии разрешённого настоящего браузера проверить тот же offline fixture 14/14 DOM marker, отображение текущей ошибки и сохранённой истории, переход к Настройкам/возврат, отсутствие ложных советов для LLM_FORMAT, сохранение фокуса/доступности, 1440 и 320 CSS px, длинный текст ошибки. Если текущая политика запрещает file:// или иной способ, не обходить; выбирать только разрешённый альтернативный сценарий, не пытаться добиться того же результата через запрещённый обход. Оценить доступность штатного локального браузерного сценария на живом приложении при текущих разрешениях, отдельно от offline fixture; никаких внешних запросов и системного управления мышью/клавиатурой без разрешения. Если нет допустимого способа — конкретный NOT_EXECUTED; прежние 12 DOM-model не браузер, TD-01–TD-05 остаются открыты. Остановить только свои процессы и очистить лишь собственный временный каталог.

## 4. Git / run.json
```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c HEAD
git merge-base --is-ancestor dbf32ef977493a74c444c6f914c8aa30e8863e76 HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git diff --name-status 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c HEAD
git diff --name-status 27ff5320aadefd7f2a2e8c81d9560c2e2ca1f01c HEAD -- backend index.html styles.css requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-17 docs/TZ.md docs/TECH_DEBT.md
```
HEAD=TASK_HEAD_SHA; ancestry exit 0, защищённый diff пуст. Относительно report head task-17 ровно 9 файлов: app.js, tests/test_task4_contract.py, tests/settings_ui_fixture.js, tests/test_dialog_agent.py, docs/CHAT.md, docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-18/task.md, run.json. Все старые task/run/result/test-results неизменны. Относительно main — унаследованная цепочка task-15/16/17 плюс текущая правка; не считать исторические отчёты текущими изменениями. run.json task=18, branch=bridge/task-18, worktree=task-18, schema_version=1, launch/stop идентичны task-17; python -B -m backend loopback 8768 readiness /api/health manual Ctrl+C. Нет CI/Docker/VPS/новых зависимостей. Чистота дерева, только разрешённые материалы текущей попытки.

## 5. Gate
PASS только фактически выполненные проверки; FAIL — наблюдаемый сбой; NOT_EXECUTED — актуальное ограничение. Измеримое продвижение: устранён единственный прежний FAIL, 117/117 full и discovery, 14/14 Node, функциональная диагностика вместо макета, 401 и missing key без повтора. Не переносить обязательный regression gate в долг. После FINAL и подтверждения чистых проверок требуется ручная приёмка полноценного текстового агента владельцем, включая реальный DeepSeek, параметры и расписание, историю, промпт, расходы, restart. Probe task-16 ранее подтверждён, не запускать повторно без причины и согласия. Реальный браузерный статус фиксировать отдельно; не выдавать ручную проверку или Node за browser automation. Этап 5 не принят, не начинать этап 6 и не сливать PR. TD-01–TD-05 OPEN.
