# Task-22 — этап 7: диагностика длительности Python-регрессии

Task-21 / PR #21: RUN a33aabd9-89c6-4c38-9caa-34f1f1e9a678, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD 8aabcbc35a2c9a1155e2f6a3fb8b187c552efdaf, подтверждённый итоговый SHA f5ade17ac1d76cecb62ab478aebf597c8ac9fd93; он совпадает с текущим head PR. Прочитаны task.md, result.md, все семь логов attempt-01 и три файла опубликованного эпизода PARTIAL_REPORT. Предыдущий GIT_COMMIT_FAILED преодолён для этой публикации: отчётный коммит существует и содержит только отчётные/диагностические материалы; повторный push и отдельный recovery не нужны. В NORMAL_RESULT путь эпизода PARTIAL_REPORT имеет ошибку в ID: фактический manifest находится в каталоге ef8fe969-388a-4cd4-978a-521ead26e4b6, run/attempt совпадают. Причина прежнего REPORT_SNAPSHOT_BLOCKED не установлена, сам эпизод не опубликован. Test-runtime Python 3.14.10, SQLite 3.50.4, pins/imports/pip check/probe, ancestry и run.json PASS. Node 17/17 PASS: прежний FAIL восстановления отмены устранён, повторная бронь и сохранённая отмена при ошибке финального ответа подтверждены синтетически. Live HTTP 16/16 PASS, ключ отсутствует, платных вызовов нет. Runner watchdog 300 s остановил после 89 ok, стек в backend/journal.py:117 (os.fsync) при инициализации тестовой БД test_database_unavailable_is_error_not_free_schedule; независимый discovery остановлен внешним лимитом 300 s после 93 ok на test_sdk_handshake_discovery_and_wire_audit. В discovery первый из этих тестов прошёл. В task-20 те же 134 теста завершались за 100.419/99.103 s; backend и зависимости в task-21 не менялись. Не доказаны ни конкретный deadlock, ни дефект MCP/SQLite, ни причина деградации I/O. Браузерные проверки NOT_EXECUTED (loopback недоступен IAB, локальный HTTP 200), реальная Polza NOT_EXECUTED. Фактическое продвижение есть (17/17 вместо 15/16), но не подменяем формальный NOT_EVALUATED и не считаем gate этапа 7 пройденным.

Task-22 — диагностика длительности и завершение автоматического gate этапа 7, NORMAL_RESULT DELIVERY_ID ab807ded-80b0-46db-b59c-f1d8edfb429c. Ветка от подтверждённого отчётного head task-21 f5ade17ac1d76cecb62ab478aebf597c8ac9fd93, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Не переписывать приложение, SQL, журнал, MCP, UI, зависимости и требования вслепую. Дополнить только диагностический runner опциональным --timings, сохранив полный набор, прежний default и watchdog 5–300 s; дополнить существующую проверку наследования run.json. Сначала подтвердить изоляцию и версии, измерить ограниченную синтетическую последовательность write/flush/fsync в том же разрешённом временном хранилище, отдельно выполнить два затронутых MCP-кейса с таймингами. Затем один полный runner с таймингами и независимый discovery, последовательно с раздельными временными корнями; при таймауте сохранить последний шаг/стек и фактические длительности, не заменять полный gate суммой частичных результатов, не отключать fsync, аудит, защиту, тесты или sandbox. Без новых пакетов, реальных ключей/платных запросов, CI/GHCR/VPS. Повтор Node 17/17; HTTP и browser по заданию. Gate остаётся 134/134 runner + 134/134 discovery, 17/17 DOM, run.json и ancestry, отсутствие блокирующих регрессий. При повторном таймауте требуется конкретная диагностика причины, не новый слепой повтор. Ручная приёмка и A-05–A-11/TD-01–TD-05 остаются на этапе 11. Этап 8 не начинать до успешного gate и применимого разрешения.

Читать из закреплённой ревизии docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-21/task.md и result.md. TESTER не исправляет исходники/тесты, не меняет Git, настройки CBM, системные настройки, зависимости и защищённые механизмы. CBM готовит worktree и публикует отчёты. Никаких реальных ключей, реальных вызовов Polza, доступа к рабочей БД или системного управления мышью/клавиатурой без разрешения.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l22-"+[guid]::NewGuid())))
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

## 1. Диагностика скорости и проблемных тестов

Никакого параллельного запуска тестов/сервера/fixture. Замерить полную длительность каждого процесса и режим исполнения. Убедиться, что нет собственных оставшихся процессов предыдущих блоков; не завершать чужие процессы. Сначала в свежем TEMP, вне worktree, выполнить ограниченный синтетический I/O замер. Он не использует БД или данные приложения, не меняет приложение и не является тестом производительности с порогом PASS. Ограничение процесса 30 секунд.

~~~powershell
@'
import os
from pathlib import Path
from statistics import median
from time import perf_counter
p = Path(os.environ["TEMP"]) / "synthetic-fsync.txt"
samples = []
with p.open("xb") as f:
    for _ in range(30):
        started = perf_counter()
        f.write(b"x" * 256)
        f.flush()
        os.fsync(f.fileno())
        samples.append((perf_counter() - started) * 1000)
p.unlink()
print(f"FSYNC samples={len(samples)} median_ms={median(samples):.3f} max_ms={max(samples):.3f} total_ms={sum(samples):.3f}")
'@ | & $py -B -
~~~

Записать число завершённых операций, median/max/total и exit code; если timeout/ошибка — причина и последнее подтверждённое действие, без догадки о корне. Не отключать fsync/SQLite synchronous FULL/аудит и не менять место хранения ради PASS. Медленный fsync — гипотеза по стеку task-21, не доказанный дефект.

Далее в раздельных свежих временных корнях того же разрешённого контекста:

~~~powershell
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_mcp.MCPTests.test_database_unavailable_is_error_not_free_schedule --timings --timeout 90
& $py -B tests/run_suite.py --case test_mcp.MCPTests.test_sdk_handshake_discovery_and_wire_audit --timings --timeout 90
~~~

Probe PASS, каждый отдельный кейс 1/1 exit 0, ровно одна пара TIMING_START/TIMING_END с идентификатором того же теста и неотрицательной длительностью. Флаг --timings не ослабляет assertions, не изменяет таймаут и не скрывает failures/errors/skips. При ошибке определить, это assertion/exception/timeout; сохранить безопасный stack и последний завершённый шаг. Не выдавать успешный одиночный кейс за прохождение полного набора. Если в probe выявлен конкретный отказ среды, действовать по §0, не запускать заведомо ошибочный контекст.

## 2. Полный обязательный Python gate

Последовательно, с новыми временными корнями, без одновременных серверов и других собственных прогонов:

~~~powershell
& $py -B tests/run_suite.py --timings --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Runner имеет собственный watchdog 300 секунд; независимый discovery ограничить 300 сек собственного процесса (штатный timeout TESTER, при необходимости остановить только собственный дочерний процесс). Ожидается 134/134 каждый, exit 0, без failures/errors/skips. Для runner проверить 134 завершённые пары TIMING_START/TIMING_END с уникальными идентификаторами, фактическую итоговую сводку и десять самых длительных тестов. При timeout записать последнюю начатую/завершённую проверку, число завершённых ok, длительности/стек; при discovery дополнительно отметить последнюю начатую строку. Отдельно сопоставить с результатами двух MCP-кейсов, I/O замером и историческим task-20 (100.419/99.103 s). Не делать повторный полный прогон в том же контексте вслепую. Если один из наборов снова timeout, допускается одна локализующая проверка проблемного модуля при новых фактах, в отдельном корне:

~~~powershell
& $py -B tests/run_suite.py --case test_mcp --timings --timeout 180
~~~

Ожидается 16/16 MCP, без замены общего gate. Если выявлен иной конкретный модуль, не придумывать новые проверки/исправления; сообщить точную фазу и наблюдение. Различать суммарное замедление и блокировку отдельного кейса; если данных недостаточно, явно указать, что причина не установлена. Нельзя считать 89/93 ок или объединённые частичные результаты эквивалентом 134/134.

## 3. UI и реальные проверки

Повторить дешёвую обязательную Node-регрессию по Task-21 §1, новый изолированный корень, используя те же готовые fixture builders и Node:

~~~powershell
$fixtureHtml=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".html")
$fixtureTree=Join-Path $testRoot ("settings-ui-"+[guid]::NewGuid()+".json")
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 17/17, exit 0, включая 16 (восстановление отмены, правильный ID, очищенные слоты, история и расходы без повтора) и 17 (повторная бронь и BOOKING_CANCELLED_REPLY_FAILED, подтверждённая отмена несмотря на ошибку финального LLM). DOM-model не является настоящим браузером. Сохранить результат всех сценариев. Приложение неизменно; live HTTP 16/16 на Task-21 уже подтверждён. Не повторять весь успешный HTTP набор без причины; проверить идентичность app.js/index.html/styles.css/backend/requirements.txt через Git diff. Если доступен разрешённый настоящий браузер, запустить изолированный fixture и проверку живого UI по Task-21 §3 (1440/320, навигация, фокус, актуальная подпись, no-key/no-paid; отмена/повтор только synthetic fixture). При запуске live сервера сначала проверить health stage=7/external_calls=false и key_state absent. Не использовать реальные вызовы Polza. Оценить фактическую доступность браузера заново; если недоступен, отдельно NOT_EXECUTED с текущей причиной, без попыток обхода. Удалять только свои временные артефакты после остановки собственных процессов.

## 4. Git, сохранность и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor f5ade17ac1d76cecb62ab478aebf597c8ac9fd93 HEAD
git diff --name-status f5ade17ac1d76cecb62ab478aebf597c8ac9fd93 HEAD
git diff --name-status f5ade17ac1d76cecb62ab478aebf597c8ac9fd93 HEAD -- backend requirements.txt app.js index.html styles.css .bridge/rules .bridge/project_context.json .bridge/tasks/task-21 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
~~~

HEAD=TASK_HEAD_SHA, обе ancestry exit 0, последний защищённый diff пуст. Изменения текущей итерации только tests/run_suite.py, tests/test_static_ui.py, docs/PLAN.md, .bridge/project_memory.md и новые task-22/task.md/run.json. Относительно main сохраняется накопленная цепочка с историческими заданиями/отчётами. Сверить, что прежние run.json, task.md, result.md, test-results и manager-diagnostics не изменились; никаких новых коммитов/изменения Git от TESTER.

run.json task-22: строгий JSON UTF-8, schema_version=1, task=22, branch=bridge/task-22, worktree=task-22, launch/stop идентичны task-21; backend/__main__.py и working directory существуют, команды не включают shell-цепочки, секреты, PID или внешние действия. Проверить через существующий StaticContract.test_offline_ui_fixture_contract в полном наборе и отдельно описать факты. TESTER не запускает GUI Manager. До отчёта чистое дерево, после отчёта только разрешённые материалы текущей попытки.

## 5. Gate и итог

Этап 7 закрывается автоматически только при подтверждённых 134/134 runner, 134/134 discovery, 17/17 Node, run.json/ancestry/сохранности и отсутствии блокирующих регрессий. Не ослаблять проверку долговечности журнала, DB и MCP. При повторном таймауте gate остаётся FAIL; представить конкретный симптом, длительности, различия среды, наличие или отсутствие новых доказательств, не объявлять установленную причину без достаточных оснований. Реальный браузер/Polza NOT_EXECUTED не PASS; ручная приёмка и согласованный долг на этапе 11. Оценка продвижения по фактам: если CBM назначил оценку, ON_TRACK только при прохождении gate или новом конкретном доказательстве, необходимом для устранения блокера; NO_PROGRESS при повторении прежнего симптома без нового доказательства. Если режим CBM не предусматривает оценку, NOT_EVALUATED с пояснением. Финальный отчёт формирует TESTER по действующему контракту; публикация только CBM. Без промежуточного merge, этапа 8, CI/GHCR/VPS и реальных платных запросов.
