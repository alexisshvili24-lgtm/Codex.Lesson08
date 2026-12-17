# Task-24 — этап 7: сохранить доказательство полного Python runner

Task-23 / PR #23: RUN 2566ac6a-a1fd-4983-aa42-63d1932e1fb7, FINISHED_OK / NOT_EVALUATED / PUSHED. Авторский HEAD 215a535762bc2c8658b91491400fbf847b9ff761; подтверждённый итоговый SHA ce1b24e17ea4e1f2733bb5f3050acb1c4868ddc2 совпадает с текущим head PR; коммит содержит result.md, все 12 логов и 3 файла PARTIAL_REPORT. Прочитаны задание, отчёт, логи и диагностика. Прежняя блокировка CREDENTIAL_ASSIGNMENT для Node-лога преодолена для этой публикации; исходная заблокированная строка и сам эпизод REPORT_PRIVACY_BLOCKED недоступны, ложное срабатывание не доказано. Повтор push/recovery не требуется. Python 3.14.10, SQLite 3.50.4, pins/imports/pip check/изоляция PASS; пять probe подтверждают default 120, допустимые 5/600, отклонение 4/601. Независимый discovery: все 134 теста, OK, exit 0, 333.306 s работы unittest, 340.567 s полного процесса. Node 17/17 PASS, run.json и ancestry/сохранность PASS. Предыдущий лимит 300 s действительно недостаточен в данной среде, первопричина замедления не установлена. Полный runner запущен один раз, но сборщик PowerShell завершился после ожидания процесса из-за неверного regex для пути Python stdlib до сохранения exit code, длительности и timing/summary; временный захват в другой shell недоступен. Статус полного runner NOT_EXECUTED в отчёте означает отсутствие наблюдаемого результата, а не доказанный дефект или PASS. IAB не видит loopback при HTTP 200 со стороны хоста; браузерные проверки и реальные Polza NOT_EXECUTED, отложенная ручная приёмка остаётся. Диагностический прогресс подтверждён; с содержательной оценкой TESTER ON_TRACK согласны, формальный NOT_EVALUATED не меняем. Gate этапа 7 ещё не пройден из-за отсутствия результата одного полного runner.

Task-24 — получение недостающего подтверждения полного runner, NORMAL_RESULT DELIVERY_ID 9399bd2f-2783-4460-96e7-af4b34c3487e. Источник ce1b24e17ea4e1f2733bb5f3050acb1c4868ddc2, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Причина утраты результата локализована в сборщике, а не в приложении. Никаких изменений приложения, тестовых файлов, зависимостей, runner, таймаута 600 s, защитных механизмов, ТЗ и реестра долга. Изменяем только план, память и новые task-24/task.md/run.json. Сначала короткий probe через готовый захват без regex; сохранить необработанный вывод отдельно вне worktree, зафиксировать фактический exit и время до любого преобразования, проверить наличие артефактов в той же сессии. Затем один полный runner 134/134 с --timings --timeout 600 и тем же захватом в новом изолированном корне; внешний лимит 630 s только для получения завершения watchdog. Без слепых повторов, без дальнейшего повышения лимита. Подтверждённые discovery 134/134, Node 17/17 и HTTP 16/16 из task-23/task-21 сохраняют применимость при доказанной неизменности всего приложения и тестов; это унаследованные факты, не новые прогоны. Не повторять их без причины. Новое run.json проверяется отдельно строгим JSON и точным наследованием. Gate остаётся 134/134 runner + 134/134 discovery + 17/17 Node, run.json/ancestry и отсутствие блокирующих регрессий, без суммирования частичных результатов. Реальные браузер/Polza остаются NOT_EXECUTED до разрешённой проверки, A-05–A-11/TD-01–TD-05 открыты. Если новый захват/runner не подтверждён, остановиться для обсуждения с владельцем, не создавать ещё один слепой повтор. Этап 8 только при подтверждённом gate и новом применимом FINAL, без промежуточного merge, CI/GHCR/VPS и платных вызовов.

Читать из закреплённой ревизии docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-23/task.md, result.md и опубликованные материалы попытки. TESTER не изменяет исходники, тесты, Git, CBM, защиту и зависимости. Это новая разрешённая итерация после подтверждённого отчёта, а не повтор за CBM. Реальные ключи, платные запросы и рабочие данные запрещены.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l24-"+[guid]::NewGuid())))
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

## 1. Подтвердить неизменность результатов и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor ce1b24e17ea4e1f2733bb5f3050acb1c4868ddc2 HEAD
git diff --name-status ce1b24e17ea4e1f2733bb5f3050acb1c4868ddc2 HEAD
git diff --name-status 215a535762bc2c8658b91491400fbf847b9ff761 HEAD -- backend tests requirements.txt app.js index.html styles.css .bridge/rules .bridge/project_context.json docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md
git diff --name-status ce1b24e17ea4e1f2733bb5f3050acb1c4868ddc2 HEAD -- .bridge/tasks/task-23
~~~

HEAD=TASK_HEAD_SHA, обе ancestry exit 0, два защищённых diff пусты. Текущие изменения только docs/PLAN.md, .bridge/project_memory.md, task-24/task.md и run.json; накопленные изменения относительно main и все прежние task/run/result/log/diagnostics сохранены. До тестов дерево чистое, после отчёта только разрешённые материалы текущей попытки. При различии приложения или тестов остановиться и сообщить, не переносить результат discovery на иную реализацию.

Проверить новый run.json в изолированном Python из §0:

~~~powershell
@'
import json
from pathlib import Path
previous = json.loads(Path(".bridge/tasks/task-23/run.json").read_text(encoding="utf-8"))
current = json.loads(Path(".bridge/tasks/task-24/run.json").read_text(encoding="utf-8"))
assert current == {**previous, "task":24, "branch":"bridge/task-24", "worktree":"task-24"}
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

Ожидается exit 0, точное наследование запуска и остановки, отсутствие опасных команд, секретов, внешних действий и неподтверждённых путей. Прежние run.json неизменны. Не запускать GUI CBM.

## 2. Исправить только способ сбора наблюдений, не runner

Результат task-23 утрачен на обработке путей после ожидания процесса. Нельзя снова использовать сложный PowerShell regex или вычислять exit после иных команд. Ниже готовый ограниченный захват для TESTER: stdout и stderr сохраняются в одном необработанном локальном файле вне worktree с начала процесса; фактическое завершение, код и длительность записываются отдельным JSON и сразу выводятся до какой-либо обработки. Raw не является разрешённым Git-артефактом. Сначала выполнить режим probe в свежем TEMP, затем проверить meta и raw в той же сессии. Только если probe подтверждён, выполнить режим full ровно один раз в новом TEMP, заново применив §0. Если shell не сохраняется между вызовами, выполнить захват, проверку и безопасное оформление в одном разрешённом сеансе; не рассчитывать на доступность временного каталога в следующей shell. Использовать штатный механизм наблюдения длительного процесса; не обходить ограничения инструмента.

~~~powershell
$captureRunner = @'
import json
import os
from pathlib import Path
import subprocess
import sys
import time

mode = sys.argv[1]
if mode not in ("probe", "full"):
    raise SystemExit("Unknown capture mode")
root = Path(os.environ["TEMP"]).resolve()
worktree = Path.cwd().resolve()
assert root != worktree and not root.is_relative_to(worktree)
assert Path(os.environ["LESSON08_DB_PATH"]).resolve().is_relative_to(root)
assert Path(os.environ["LESSON08_LOG_PATH"]).resolve().is_relative_to(root)
raw = root / "runner-raw.log"
meta = root / "runner-result.json"
if raw.exists() or meta.exists():
    raise SystemExit("Fresh capture root required")
args = [sys.executable, "-B", "tests/run_suite.py"]
args += ["--probe", "--timeout", "20"] if mode == "probe" else ["--timings", "--timeout", "600"]
limit = 30 if mode == "probe" else 630
started = time.perf_counter()
outcome = "NOT_OBSERVED"
code = None
try:
    with raw.open("xb") as stream:
        process = subprocess.Popen(args, stdout=stream, stderr=subprocess.STDOUT)
        try:
            code = process.wait(timeout=limit)
            outcome = "EXITED"
        except subprocess.TimeoutExpired:
            outcome = "OUTER_TIMEOUT"
            process.kill()  # only this owned runner process
            code = process.wait(timeout=10)
except OSError as exc:
    outcome = "CAPTURE_OR_LAUNCH_ERROR"
    print("CAPTURE_ERROR_TYPE", type(exc).__name__, flush=True)
finally:
    record = {"mode": mode, "outcome": outcome, "exit_code": code,
              "process_seconds": round(time.perf_counter()-started, 3)}
    with meta.open("x", encoding="utf-8") as file:
        json.dump(record, file, ensure_ascii=False)
        file.write("\n")
    print(json.dumps(record, ensure_ascii=False), flush=True)
raise SystemExit(0 if outcome == "EXITED" and code == 0 else 1)
'@
$mode = 'probe' # for full execution set to 'full' in a fresh isolated root
$captureRunner | & $py -B - $mode
$captureExit = $LASTEXITCODE
Get-Content -LiteralPath (Join-Path $testRoot 'runner-result.json')
Write-Output ("CAPTURE_WRAPPER_EXIT " + $captureExit)
Get-Item -LiteralPath (Join-Path $testRoot 'runner-raw.log') | Select-Object Length
~~~

Для probe требуется outcome EXITED, exit_code 0, CAPTURE_WRAPPER_EXIT 0, непустой raw, строки deadline 20s и PROBE: asyncio.run returned. Для full использовать тот же блок, меняя только $mode на 'full', и новый изолированный TEMP. Watchdog runner 600 s сохраняется, наружный предел 630 s нужен только для получения его результата. При невозможности штатного исполнения длительного процесса не запускать обходной вариант. При ошибке захвата не запускать full вслепую. Не удалять raw и meta до проверки и оформления фактов; никаких копий сырых логов/метаданных с приватными путями в репозитории. При остановке допустима только остановка собственного дочернего процесса.

## 3. Сверка результата и публикационно безопасные доказательства

Сначала независимо зафиксировать outcome/exit/time из meta. Затем прочитать raw локально, в той же сессии, до её завершения. Следующий готовый подсчёт выполняется только после сохранения исходных данных; при любой ошибке подсчёта meta и raw не перезаписываются. Regex для обработки путей не нужен.

~~~powershell
@'
from collections import Counter, defaultdict
from pathlib import Path
import json
import os

root = Path(os.environ["TEMP"])
meta = json.loads((root / "runner-result.json").read_text(encoding="utf-8"))
text = (root / "runner-raw.log").read_text(encoding="utf-8", errors="replace")
starts = []
ends = []
times = defaultdict(float)
for line in text.splitlines():
    if line.startswith("TIMING_START "):
        starts.append(line.split(maxsplit=1)[1])
    elif line.startswith("TIMING_END "):
        name, sep, elapsed = line.removeprefix("TIMING_END ").partition(" seconds=")
        if sep:
            ends.append(name)
            times[name.split(".")[0]] += float(elapsed)
print("CAPTURE", json.dumps(meta))
print("START_COUNT", len(starts), "END_COUNT", len(ends))
print("UNIQUE_START", len(set(starts)), "UNIQUE_END", len(set(ends)))
print("PAIRS_MATCH", Counter(starts) == Counter(ends))
print("MODULE_SECONDS", json.dumps({k:round(v,3) for k,v in times.items()}))
'@ | & $py -B -
~~~

Для полного PASS: outcome EXITED, exit_code 0, 134 уникальных START, 134 уникальных END, одинаковые наборы идентификаторов и ровно одна пара на кейс, фактическое Ran 134 tests и OK, без failures/errors/skips. Время процесса и время unittest различать. Сохранить диагностически достаточное доказательство из фактического raw: все строки TIMING_START/TIMING_END с именами кейсов и секундами, стандартные статусы и итоговую сводку, module sums, десять наиболее длительных кейсов, meta и сведения об изоляции. Для ожидаемых сообщений отдельных негативных тестов сохранить безопасный контекст, не путать их с FAIL. При FAIL или timeout сохранить фактический exit, последнее начало/завершение, traceback с относительными именами файла/функции/строками и ошибку. Не подменять фактические строки ожидаемыми. Полный raw может содержать локальные пути; публиковать только проверенный безопасный текст, заменяя исключительно фактические локальные префиксы нейтральными метками посредством буквальной замены (не regex), исключая конфиденциальные значения, не меняя статусы, счётчики или смысл. Если безопасно опубликовать полный текст невозможно, сохранить безопасное резюме и явно отметить ограничение. Не отключать, не обходить проверку конфиденциальности CBM. Сначала сохранить и проверить результат, потом очищать только собственные временные артефакты по правилам среды.

## 4. Унаследованные результаты и итоговый gate

При подтверждённой идентичности §1, использовать task-23 discovery 134/134 (333.306 s, полный процесс 340.567 s), Node 17/17, timeout probes PASS, task-21 live HTTP 16/16 именно как ранее выполненные проверки. Не повторять их: исходники, все тесты и runtime contract неизменны; новый run.json проверен отдельно §1. Отсутствие свежего повторного запуска не называть новым PASS. Реальный браузер (IAB loopback недоступен) и реальные Polza остаются NOT_EXECUTED по прежнему подтверждённому отчёту, без новых попыток обхода, ручная приёмка остаётся на этапе 11. Не изменять приложение ради сбора доказательств.

Gate этапа 7 закрывается только если полный runner 134/134 реально подтверждён в Task-24, унаследованные полные discovery 134/134 и Node 17/17 подтверждены точным diff, новый run.json и ancestry PASS, нет блокирующих регрессий. Сумма частичных прогонов не заменяет полный набор. Если capture probe/full не подтверждён или 600 s исчерпаны, сохранить диагностические данные и остановиться; дальнейший подход обсуждается с владельцем, не создавать ещё одну попытку автоматически. Не считать производительность исправленной по прохождению при большем лимите. Если режим CBM предусматривает оценку: ON_TRACK при подтверждении gate или конкретном новом доказательстве, NO_PROGRESS при повторении симптома без нового доказательства; если не предусматривает — NOT_EVALUATED. Не изменять машинный контракт FINAL. Этап 8 только после подтверждённого gate и отдельного применимого FINAL. Промежуточный merge, платные вызовы, CI/GHCR/VPS исключены.
