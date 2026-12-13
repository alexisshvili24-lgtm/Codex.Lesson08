# Task-26 — этап 8: проверка позднего ответа журнала через реальную навигацию

Task-25 / PR #25: RUN 5da7d3bb-102c-4d09-ac54-2a3bc9d14c0a, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD d698e6c339b3f637696283263b276f25d24bb206, подтверждённый итоговый SHA 8ce13c9502077c6a827dcb1c5a80d5e59e0abdf2; report-only commit (result.md, шесть логов и три файла PARTIAL_REPORT). Все материалы прочитаны. Среда Python 3.14.10, pins/imports/pip check/изоляция PASS; target journal 4/4 (0.294 s unittest), full runner 138/138 (348.136 s unittest, 352.9 s процесс; 138 уникальных пар), независимый discovery 138/138 (351.929 s unittest, 356.49 s процесс), exit 0. Полные per-case строки и итоговые сводки сохранены. Live HTTP PASS: stage=8, no-key/no-paid, assets SHA и no-store, страницы JSONL без изменения аудита, неверный cursor 422, закрытые файлы 404, foreign Host/Origin 403, POST 405, собственный listener освобождён. Контракт run.json/ancestry PASS. Node v24.24.0, оба fixture builder PASS, 18/19: первые 18 сценариев PASS, включая чтение JSONL, текст без HTML, страницы, ошибку и очистку; 19-й остановлен TypeError Cannot read properties of null (reading 'click'). Проверено по исходникам: .pages содержит только prompt/settings; чат открывается кнопками истории или новым диалогом. Ошибка в подготовленном ChatGPT harness nav("chat"), а не доказанный дефект обработчика позднего ответа. Реальная проверка данного поведения пока не завершена. IAB loopback timeout, PARTIAL_REPORT SAFE только для браузерного сценария. Формальный NOT_EVALUATED сохраняется; фактическое продвижение есть, но gate этапа 8 FAIL.

Task-26 — исправление сценария UI-регрессии, NORMAL_RESULT DELIVERY_ID 4e3c749e-34e4-4274-a1c0-fc0a91460aad. Источник 8ce13c9502077c6a827dcb1c5a80d5e59e0abdf2, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Меняется только 19-й сценарий tests/settings_ui_fixture.js: открыть существующий диалог через действующую кнопку истории (selectFixtureDialog), явно проверить pending до перехода, факт выхода из настроек, сброс журнала, отсутствие текста/статуса/курсора после фактического завершения задержанного запроса, затем положительный контроль свежей загрузки при возвращении без paid turn. Для native details полагаться на штатное toggle, для Node-модели отправить его явно. Первые 18 сценариев и код приложения без изменений. Не добавлять фиктивную кнопку chat и не ослаблять проверку. Сохранить подтверждённые task-25 Python runner 138/138, discovery 138/138, target 4/4, live HTTP PASS при точном diff всех файлов приложения, Python-тестов и зависимостей. Из-за изменения JS fixture заново проверить полный test_static_ui 7/7 и оба builder, Node 19/19, новый run.json отдельно, ancestry и сохранность. Это не новый запуск full Python/HTTP. Не повторять дорогостоящие успешные наборы при неизменных входах и повторной проверке затронутого fixture contract. Браузерные проверки при фактической доступности разрешённого инструмента, иначе NOT_EXECUTED с текущей причиной; реальная Polza запрещена, ручная приёмка и A-05–A-11/TD-01–TD-05 остаются на этапе 11. ТЗ и реестр долга неизменны. Этап 9 только после подтверждения полного gate этапа 8 и нового применимого NORMAL_RESULT; без промежуточного merge, STT/TTS, CI/GHCR/VPS и реальных платных вызовов.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-25/task.md и result.md. TESTER исполняет только готовые проверки, не исправляет код или fixture, не изменяет Git, защиту, зависимости, CBM, рабочие данные. Не использовать реальные ключи и платные запросы.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l26-"+[guid]::NewGuid())))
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
& $py -B -c "from pathlib import Path; import os,tempfile,sys; from backend.config import Config,ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p); assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED=True')"
& $py --version
& $py -B -c "import sys,sqlite3; from pathlib import Path; from importlib.metadata import version; expected=Path(r'D:\Programming\lessons\Codex\lesson08-test-runtime\.venv\Scripts\python.exe').resolve(); assert Path(sys.executable).resolve()==expected; assert sys.version_info[:3]==(3,14,10); assert sys.prefix!=sys.base_prefix; print('Interpreter verified'); print('SQLite:',sqlite3.sqlite_version); pins=dict(line.strip().split('==',1) for line in Path('requirements.txt').read_text(encoding='utf-8').splitlines() if line.strip()); actual={name:version(name) for name in pins}; print('Direct dependencies:',actual); assert actual==pins; print('Transitive:',{name:version(name) for name in ('anyio','pydantic','starlette','opentelemetry-api')}); import fastapi,uvicorn,tzdata,mcp,cryptography,httpx,anyio,pydantic,starlette"
& $py -B -m pip check
~~~

Ожидается exit 0 каждой команды, Python 3.14.10, SQLite 3.50.4 (если отличается — сообщить, не менять), pins fastapi==0.165.1, uvicorn==0.55.0, tzdata==2026.6, mcp==1.30.0, cryptography==51.0.1, httpx==0.29.0. Срок каждой preflight команды до 30 секунд собственного процесса. В новой shell/elevated-сессии заново установить/проверить переменные и изоляцию, не полагаться на предыдущий вызов. Перед каждым отдельным тестом выполнить проверку ISOLATED=True с его свежим корнем; версии и pip check повторять при фактической смене интерпретатора/контекста. Если preflight FAIL, не запускать функциональные тесты в ошибочной среде. При конкретном отказе песочницы и только если политика разрешает, использовать штатный минимальный запрос разрешения §7.1 codex.md; не считать прежний допуск универсальным. Зафиксировать режим исполнения каждого прогона и причину изменения режима. Не менять защиту Windows, Defender, sandbox, политики или файловую систему.

Отчёты: сохранять диагностически достаточные stdout/stderr, имена тестов, фактические длительности, exit codes, стек с относительными именами файла/функции/строками и итоговые счётчики. Не публиковать реальные ключи, значения env, пользовательские профили, приватные ID/пути с локальными именами и sandbox ID, полные локальные журналы/БД или служебные журналы CBM. Локальные абсолютные пути в разрешённых логах обозначить нейтральными метками TEST_ROOT/WORKTREE/TEST_RUNTIME; не скрывать фактическую ошибку, код и строку. Если материал нельзя безопасно опубликовать, зафиксировать ограничение и безопасное диагностическое резюме штатным способом, не обходить проверку конфиденциальности. Не удалять или редактировать прежние отчёты. Все отчётные файлы этой попытки только в разрешённом каталоге текущего task.

## 1. Git, применимость прежних проверок и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 8ce13c9502077c6a827dcb1c5a80d5e59e0abdf2 HEAD
git diff --name-status 8ce13c9502077c6a827dcb1c5a80d5e59e0abdf2 HEAD
git diff --name-status d698e6c339b3f637696283263b276f25d24bb206 HEAD -- backend requirements.txt app.js index.html styles.css tests
git diff --name-status 8ce13c9502077c6a827dcb1c5a80d5e59e0abdf2 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-25 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
~~~

HEAD=TASK_HEAD_SHA, ancestry exit 0; сравнение с авторским head task-25 для приложения и тестов содержит только tests/settings_ui_fixture.js, остальные защищённые файлы и Python-тесты неизменны. Последний diff пуст. Текущие изменения только tests/settings_ui_fixture.js, docs/PLAN.md, .bridge/project_memory.md, task-26/task.md и run.json. Относительно main — накопленная цепочка с сохранением прежних заданий/run/result/test-results/diagnostics. До тестов дерево чистое, после только разрешённые материалы попытки. Публикует только CBM.

Проверить новый run.json в изолированном контексте:

~~~powershell
@'
import json
from pathlib import Path
previous = json.loads(Path(".bridge/tasks/task-25/run.json").read_text(encoding="utf-8"))
current = json.loads(Path(".bridge/tasks/task-26/run.json").read_text(encoding="utf-8"))
assert current == {**previous, "task":26, "branch":"bridge/task-26", "worktree":"task-26"}
assert current["schema_version"] == 1
assert current["launch"]["type"] == "server"
assert current["launch"]["executable"] == "python"
assert current["launch"]["arguments"] == ["-B", "-m", "backend"]
assert current["launch"]["working_directory"] == "."
assert Path("backend/__main__.py").is_file()
assert current["launch"]["browser_url"] == "http://127.0.0.1:8768/"
assert current["launch"]["readiness_url"] == "http://127.0.0.1:8768/api/health"
assert current["stop"]["method"] == "manual"
print("RUN_JSON_CONTRACT PASS")
'@ | & $py -B -
~~~

Ожидается exit 0, точное наследование безопасного локального запуска/остановки. Не запускать GUI CBM.

## 2. Затронутые автоматические проверки

Каждый самостоятельный Python-прогон в свежем TEMP, ISOLATED=True. Проверить все 7 статических тестов, включая сборку изменённой offline fixture:

~~~powershell
& $py -B tests/run_suite.py --case test_static_ui --timings --timeout 90
~~~

Ожидается 7/7, exit 0, уникальные пары timing, без ошибок и skips. Сохранить сводку и per-case результаты сразу в текущей сессии.

В новом TEMP построить обе fixture из текущих исходников:

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage8-ui.html"
$fixtureTree=Join-Path $testRoot "stage8-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 19/19, оба builder и Node exit 0. Зафиксировать все 19 имён/статусов и отсутствие необработанных ошибок. Прежние 18 сценариев неизменны. Сценарий 19 обязан начать в настройках, дождаться pending чтения, выбрать существующий диалог реальной кнопкой истории, доказать переход в chat и сброс, завершить задержанный запрос, доказать отсутствие повторного появления текста, статуса success и доступного следующего курсора, затем вернуться в настройки, получить свежую страницу и закрыть журнал. Не подменять навигацию прямой установкой view/hidden и не добавлять кнопки, которых нет в index.html. Не считать PASS только отсутствие TypeError. Положительный контроль свежей загрузки обязателен. Ни один переход или просмотр не должен запускать POST диалога. DOM-model не является настоящим браузером. Если сценарий FAIL — сохранить имя, ошибку, шаг и фактические наблюдения, не исправлять код в TESTER.

## 3. Браузер и унаследованные проверки

Проверить актуальную доступность разрешённого изолированного браузера (IAB, уже установленный browser/tool, без новых установок, пользовательского профиля, системного ввода, прокси и туннелей). Если доступен, использовать подготовленный offline fixture через допустимый локальный сервер, выполнить полный набор 19 сценариев в реальном DOM, затем вручную в разрешённом браузерном инструменте проверить раскрытие/закрытие журнала, переходы по истории/настройкам, фокус клавиатуры, формат JSON и перенос длинной строки на 1440/320. Не добавлять реальные сетевые вызовы и не менять исходники. При недоступности — конкретный NOT_EXECUTED, не считать PASS и не обходить ограничения.

При успешной проверке неизменности §1, использовать task-25 target 4/4, полные runner и discovery 138/138, live HTTP PASS как ранее выполненные. Их полный вывод и фактические код/время опубликованы. Изменённый JS fixture не меняет backend/Python-тесты, зависимый static suite повторён §2. Не повторять весь full Python/HTTP только ради повторного отчёта. Если защищённый diff не соответствует ожидаемому или изменена среда, не переносить результаты на иной контракт, сообщить конкретное препятствие. Реальные Polza NOT_EXECUTED (запрещены); A-05–A-11 и TD-01–TD-05 открыты.

## 4. Gate

Этап 8 закрывается только при Node 19/19, static 7/7, обоих builder PASS, run.json/ancestry и применимости прежних 138/138 runner + discovery, target 4/4 и live HTTP PASS, отсутствии блокирующих регрессий. Браузерный NOT_EXECUTED не PASS, реальная приёмка на этапе 11. Если gate не пройден — фактический FAIL или NOT_EXECUTED, следующее решение только по новому применимому сообщению. Формальный progress_status по режиму CBM, не изменять машинный контракт FINAL. Этап 9 не начинать в этой итерации. Без промежуточного merge, STT/TTS, CI/GHCR/VPS, платных вызовов.
