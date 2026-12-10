# task-15 — проверка совместимости DeepSeek, streaming JSON и MCP (этап 5)

DELIVERY_ID: 5f1eebe6-39e0-4e66-b8fa-54d8b3c26a0d
Проект project-05578ecb1c17. Base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473.
Прочитать актуальные правила, TZ, PLAN, TECH_DEBT, project_memory, docs/LLM.md, предыдущий task-14/result.md и attempt-01. Этап 4 принят владельцем 10.12.2026 после исправления UI в task-14. FINAL task-14: FINISHED_OK / ON_TRACK / PUSHED, report 2bbea60f96b94090a20cdb9f3ce075153fd4def2. 84/84 Python runner и discovery, 7/7 static, 8/8 Node DOM; отрицательный контроль task-13 воспроизвёл лишнее чтение настроек. Настоящий браузер и live HTTP NOT_EXECUTED: ограничения file/loopback, занятый 8768, timeout на альтернативном порту даже после штатного разрешения; headless без DOM. Ручная приёмка владельца: «Да, вот теперь всё нормально. Продолжаем дальше.»; не выдавать её за отдельные измерения браузерных критериев. PR #14 merged 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473; PR #12/#13 закрыты GitHub как merged, ветки сохранены. TD-01–TD-05 открыты.

Task-15 — первая итерация этапа 5, проверка совместимости точной модели deepseek/deepseek-v4.1-flash до реализации постоянного чата. Документация Polza проверена 10.12.2026: общий Chat Completions поддерживает SSE, tools, json_object и usage.cost_rub; их совместимость для конкретного маршрута модели не доказана. Реализованы переиспользуемый потоковый адаптер, явно подтверждаемая платная проверка двумя модельными шагами через настоящий read-only MCP get_restaurant_info, строгая валидация финального JSON и фактические частичные обновления reply_text, учёт каждой попытки с Decimal и unknown, независимые статусы UI. Без автоматических платных запросов, без реальных пользовательских данных, без создания/отмены брони, без изменения SQLite schema v3. httpx==0.29.0 закреплён как прямая зависимость уже используемой транзитивной версии task-14. История диалогов, общий редактируемый промпт, произвольный диалог, слоты и контекст остаются задачами этапа 5. Ожидается 100 Python и 9 JS сценариев; фактически не запущены ChatGPT. Реальная совместимость и стоимость остаются NOT_EXECUTED до отдельного согласия владельца и ручной проверки. При несовместимости — остановить Gate, не менять модель/контракт без согласования.

TESTER не изменяет код, тесты, правила, зависимости проекта, прежние отчёты, постоянный runtime или Git. Не читать реальные ключи/рабочую БД, не обращаться к Polza даже для проверки метаданных или платного probe. Не начинать следующий функциональный шаг. При фактическом ограничении политики не обходить его. Использовать только собственные временные данные, разрешённый установленный браузер/Node. CBM публикует только текущие отчёты.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-15/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l15-"+[guid]::NewGuid())))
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
$py = 'python'
& $py -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```
Если dependencies не соответствуют requirements.txt, создать одноразовый venv вне worktree и установить именно объявленные зависимости с предусмотренным разрешением среды. Это не разрешение на глобальную установку, сторонние пакеты или изменение lesson08-runtime. Указать точный interpreter и фактические версии Python, SQLite, FastAPI/Uvicorn/tzdata/MCP/cryptography/httpx/AnyIO/Pydantic/Starlette, pip check. Если Windows socketpair/loopback блокируется, только штатный минимальный запрос разрешения §7.1 codex.md при допустимой политике. Не считать прошлый отказ действующим без проверки. Не выводить переменные окружения с секретами. Не читать реальный API-ключ, не использовать реальные данные. TESTER не делает даже metadata запрос Polza; обычные тесты используют injected transport.





При длинном пути venv использовать короткий разрешённый временный путь (предыдущий WinError 3 jsonschema); не изменять runtime.


## 1. Python: целевые и полный набор
```powershell
& $py --version
& $py -B -m pip check
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_llm_probe --timeout 240
& $py -B tests/run_suite.py --case test_static_ui --timeout 60
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```
Ожидается 16/16 target, 7/7 static, 100/100 полный runner и discovery, без skip/error/failure/ResourceWarning. Discovery ограничить 300 сек собственного процесса. Сохранить exit code, stdout/stderr и реальные числа. Проверить:
- Реальный MCP SDK read-only get_restaurant_info с валидным tool call; два синтетических SSE запроса, один MCP, точные payload, JSON схема и фактические последовательные текстовые префиксы; ASGI отдаёт первый префикс до разрешения fake transport продолжить финальный поток (не буферизация).
- Decimal cost обеих попыток, unknown при отсутствии usage, отдельный call_id, сохранение стоимости неуспешной схемы, replay ID без новой оплаты. Один retry при transport, второй обрыв останавливает, явный HTTP 401 без retry даже при обрыве тела. Отсутствие согласия, ключа, чужой Origin не запускает сеть. Ключ удалён между шагами — следующий вызов запрещён.
- Невалидный JSON, запрещённый write tool, single chunk, отражение секрета, Unicode prefix, отказ финального HTTP audit — не success. Нет новых броней, реальных credentials, внешних запросов. Все 84 старых теста сохраняют контракт; только ожидания health stage и fetch count актуализированы. Schema v3 без migration. Credential Manager synthetic probe из task-12 не повторять без причины при неизменной среде.

## 2. UI synthetic
```powershell
$fixtureHtml=Join-Path $testRoot "settings-ui.html"
$fixtureTree=Join-Path $testRoot "settings-ui-dom.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
```
Ожидается 9 PASS, включая восемь прежних сценариев и новый: отсутствует implicit POST, отказ от consent не вызывает probe, принятие один POST, частичный ответ виден до release synthetic stream, duplicate/изменение ключа блокированы, финальный статус и стоимость, draft TTS сохраняется, нет повторной metadata проверки. Node DOM model не реальный браузер. Нужен Node с Web Crypto/TextEncoder/TextDecoder; не устанавливать без разрешения. Если нет — NOT_EXECUTED. Старый отрицательный контроль task-13 уже подтверждён, не повторять без причины. Разрешённый настоящий браузер: offline fixture HTML с CSP connect-src none, результат pre#ui-regression-result[data-result="PASS"] и 9 строк PASS; отсутствие реального DOM результата не PASS. На file/loopback restrictions — только штатные разрешения; не отключать sandbox.

## 3. Live HTTP/browser (при доступности)
Изолированное окружение, собственный сервер python -B -m backend --port 8768 (при занятости свободный порт, не завершать чужие процессы), GET /api/health stage=5, external_calls=false (нет автоматических вызовов), llm_probe_available=true; /api/settings маска/отсутствие ключа, прежние назначения и schedule. POST /api/settings/llm-probe с confirm_paid=false или invalid body должен быть отклонён; валидный consent не посылать в production transport, даже при ожидаемом отсутствии ключа. Для положительного live fixture — только внедрённый synthetic transport в отдельном изолированном приложении, явно маркировать. Проверить Host/Origin, no-store, запрет доступа к приватным файлам/БД и публичного MCP/booking write. GET /, CSS/JS hash и no-store; browser 1440/320, focus, pending/result/error, отсутствие имплицитных запросов, видимость частичного вывода и предупреждение о цене. Не использовать реальные ключи. Реальный браузер, HTTP, ASGI и Node отчёт отдельно. При ограничениях конкретный NOT_EXECUTED. Остановить только собственный сервер, проверить порт.

## 4. Git/run.json
```powershell
git rev-parse HEAD
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 2bbea60f96b94090a20cdb9f3ce075153fd4def2 HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git diff --name-status 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD -- .bridge/rules .bridge/project_context.json docs/TZ.md docs/TECH_DEBT.md
```
HEAD=TASK_HEAD_SHA, ancestry exit 0, protected diff пуст; старые task-1–14 полностью неизменны, schema v3 прежняя, MCP и booking tools не менялись. Изменения только потоковый адаптер/probe, HTTP/settings/journal, index/app, httpx pin, целевые тесты и актуализация двух регрессий, UI fixture/Node, docs и task-15. run.json task=15 branch=bridge/task-15 worktree=task-15, launch/stop идентичны task-14. Нет секретов, только собственные current attempt reports в конце.

## 5. Gate и ручная проверка
PASS только фактически выполненные проверки. Реальная платная проверка совместимости NOT_EXECUTED в TESTER по замыслу. После FINAL владелец может отдельно согласовать одну платную проверку в Настройках своего экземпляра; показать подтверждение, реальный поток и расходы, при ошибке не повторять вслепую. Не утверждать совместимость при synthetic PASS; не закрывать этап 5. При успешном реальном probe дальнейшая итерация этапа 5 только после разрешения CBM. TD-01–TD-05 открыты. Не сливать PR. 
