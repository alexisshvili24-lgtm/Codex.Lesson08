# Task-23 — этап 7: завершение полной регрессии без преждевременного общего тайм-аута

Task-22 / PR #22: RUN 97ddb7b0-a525-46d3-89f9-00eaa15060e2, FINISHED_WITH_FAILURE / NOT_EVALUATED / PUSHED. Авторский HEAD 28e07a1b8db2225e0f7e47fa4a145c9064bba7c9, подтверждённый итоговый SHA 373752d76c8227063ee48c969746317a7574b016 совпадает с текущим head PR; коммит содержит result.md, все 12 логов и 3 файла PARTIAL_REPORT. Материалы прочитаны; прежняя блокировка result.md преодолена для этой публикации, её конкретная причина не подтверждена; повтор push/recovery не требуется. Python 3.14.10, SQLite 3.50.4, pins/imports/pip check/probe/изоляция PASS. Синтетический I/O: 30 write/flush/fsync, median 3.132 ms, max 5.853 ms, сумма 101.130 ms; замер не гарантирует такую скорость при любой нагрузке. Целевые MCP-кейсы PASS за 1.018/1.067 s; весь test_mcp 16/16 за 23.439 s, включая кейс selected_table_change за 1.444 s. Node 17/17 PASS, run.json через штатный runner PASS; прямой отдельный вызов из корня имел ошибку import build_settings_ui_fixture до assertions, не дефект приложения. Браузер и реальные Polza NOT_EXECUTED. Полный runner 301.021 s, 96 START, 95 END, 94 обычных ok и один дополнительный завершённый кейс с диагностическим JSON; нет итоговой сводки. Discovery 300.894 s, 89 ok, нет сводки. Стек watchdog снова в journal.py:117 os.fsync при MCP setUp, но на другом тесте; в отдельном модуле этот тест PASS. Независимый расчёт по всем 95 TIMING_END: сумма 296.498 s; backend 18 кейсов 1.939 s, database 16 — 16.006 s, dialog_agent 34 — 225.894 s, llm_probe 16 — 34.019 s, MCP 11 — 18.640 s. Таким образом, весь 34-case dialog suite завершился, но занял около 76% измеренного времени. Самые длительные кейсы 17.633/14.157/13.571 s. Это новое доказательство исчерпания общего бюджета на последовательном исполнении, а не доказательство deadlock MCP или конкретной причины замедления. В task-20 полный набор занимал около 100 s; причина изменения скорости не установлена. Формальный NOT_EVALUATED не меняем; диагностический прогресс есть, gate этапа 7 FAIL.

Task-23 — завершение обязательной регрессии с обоснованным конечным временным бюджетом, NORMAL_RESULT DELIVERY_ID 4abe2cb5-c614-4b17-b0ad-8b51a1ab6ed5. Источник 373752d76c8227063ee48c969746317a7574b016, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. В ТЗ нет требования, чтобы полный локальный тестовый набор завершался за 300 секунд; это был технический предел тестового runner. Изменяем только допустимый максимум явного --timeout с 300 до 600 s (default 120 s, минимум 5 s и watchdog неизменны), добавляем проверку наследования run.json. Не изменяем тестовые сценарии/assertions, приложение, SQLite, fsync, аудит, защиту, зависимости или индивидуальные таймауты. Два полных последовательных прогона 134/134 каждый (runner с --timings и независимый discovery), каждый в отдельном свежем TEMP, оба ограничены 600 s собственного процесса, runner контролируется собственным watchdog, внешний контроль даёт завершить/записать его вывод. Сохранить измерения по модулям и фактическую общую длительность; 134/134 и отсутствие failures/errors/skips по-прежнему обязательны. Изолированные MCP и короткий fsync уже подтверждены; бессмысленно повторять их отдельно. Проверить 17/17 Node и run.json/ancestry, доступность разрешённого браузера без обходов. При повторном исчерпании 600 s или невозможности разрешённого длительного прогона — не увеличивать лимит снова, не делать слепых повторов, представить факты и обсудить дальнейшее решение с владельцем. Не выдавать прохождение при большем лимите за исправление производительности. ТЗ и реестр долга неизменны, реальная приёмка на этапе 11. Этап 8 не начинать до успешного gate и нового разрешения; CI/GHCR/VPS и платные запросы исключены.

Читать из закреплённой ревизии docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-22/task.md и result.md. TESTER не исправляет исходники/тесты, не меняет Git, настройки CBM, системные настройки, зависимости и защиту. CBM подготавливает worktree и публикует результаты. Не использовать реальные ключи, платные запросы, рабочие данные и системный ввод без разрешения.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l23-"+[guid]::NewGuid())))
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

## 1. Проверка изменённого контракта runner

Сначала probe и проверка нового диапазона параметра. Каждый запуск в изолированном контексте §0. Обычный default 120 секунд и watchdog остаются; более длинный лимит используется только при явном выборе. Не повторять уже успешные локализующие MCP и синтетический I/O без конкретного нового основания.

~~~powershell
& $py -B tests/run_suite.py --probe
& $py -B tests/run_suite.py --probe --timeout 5
& $py -B tests/run_suite.py --probe --timeout 600
& $py -B tests/run_suite.py --probe --timeout 601
& $py -B tests/run_suite.py --probe --timeout 4
~~~

Первые три exit 0, вывод deadline=120/5/600 s (фактический формат runner: deadline 120s и т. п.) и завершение asyncio probe. Два последних exit 2, argparse отвергает значение до исполнения probe, не считать ожидаемые exit 2 функциональным FAIL. Не изменять реальные правила безопасности или лимиты платформы. Если запуск с 600 s собственным watchdog невозможно наблюдать штатным разрешённым инструментом, не обходить это ограничение: указать конкретный NOT_EXECUTED.

## 2. Полный обязательный Python gate

Два последовательных отдельных процесса, без собственного параллельного сервера/прогона, каждый в свежем TEMP §0. Не использовать объединение частичных тестов. Выполнить один раз:

~~~powershell
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Runner сам завершает свой процесс с traceback через 600 s при превышении. Для внешнего контроля runner предусмотреть небольшой конечный запас (до 630 s) только для получения вывода watchdog/exit, а не для продления работы тестов. Discovery ограничить 600 сек собственного процесса; если превышено, завершить только свой процесс штатным способом. Если разрешённый инструмент поддерживает штатное наблюдение за длительным процессом, получить его конечный результат, не принимать промежуточный вывод за завершение. Не обходить действующие ограничения среды. В отчёте указать полный exit code, итог Ran/OK либо FAILED, count timings, длительность процесса, число failure/error/skip и последние завершённые шаги. Для runner требуется 134 уникальных TIMING_START и соответствующих TIMING_END, все 134 теста успешно завершены; для discovery 134 теста, OK, exit 0, без skips. Привести сумму длительностей по модулям и десять самых длительных тестов. Сопоставить с измеренными 296.498 s для первых 95 завершённых кейсов task-22, включая 225.894 s на test_dialog_agent, и историческим task-20. Суммарная длительность тестов не обязана равняться полной длительности процесса. Нет нормативного порога производительности приложения в этом замере; цель — подтвердить полную регрессию с конечным контрольным временем.

Не отключать внутренние таймауты, watchdog, fsync, SQLite synchronous FULL, аудит или проверки. Не изменять Windows/sandbox. При повторном timeout, конкретном FAIL или недоступности штатного инструмента: сохранить безопасный stack, последнее начало/завершение, фактическое время, контекст и остановиться после предусмотренных независимых проверок. Не запускать повторный полный набор вслепую, не удлинять таймаут самостоятельно. Не объявлять устранённой первопричину замедления даже при успешном gate.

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

Ожидается 17/17, exit 0, включая 16 (восстановление отмены, правильный ID, очищенные слоты, история и расходы без повтора) и 17 (повторная бронь и BOOKING_CANCELLED_REPLY_FAILED, подтверждённая отмена несмотря на ошибку финального LLM). DOM-model не является настоящим браузером. Сохранить результат всех сценариев. Приложение неизменно; live HTTP 16/16 на Task-21 и Node 17/17 на Task-22 подтверждены. Не повторять весь успешный HTTP набор без причины; проверить идентичность app.js/index.html/styles.css/backend/requirements.txt через Git diff. Если доступен разрешённый настоящий браузер, запустить изолированный fixture и проверку живого UI по Task-21 §3 (1440/320, навигация, фокус, актуальная подпись, no-key/no-paid; отмена/повтор только synthetic fixture). При запуске live сервера сначала проверить health stage=7/external_calls=false и key_state absent. Не использовать реальные вызовы Polza. Оценить фактическую доступность браузера заново; если недоступен, отдельно NOT_EXECUTED с текущей причиной, без попыток обхода. Удалять только свои временные артефакты после остановки собственных процессов.

## 4. Git, сохранность и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 373752d76c8227063ee48c969746317a7574b016 HEAD
git diff --name-status 373752d76c8227063ee48c969746317a7574b016 HEAD
git diff --name-status 373752d76c8227063ee48c969746317a7574b016 HEAD -- backend requirements.txt app.js index.html styles.css .bridge/rules .bridge/project_context.json .bridge/tasks/task-22 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
~~~

HEAD=TASK_HEAD_SHA; обе ancestry exit 0, последний защищённый diff пуст. Изменения текущей итерации ограничены tests/run_suite.py, tests/test_static_ui.py, docs/PLAN.md, .bridge/project_memory.md и новыми task-23/task.md/run.json. Относительно main — накопленная цепочка с сохранением прежних заданий, run.json, result.md, test-results и manager-diagnostics. Проверить отсутствие изменений всех прежних отчётов. До тестов/отчёта чистое дерево, после отчёта только разрешённые материалы текущей попытки. Публикация исключительно CBM.

run.json task-23: строгий JSON UTF-8, schema_version=1, task=23, branch=bridge/task-23, worktree=task-23, launch/stop идентичны task-22, рабочая директория и backend/__main__.py существуют, команды безопасны. Проверка входит в StaticContract.test_offline_ui_fixture_contract полного набора; если нужен отдельный запуск, использовать именно штатную команду & $py -B tests/run_suite.py --case test_static_ui.StaticContract.test_offline_ui_fixture_contract --timings --timeout 90, а не прямой импорт из корня. Не повторять успешный контракт отдельно без причины. Не запускать GUI CBM.

## 5. Gate и итог

Этап 7 закрывается автоматически только при 134/134 runner + 134/134 discovery + 17/17 Node, подтверждённых run.json/ancestry/сохранности и отсутствии блокирующих регрессий. Проверить успешный контракт параметров runner §1. Полный результат не заменяется суммой отдельных модулей. При превышении 600 s или недоступном исполнении gate остаётся открытым, следующий шаг обсуждается с владельцем; не продолжать серию слепых повторов. Реальный браузер/Polza NOT_EXECUTED не PASS, ручная приёмка и ранее согласованный долг на этапе 11. Если режим CBM предусматривает оценку: ON_TRACK при подтверждённом gate либо новом конкретном доказательстве, необходимом для устранения блокера; NO_PROGRESS при повторении прежнего симптома без нового доказательства. Если режим не предусматривает оценку — NOT_EVALUATED. Не менять фактические результаты, машинный контракт FINAL и правила конфиденциальности. Следующий этап 8 только при подтверждённом успешном gate и новом применимом служебном разрешении. Без промежуточного merge, CI/GHCR/VPS и реальных платных запросов.
