# Task-21 — завершение этапа 7: отображение отмены и восстановление диалога

Task-20 / PR #20, RUN b57edd38-43a4-42ff-b9ec-c101a5b814e0: FINISHED_WITH_FAILURE / ON_TRACK / PUSHED. Авторский HEAD 113ecfa82c1da7e39d898332c4d3e3b76119e3c4; подтверждённый итоговый SHA c0ce3c6ce733b9d52c39bc1492c4f6d37419d819. Прочитаны result.md и все 12 логов attempt-01, report-only commit из 13 файлов. Test-runtime, preflight, pip check, probe PASS; dialog 34/34, MCP 16/16, full runner и discovery 134/134 (100.419/99.103 s); первый вызов runner --timeout 360 отклонён парсером до исполнения (максимум 300), штатный повтор --timeout 300 PASS. Node 15/16: новый сценарий отмены остановился на booking-status missing expected message. Журнал не различал немедленное отображение и повторное открытие; при чтении выявлено конкретное расхождение фикстуры: она сохраняла порядок создания диалогов при изменении старого диалога, а реальный DialogStore.list сортирует updated_at DESC,id. После отмены и создания нового диалога children[1] в прежней фикстуре указывает на другой пустой диалог; это обоснованная причина, окончательно проверить TESTER. Backend и MCP прошли, переписывать их не требуется. Live HTTP/ассеты/no-key/private paths/POST foreign Origin и foreign Host PASS. GET Origin проверялся ошибочно, допустимый POST подтвердил контракт. Реальный браузер: базовые 1440/320, переходы, фокус, длинный ввод без сохранения PASS; состояния предложения/активной/отменённой брони NOT_EXECUTED; реальный Polza NOT_EXECUTED. Выявлена устаревшая подпись «этап 5». Gate этапа 7 FAIL, ON_TRACK подтверждён, этап 8 не начинать.

Task-21 — локальная корректировка этапа 7 по NORMAL_RESULT DELIVERY_ID df42f060-e41d-4b02-977f-1ab61590e3ac. Источник ветки: подтверждённый отчётный SHA task-20 c0ce3c6ce733b9d52c39bc1492c4f6d37419d819, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Фикстура имитирует порядок обновления реального сервера и неизменяемый после первого сообщения заголовок; повторный выбор проверяет точный dialog_id, а утверждения различают pending/сразу после отмены/после открытия истории. Не удалять сценарии. Добавлен отдельный UI-сценарий повторной брони с новым ID и BOOKING_CANCELLED_REPLY_FAILED: сохранённая отмена видна даже при ошибке финального LLM, слоты очищены кроме имени, расходы и история сохранены, нет автоматического повтора. В app.js единый форматтер текущей и сохранённой ошибки объясняет подтверждённую отмену, mismatch и неясный исход записи (не повторять операцию). В index.html корректная подпись этапа 7, заголовок проверки DeepSeek без устаревшего номера. Изменения тестов не ослабляют критерии; backend, SQLite v5, API, зависимости, правила, ТЗ, технический долг и все прежние задания/отчёты неизменны. Ожидается 17/17 DOM-model; 134/134 полный runner и discovery для регрессии после изменения UI, включая 7 статических проверок и run.json. Отдельно повторять уже успешные целевые server suites не нужно, они входят в полный набор. Реальный браузер с разрешённым синтетическим fixture при доступности и базовый live HTTP/browser без платных вызовов. Ручная приёмка и открытые A-05–A-11/TD-01–TD-05 остаются на этапе 11. Следующий этап 8 только при подтверждённом автоматическом PASS и новом применимом FINAL. CI/GHCR/VPS не подключать.

Читать из закреплённой ревизии: docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md и отчёт task-20. TESTER не исправляет код, тесты, инструкции и Git. Никаких реальных ключей/платных запросов. Прежние подтверждённые серверные тесты не объявлять новым PASS без запуска.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-21/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l21-"+[guid]::NewGuid())))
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

## 1. Основной сценарий UI и отрицательные условия

```powershell
$fixtureHtml=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".html")
$fixtureTree=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".json")
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```

Ожидается 17/17, exit 0. Сохранить полный stdout/stderr и exit code; не исправлять код в процессе. Сохранены первые 15 сценариев. Сценарий 16: активная бронь №21 до завершения потока; отмена из того же dialog_id одним POST; сохранённое состояние cancelled, только имя Анна, остальные шесть полей «—», пустое расписание; история и стоимость 0,03 ₽; изменённый диалог поднимается вверх; новый пустой диалог изолирован; возврат именно в исходный диалог восстанавливает отмену и историю без повторной оплаты. Сценарий 17: повторная бронь №22 с новым предложением и явным подтверждением в том же диалоге; затем успешная отмена с ошибкой финального ответа, код BOOKING_CANCELLED_REPLY_FAILED, подтверждённый статус отмены, очищенные поля, правильное пояснение в notice и истории, отсутствие повтора и стоимость 0,06 ₽ (синтетические суммы). После нового диалога и возврата восстановление по тому же ID. Никакие тестовые суммы не являются фактической стоимостью Polza. Ошибка должна иметь конкретную фазу и фактическое значение; DOM-model не является настоящим браузером. Если новый тест FAIL, не объявлять gate пройденным.

## 2. Python регрессия

```powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```

Оба полных набора 134/134, exit 0, без failures/errors/skips. Максимум runner 300 секунд; discovery ограничить 300 сек собственного процесса. 7 статических тестов входят в suite, включая актуальную подпись и наследуемый run.json. Dialog 34 и MCP 16 входят в полные наборы, отдельное повторение не нужно. Backend не изменялся. Все материалы сохранять в текущую попытку.

## 3. Реальный браузер и HTTP

В разрешённом браузере попытаться выполнить сгенерированный самодостаточный synthetic fixture (без сети, CSP connect-src none), используя доступный разрешённый способ; ожидать 17 PASS в ui-regression-result. Исторический запрет file:// у IAB не означает запрет всех разрешённых инструментов, но не обходить актуальную политику. Не устанавливать новые зависимости и не использовать системные мышь/клавиатуру без разрешения. Если нет разрешённого способа, указать конкретный NOT_EXECUTED. Не считать DOM-model реальным браузером.

Изолированный live сервер тем же $py: & $py -B -m backend --port 8768, либо свободный loopback-порт, не завершать чужие процессы. Сверить HTTP health stage=7, assets SHA-256 и no-store, шапку «Учебный агент · этап 7» и отсутствие устаревшего номера в заголовке проверки DeepSeek, пустой новый диалог, key_state absent, schedule/prompt, приватные пути 404, защищённый POST с чужим Origin 403, GET с чужим Host 403. Не считать чужой Origin на GET ошибкой. В браузере проверить 1440 и 320, навигацию и фокус, отсутствие старой подписи, доступность полей и отсутствие неожиданных платных действий. Для состояния отмены использовать только разрешённый синтетический fixture; если в живом UI нет разрешённого безопасного способа получить состояние, NOT_EXECUTED отдельно. Не отправлять валидные реплики настоящему провайдеру. Остановить только свои процессы и удалить только свои временные файлы.

## 4. Git и run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor c0ce3c6ce733b9d52c39bc1492c4f6d37419d819 HEAD
git diff --name-status c0ce3c6ce733b9d52c39bc1492c4f6d37419d819 HEAD
git diff --name-status c0ce3c6ce733b9d52c39bc1492c4f6d37419d819 HEAD -- backend requirements.txt styles.css .bridge/rules .bridge/project_context.json .bridge/tasks/task-20 docs/TZ.md docs/TECH_DEBT.md
```

HEAD=TASK_HEAD_SHA; обе ancestry exit 0; защищённый diff пуст. Изменения текущей итерации ограничены app.js/index.html, tests/settings_ui_fixture.js/tests/test_static_ui.py, docs/CHAT.md/docs/PLAN.md/.bridge/project_memory.md и новыми task-21/task.md, run.json. Относительно main — накопленная цепочка task-15–20 с историческими заданиями/отчётами. task-21 run.json строгий schema_version=1, task=21, branch=bridge/task-21, worktree=task-21, launch/stop идентичны task-20; файлы и рабочий каталог существуют, опасных команд нет. Старые run.json неизменны. До отчёта tracked/staged diff пуст; только разрешённые материалы текущей попытки. Публикация отчётов исключительно CBM.

## 5. Gate

Этап 7 закрывается автоматически только при 17/17 Node, 134/134 runner/discovery, проверенном контракте запуска/цепочки и отсутствии блокирующих регрессий в выполненных проверках. Унаследованные успешные результаты Task-20 не заменяют новые затронутые UI проверки. Реальный провайдер и визуальные сценарии, объективно недоступные TESTER, остаются на этап 11 по согласованному автономному режиму; NOT_EXECUTED не PASS. Не переносить обязательный функциональный FAIL в долг. ON_TRACK/NO_PROGRESS по фактическому продвижению: устранена ошибка выбора диалога, сохранены критерии отмены и повторной брони. После успешного FINAL и нового разрешения перейти к этапу 8. Без промежуточного merge, CI/GHCR/VPS и реальных платных запросов.
