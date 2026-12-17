# task-16 — завершение функциональных проверок task-15 на подготовленной тестовой среде

Проект project-05578ecb1c17. DELIVERY_ID=e4097923-6f51-4ca6-81b7-6fb799396a1b (NORMAL_RESULT с последующим согласованием владельца). Ветка bridge/task-16, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Источник ветки — подтверждённый CBM отчётный SHA task-15 efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c (PR #15, RUN 5d8e6618-5f72-4144-acac-b9f5999ee599). Читать из закреплённой ревизии .bridge/project_context.json, docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/LLM.md, .bridge/tasks/task-15/task.md, result.md и все 16 файлов attempt-01. Этапы 0–4 приняты, этап 5 открыт.

Task-15 / PR #15: RUN 5d8e6618-5f72-4144-acac-b9f5999ee599, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 805408a691d56658608d9bcc958b664dcd94b7f2, подтверждённый итоговый SHA efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c. Runner probe PASS, 7/7 static, 9/9 Node v24.22.3 DOM-model, offline HTML/DOM fixture build PASS, run.json и ancestry PASS. Целевой test_llm_probe, полный runner и discovery — NOT_EXECUTED: системный Python без httpx/FastAPI/MCP/cryptography и других объявленных зависимостей, ошибки импорта до сценариев; две попытки установки в временный venv отклонены auto-review. Импортные ошибки не являются установленным дефектом приложения. Реальный браузер, live HTTP и реальный Polza NOT_EXECUTED. Все 16 файлов attempt-01 прочитаны при разборе FINAL. Gate совместимости открыт, с NOT_EVALUATED согласны.

10.12.2026 владелец явно разрешил подготовку постоянной изолированной тестовой среды и установку через интернет только объявленных requirements.txt зависимостей. Затем предоставил отчёт о готовности: D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe, Python 3.14.10; requirements.txt из managed-task-15 совпадает с закреплённым, все зависимости включая httpx==0.29.0 установлены, импорты проверены, pip check No broken requirements found; lesson08-runtime и файлы проекта не изменены; тесты и Polza не запускались. Это отчёт владельца, не новый PASS TESTER. В следующих задачах использовать явный путь к test-runtime после preflight; среда вне worktree, постоянная, отдельно от ручного lesson08-runtime. Не пересоздавать или обновлять без необходимости; автоматическая синхронизация окружений остаётся отдельной задачей CBM. Доступ TESTER к этому интерпретатору ещё предстоит подтвердить.

Task-16 — повтор невыполненных проверок task-15 в рамках этапа 5, по неиспользованному разрешению NORMAL_RESULT DELIVERY_ID e4097923-6f51-4ca6-81b7-6fb799396a1b и последующему согласованию/отчёту владельца. Источник ветки: подтверждённый report head efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Только новый task.md/run.json, PLAN и Project Memory. Код приложения, тесты, requirements.txt, правила и прежние отчёты неизменны. Повторить целевые 16 тестов и полный runner/discovery по 100 с подготовленным интерпретатором; 7 статических входят в полный набор. 9 Node DOM сценариев уже PASS task-15, отдельно не повторять без конкретной причины (assets/fixture/Node изменились или нужна диагностика); не считать их новым PASS. Реальный браузер/live HTTP проверить по доступности; никакой реальной Polza, платный probe только после успешных синтетических тестов и отдельного согласия владельца. Реальная совместимость не подтверждена; этап 5 не закрывать. TD-01–TD-05 открыты.

TESTER выполняет уже подготовленные проверки. Не изменять приложение, тесты, requirements.txt, правила CBM, Git, прежние отчёты, постоянные окружения. Не обращаться к Polza, не читать рабочую БД, журналы владельца или реальные credentials. Положительные LLM проверки только с injected synthetic transport и тестовыми данными. Не запускать новую функциональность, не переносить блокер в технический долг.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-16/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l16-"+[guid]::NewGuid())))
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

## 1. Невыполненные Python-проверки

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_llm_probe --timeout 240
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```

Discovery ограничить 300 сек собственного процесса. Probe повторить как обязательную проверку нового интерпретатора. Ожидается 16/16 target, 100/100 runner и 100/100 discovery без skip/error/failure/ResourceWarning. Семь статических тестов уже входят в полный набор; отдельный запуск не нужен. Сохранить exit code, полные stdout/stderr и фактические числа. Все бизнес-сценарии из task-15 §1 обязательны:
- два синтетических SSE запроса, реальный MCP read-only get_restaurant_info, корректный tool_call и результат JSON, валидные параметры, реальные последовательные префиксы; ASGI отдаёт первую часть до разрешения fake transport завершиться;
- точный Decimal cost, unknown при отсутствии usage, отдельные call_id, отсутствие дублей при replay, стоимость ошибочного JSON, один транспортный retry, второй сбой останавливает, явный HTTP 401 без retry даже при обрыве тела;
- отказ без consent/ключа/при чужом Origin, ключ удалён между шагами, запрещённый write tool, неверный JSON, single chunk, отражение секрета, Unicode prefix, отказ финального HTTP audit, отсутствие новых броней и реальных внешних вызовов;
- 84 предыдущих теста, schema v3, защищённое хранение, действующие настройки и MCP, HTTP/SQL/JSONL контракты сохраняются. Synthetic Credential Manager probe task-12 не повторять без необходимости; отдельно отметить прежний PASS, не считать новым.

## 2. UI и реальные локальные проверки

Node DOM-model 9/9, Node v24.22.3, и генерация offline fixture подтверждены в task-15. Сверить неизменность app.js, index.html, styles.css и tests/settings_ui_fixture.js, build_settings_ui_fixture.py, run_settings_ui_node.js. Не повторять успешный Node набор без причины; если изменился существенный вход или нужна диагностика, указать причину и выполнить команды task-15 §2 с новым абсолютным $py. Для настоящего разрешённого браузера при наличии способа открыть offline HTML создать временный fixture из текущих assets как в task-15 §2, только вне worktree. Проверить pre#ui-regression-result[data-result="PASS"] и 9 строк PASS. Прежнее ограничение file:// не отменяется и не обходится. Node DOM не браузер, не живой HTTP.

## 3. Live HTTP/browser (при доступности)
Изолированное окружение с тем же $py и проверенными переменными, собственный сервер & $py -B -m backend --port 8768 (при занятости свободный порт, не завершать чужие процессы), GET /api/health stage=5, external_calls=false (нет автоматических вызовов), llm_probe_available=true; /api/settings маска/отсутствие ключа, прежние назначения и schedule. POST /api/settings/llm-probe с confirm_paid=false или invalid body должен быть отклонён; валидный consent не посылать в production transport, даже при ожидаемом отсутствии ключа. Для положительного live fixture — только внедрённый synthetic transport в отдельном изолированном приложении, явно маркировать. Проверить Host/Origin, no-store, запрет доступа к приватным файлам/БД и публичного MCP/booking write. GET /, CSS/JS hash и no-store; browser 1440/320, focus, pending/result/error, отсутствие имплицитных запросов, видимость частичного вывода и предупреждение о цене. Не использовать реальные ключи. Реальный браузер, HTTP, ASGI и Node отчёт отдельно. При ограничениях конкретный NOT_EXECUTED. Остановить только собственный сервер, проверить порт.



## 4. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git diff --name-status efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c HEAD
git diff --name-status efb71c8105f5148bf1ea6a8d7f848cf61fbf3a9c HEAD -- backend tests app.js index.html styles.css requirements.txt README.md .bridge/rules .bridge/project_context.json .bridge/tasks/task-15 docs/TZ.md docs/TECH_DEBT.md docs/LLM.md docs/LOGGING.md
```
HEAD=TASK_HEAD_SHA, ancestry exit 0. Относительно подтверждённого report head task-15 ровно четыре файла: docs/PLAN.md, .bridge/project_memory.md, .bridge/tasks/task-16/task.md и run.json. Защищённый diff пуст, все task-1–15 неизменны. Относительно main — накопленные изменения task-15, его отчётные материалы и четыре изменения текущей итерации. Не считать унаследованные отчёты локальными изменениями. Проверить run.json (строгий JSON, schema_version=1, task=16, branch=bridge/task-16, worktree=task-16); launch/stop идентичны task-15, python -B -m backend loopback 8768 readiness /api/health manual Ctrl+C. Это контракт **ручного** запуска CBM; постоянное тестовое окружение задаётся только в task.md, не менять ручной runtime. Все предыдущие run.json неизменны. Проверить чистоту Git перед/после; только свои текущие отчёты. Не изменять Git и не удалять test-runtime. Остановить только свои процессы и очистить только текущий идентифицированный временный каталог.

## 5. Gate

PASS только по реально выполненным проверкам, FAIL — наблюдаемое нарушение, NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — выполнение ранее заблокированных 16 целевых и 100 полных тестов, доказательство ASGI stream/реального локального MCP/точного финансового учёта на синтетическом provider transport. Ошибка окружения не является дефектом приложения. Если обнаружены функциональные ошибки, зафиксировать факты, не исправлять код. Реальный браузер и HTTP оценить отдельно. Реальная платная проверка DeepSeek и совместимость точной модели остаются NOT_EXECUTED у TESTER; после FINAL потребуется отдельное согласие владельца и ручная проверка. Не начинать следующий функциональный шаг и не сливать PR. TD-01–TD-05 остаются открыты. CBM публикует только допустимые текущие отчётные материалы.
