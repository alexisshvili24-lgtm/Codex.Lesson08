# task-10 — SQLite и недельное расписание (Git Recovery)

Проект project-05578ecb1c17. Ветка bridge/task-10. Base main bc3e30ad889b3d6910757f479d89acb22f2d5579 (принятый merge этапа 1). Предшествующий task-8 / PR #8, подтверждённый отчёт 70fc482aeab913ad61f5c79a0411fee1c91b67af. Разрешение GIT_RECOVERY 71470540-a3cc-447d-8f30-12a71402e69c. RECOVERY_AFTER_RUN=d263ff2c-06bd-45d1-ba53-9249bf2ca352; RECOVERY_SEQUENCE=75c43ebe02a743b589c1c375f8ce5b51; PR_NUMBER_FLOOR=9.
ТЗ docs/TZ.md; план docs/PLAN.md; docs/DATABASE.md, docs/LOGGING.md; долг docs/TECH_DEBT.md. Этап 2.

Task-8: RUN 68667b06-bde3-4095-9db8-b6f12244aa09, FINISHED_WITH_FAILURE / ON_TRACK / PUSHED, отчётный SHA 70fc482aeab913ad61f5c79a0411fee1c91b67af. 32/32 unittest runner и discovery, 8/8 API, telemetry regression, прямой HTTP, JSONL, безопасность приватных путей, append, startup/stop PASS; Python 3.14.10, FastAPI 0.165.1, Starlette 1.10.0, Uvicorn 0.55.0, tzdata 2026.6, opentelemetry-api 1.46.0 в разрешённом временном venv. Браузер 1440 PASS; 320×800 отмечен FAIL только из-за расположения composer ниже первого viewport, доступен обычной вертикальной прокруткой, горизонтального overflow нет. HTML/CSS/JS совпадали с принятым stage-0; §8.1 ТЗ разрешает естественный вертикальный поток, не требует всех зон на первом экране. Исторический FAIL не переписан; независимая оценка не выявила нарушения ТЗ. Владелец 4 декабря принял этап 1; PR #8 слит обычным merge bc3e30ad889b3d6910757f479d89acb22f2d5579, #6/7 закрыты GitHub как слитые, ancestry и ветки сохранены. Фактический Python ручного запуска отдельно не подтверждён; временный venv TESTER удалён. TD-01–TD-05 остаются на этапе 11.

Исходная реализация task-9: первое задание этапа 2 от принятого main bc3e30ad889b3d6910757f479d89acb22f2d5579, MANUAL_RESUME ae73dff5-95d6-4938-96a9-1e47fe02ebba. Слой SQLite через стандартный sqlite3, без новых зависимостей. Файл data/restaurant.sqlite3, изоляция тестов через LESSON08_DB_PATH и LESSON08_LOG_PATH. Версия схемы 1, STRICT и FK, три фиксированных стола, минимальная сущность dialogs для FK и будущей связи, reservations с ограничениями, частичным UNIQUE активного dialog_id и триггерами вместимости/пересечения/неизменности seed. Остальные таблицы §13 вводятся на своих этапах, финансовые суммы по существующему Decimal-контракту будущих usage_events, без float. Генератор детерминированный, 20 записей / 76 столико-часов из 252, 1 полнодневная, 1 одночасовая, остальные 2–6ч; разные дни/столы, единовременно максимум одна seed-бронь. Инициализация DDL/seed/version в BEGIN IMMEDIATE; повторный startup проверяет версию/целостность, не пересоздаёт. Неизвестная версия/непустая БД без версии — отказ без сброса. DELETE rollback journal, synchronous FULL, busy_timeout 3000 ms, FK включены и проверяются на каждом соединении. WAL пока не нужен для коротких транзакций и одного процесса, официальная документация https://www.sqlite.org/wal.html отмечает WAL-reset bug и исправления 3.51.3/3.44.6/3.50.7; фактическую версию SQLite проверяет TESTER. SQL audit через единый JSONL: запрос, параметры, результат/строки, длительность, ошибки, транзакции с общей корреляцией. При сбое записи не продолжать операцию; если commit уже завершён, не обещать rollback, сообщить о неопределённости. GET /api/schedule — только чтение дня, фильтр вместимости и интервал; UI читает фактические интервалы, без фальшивого fallback, защищён от запоздавших ответов. Демонстрационные диалоги/стоимости/параметры, модели и голос по-прежнему не реализованы; запись пользовательской брони и MCP не доступны. Часовые правила — отдельные чистые функции для следующих этапов; день Monday=0..Sunday=6; 24 только end; прошлое сегодня определяется по серверному времени Asia/Yekaterinburg, будущий одноимённый день задаётся offset=7. Не добавлять публичные write endpoints. ТЗ и реестр долга неизменны.


## 0. Recovery: обязательная изоляция тестовых артефактов

Task-9 / PR #9: исходный опубликованный коммит 758224f18d78e2fdc08ebed98dd227eb4dffeda9, RUN d263ff2c-06bd-45d1-ba53-9249bf2ca352. CBM сообщил GIT_COMMIT_FAILED: «Рабочее дерево содержит изменения за пределами отчётных материалов», установил техническую паузу. На GitHub head остался исходным, result.md и test-results отсутствуют, более поздних заданий нет. Результаты SQLite в task-9 не подтверждены и не используются как PASS/FAIL. 6 декабря владелец сообщил, что проблема устранена; CBM прислал GIT_RECOVERY с DELIVERY_ID 71470540-a3cc-447d-8f30-12a71402e69c, RECOVERY_AFTER_RUN=d263ff2c-06bd-45d1-ba53-9249bf2ca352, RECOVERY_SEQUENCE=75c43ebe02a743b589c1c375f8ce5b51, PR_NUMBER_FLOOR=9. Точный список посторонних локальных файлов и механизм устранения не получены. Task-10 — новая итерация этапа 2 от принятого main bc3e30ad889b3d6910757f479d89acb22f2d5579, который сохраняет подтверждённый итоговый SHA task-8 70fc482aeab913ad61f5c79a0411fee1c91b67af. Исходники реализации task-9 повторно включены из опубликованного авторского коммита после сверки diff; его задание, run.json, неопубликованные отчёты и локальные артефакты не переносятся. PR #9/ветка остаются неизменными и не являются действующим recovery-заданием. Схема, UI, SQL-аудит и зависимости не расширяются. Контракт нового задания и тест идентификаторов обновлены; 48 ожидаемых автотестов сохраняются. Дополнительный обязательный критерий — отсутствие любых новых файлов/изменений в worktree вне разрешённых отчётных материалов; все временные БД, журнал, venv, кэш и результаты вспомогательных команд — в отдельной временной папке вне worktree, Python -B/PYTHONDONTWRITEBYTECODE. Сверить реальные состояния до/после, не скрывать проблему в .gitignore и не удалять чужие файлы. Никаких Git-операций TESTER кроме read-only проверки.

Сначала выполнить read-only проверку из назначенного worktree:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```

До начала тестов ожидается чистое дерево (отдельно допустимы только уже существующие служебные отчётные материалы текущей попытки в разрешённом CBM каталоге, если Manager их создал; зафиксировать их список). Если есть изменения вне разрешённого каталога, не запускать затронутые проверки и не пытаться исправить состояние; сообщить точные безопасные относительные пути и статусы. Не считать ignored-файлы автоматически допустимыми, не изменять .gitignore и не выполнять git clean/reset/checkout/stash/add/commit/push.

Для всех тестовых процессов в каждой запускающей сессии, в том числе при штатном запросе разрешения, обеспечить одну новую выделенную временную папку вне worktree. Не использовать рабочие БД/логи и не запускать backend с путями по умолчанию. Папка в системном TEMP разрешена только для тестов текущей попытки; проверить фактическое расположение перед созданием. Пример начальной подготовки в одной PowerShell-сессии:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task10-"+[guid]::NewGuid())
$fullRoot = [System.IO.Path]::GetFullPath($testRoot)
$prefix = $worktree.TrimEnd('\','/') + [System.IO.Path]::DirectorySeparatorChar
if ($fullRoot.Equals($worktree,[System.StringComparison]::OrdinalIgnoreCase) -or $fullRoot.StartsWith($prefix,[System.StringComparison]::OrdinalIgnoreCase)) { throw "Temporary root is inside worktree" }
New-Item -ItemType Directory -Path $fullRoot -ErrorAction Stop | Out-Null
$env:LESSON08_DB_PATH = Join-Path $fullRoot "restaurant.sqlite3"
$env:LESSON08_LOG_PATH = Join-Path $fullRoot "events.jsonl"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPYCACHEPREFIX = Join-Path $fullRoot "pycache"
$env:TEMP = $fullRoot
$env:TMP = $fullRoot
$env:TMPDIR = $fullRoot
$env:PIP_CACHE_DIR = Join-Path $fullRoot "pip-cache"
Write-Output $fullRoot
```

Если необходимо создать разрешённый venv — только внутри выделенной временной папки, не в worktree. Перед запуском тестов и backend в фактически используемом интерпретаторе проверить эффективные пути. Передать переменные явно при запуске в другой разрешённой сессии; не предполагать наследование. Не выводить все переменные окружения, только эти несекретные пути и факт изоляции.
```powershell
python -B -c "from pathlib import Path; import os, tempfile, sys; from backend.config import Config, ROOT; c=Config.from_env(); root=ROOT.resolve(); p=[c.db_path.resolve(),c.log_path.resolve(),Path(tempfile.gettempdir()).resolve()]; assert all(not x.is_relative_to(root) for x in p), 'runtime path inside worktree'; assert os.environ.get('LESSON08_DB_PATH') and os.environ.get('LESSON08_LOG_PATH') and sys.dont_write_bytecode; print('ISOLATED',p)"
```

Проверка должна завершиться exit 0. Если зависимости/политика/путь не позволяют выполнить её, зафиксировать точный блокер, не запускать незащищённые проверки. Команды §1 выполняются только после preflight. Живой сервер §3 может использовать отдельный новый внешний временный каталог, но те же требования изоляции и preflight применяются к его сессии. HTTP probe, хеширование, вывод stdout/stderr и браузерные профили не создают файлов в worktree; промежуточный вывод записывать во временную папку или прямо в разрешённый каталог отчёта, а не в корень проекта. Не сохранять рабочие JSONL/БД и не копировать случайные файлы в отчёт.

После каждого основного блока и обязательно после остановки процессов, очистки только собственных внешних временных артефактов и подготовки отчётных материалов выполнить:
```powershell
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```

Сохранить вывод до/после в разрешённых test-results. После подготовки отчёта допустимы только result.md и разрешённые материалы test-results текущего task-10/attempt-01 по фактическому контракту CBM. Исходники, индекс, HEAD, предыдущие отчёты и прочие файлы неизменны. При обнаружении посторонних файлов — отдельно FAIL критерия чистоты, указать пути, шаг появления и тип артефакта, не удалять/скрывать неизвестное, не переносить отчёт на другой SHA, не подменять Git-публикацию. Действия при техническом сбое определяет CBM. Проверки продукта и чистоты дерева оцениваются раздельно.

## 1. Среда и автоматические проверки

Работать только в назначенном текущем worktree. Использовать фактически разрешённый проектный интерпретатор с requirements.txt; при согласованной установке отдельный временный venv вне worktree, не глобально, не изменять зависимости и не переиспользовать старый частично удалённый venv. Зафиксировать версии Python, SQLite из реально используемого sqlite3, прямые зависимости и pip check. Probe asyncio по предыдущим заданиям; при актуальном отказе Windows socketpair или loopback использовать только штатный минимальный запрос разрешения §7.1 codex.md, если политика допускает. Не обходить отказ. Указать фактический sqlite runtime, >=3.37, DELETE (не WAL), FK=1, synchronous=2, busy_timeout=3000. Сверить официальные сведения https://sqlite.org/changes.html и https://www.sqlite.org/wal.html (WAL-reset bug не применяется в DELETE); не менять SQLite самовольно.

```powershell
python --version
python -B -c "import sqlite3; print(sqlite3.sqlite_version)"
python -B -c "from importlib.metadata import version; print({x:version(x) for x in ('fastapi','uvicorn','tzdata')})"
python -B -m pip check
python -B tests/run_suite.py --probe --timeout 20
python -B tests/run_suite.py --case test_database --timeout 180
python -B tests/run_suite.py --timeout 240
python -B -m unittest discover -s tests -p "test_*.py" -v
```

Discovery ограничить 240 сек собственного процесса; сохранить exit code, stdout/stderr и реальные числа. Ожидается 48/48 (32 прежних + 16 новых), без skip/error/failure; если фактическое число другое, указать. Тесты используют только временные БД/логи; не заменять asserts или править исходники. Проверить 20 исходных строк, 76/252, 1 час и 12 часов по одной, 18 остальных 2–6, семь дней, три стола, отсутствие seed-пересечений, постоянство ID/данных при повторном initialize, SQLite version/PRAGMA и integrity/FK. Проверить UTC→Екатеринбург, воскресенье→понедельник, вторник→среда, прошлый час, будущий одноимённый день, truncation минут, 23–24 и отклонение неверных интервалов. Транзакции: same-table overlap, смежные границы, разные столы одновременно с seed, отменённый статус не блокирует, вместимость, FK, один активный dialog, неизменность seed, конкурентные писатели (одна запись/один конфликт), rollback и недоступный журнал, неизвестная версия и неверсионированная непустая БД не сбрасываются. Все тестовые пользовательские записи создаются только внутренними параметризованными SQL в изолированных тестах, нет реальной операции бронирования. Проверить полный SQL audit (запрос, params, строки/rowcount, duration, error, transaction и общая корреляция), недоступную БД не выдавать за свободное расписание. 

## 2. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor bc3e30ad889b3d6910757f479d89acb22f2d5579 HEAD
git merge-base --is-ancestor 70fc482aeab913ad61f5c79a0411fee1c91b67af HEAD
git diff --name-status bc3e30ad889b3d6910757f479d89acb22f2d5579 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 .bridge/tasks/task-8 docs/TZ.md docs/TECH_DEBT.md requirements.txt styles.css backend/journal.py backend/contracts.py backend/__main__.py tests/run_suite.py
git diff --name-status bc3e30ad889b3d6910757f479d89acb22f2d5579 HEAD
```

Ancestry exit 0; защищённый diff пуст, HEAD соответствует TASK_HEAD_SHA. Изменены только backend/config.py и main.py, добавлены database.py/schema.py/schedule.py, JS и минимальные текстовые/ARIA изменения HTML, .gitignore, README, docs/DATABASE.md, LOGGING, PLAN, память, test_backend/test_static_ui (только новый контракт stage=2/SQL lifecycle и один same-origin read API), test_database.py, task-10/task.md/run.json. CSS и прежние правила/отчёты неизменны. run.json strict UTF-8/JSON, task=10, branch bridge/task-10, worktree task-10, launch/stop наследуются от task-8: server python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C своего процесса. Проверить entrypoint, отсутствие опасных команд, неизменность прежних run.json; не требовать GUI Manager от TESTER.

## 3. Реальный backend и сохранение расписания

Изолированное окружение по §0, новая временная папка вне worktree, только собственные данные. Прежде чем выполнять пример в серверной сессии, выполнить подготовку §0 с новым внешним каталогом, установить пути, preflight и сохранить вывод; ниже используется уже проверенный $fullRoot. В сессии сервера:
```powershell
$testRoot = $fullRoot
Write-Output $testRoot
python -B -m backend --port 8768
```
Подставить фактический разрешённый интерпретатор, порт свободный; если занят — новый свободный, не завершать чужие процессы. Сохранять фактический root/порт. Другая разрешённая сессия:
```powershell
$baseUrl = 'http://127.0.0.1:8768'
Invoke-RestMethod "$baseUrl/api/health"
0..6 | ForEach-Object { Invoke-RestMethod "$baseUrl/api/schedule?weekday=$_" | ConvertTo-Json -Depth 10 }
Invoke-RestMethod "$baseUrl/api/schedule?weekday=0&guests=2&start_hour=18&end_hour=20" | ConvertTo-Json -Depth 10
Invoke-RestMethod "$baseUrl/api/schedule?weekday=4&guests=8" | ConvertTo-Json -Depth 10
```
Health stage=2, external_calls=false; все 7 дней, три столика каждый без фильтра, интервалы суммарно 76, выбран table_4 для понедельника 18–20 (table_2 занят весь день), пятница 8 гостей только table_10, 11 гостей пусто. Запросить weekday=7, инъекцию weekday=0%20OR%201=1, guests=0, start без end, конец раньше начала → 422; POST /api/schedule → 405; /data/restaurant.sqlite3 и прежние приватные пути → 404; /api/diagnostics/check и негативные HTTP статусы предыдущего task-8 повторить с синтетическими данными. SHA-256 трёх HTTP-ассетов соответствует текущему worktree, no-store. Не читать или изменять рабочую БД.

Сохранить семь JSON data объектов до/после обычной остановки собственного сервера и повторного запуска с тем же временным DB/log path. Сравнить расписание и ID исходных строк через подготовленные тесты; одинаковые данные, отсутствие повторных seed INSERT в журнале рестарта. JSONL parse всех строк: lifecycle, SQL request/response, BEGIN/COMMIT, schema_ready, HTTP request/response с общим operation_id, параметры и строки результата, UTC+05, неотрицательные duration, error code; нет статических событий и синтетического ключа. Ошибку старта журнала проверить на собственном временном каталоге как в task-8, отсутствие listener. Отдельно запустить с LESSON08_DB_PATH на собственный временный каталог, проверить отказ без listener и безопасную диагностическую запись sql error; не подменять данные. Остановить только свои серверы и подтвердить освобождение портов. Не добавлять тестовые файлы в worktree и не удалять чужие данные.

## 4. Реальный браузер

Свежий документ текущего URL, удостоверить origin/DOM/хеши. 1440×900: прежняя компоновка, иконки и скрытие контекста в Prompt/Settings; в первом учебном диалоге расписание среды из API, только столы 4 и 10, сравнить все занятые интервалы/доступность 18–20 и выбранный стол с HTTP JSON; заголовок/статус не утверждает создание брони. Перейти в «Большая компания»: пятница, только 10 мест, интервалы именно пятницы, без выбранного интервала/стола. Перейти в «Ужин на выходных»: имя, дня/расписания нет. Новый диалог пуст, расписание отсутствует; возврат к старому загружает его день; быстро переключаться между тремя, не допускать запоздавших данных чужого чата. Если доступен разрешённый способ смоделировать недоступный локальный backend, открыть страницу, остановить собственный сервер и переключить диалог: понятная ошибка расписания, отсутствие старых/fake свободных столов; затем перезапуск и повторное открытие диалога восстанавливают данные. Если инструмент недоступен, отдельно NOT_EXECUTED, не подменять статикой. На 320×800 проверить отсутствие горизонтального overflow и достижимость поля ввода, меню, расписания и кнопок обычной вертикальной прокруткой; не требовать всё в первом viewport (ТЗ §8.1, task-8 исторический FAIL сохранён). Клавиатурный фокус, безопасный вывод текста, loading/error/empty. Не запрашивать микрофон, не вводить ключи, не выполнять внешние запросы и платные действия; нет MCP, создания/отмены пользовательских броней, реальной модели. TD-01–TD-05 остаются на этапе 11, полный network audit не считать выполненным при отсутствии инструмента. При недоступности браузерных способов — конкретный NOT_EXECUTED.

## 5. Gate

Отдельно фиксировать все автотесты и фактическую SQLite-конфигурацию, seed/долговечность/транзакции/конкурентность/ограничения, SQL/HTTP JSONL, API/браузер, Git/run.json и безопасное завершение. PASS только по факту, FAIL — доказанное нарушение, NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — фактические новые подтверждения SQLite и расписания, не повтор прежних PASS. TESTER не пишет код, тесты, ТЗ и отчётные Git-коммиты; CBM публикует разрешённые материалы. Сохранить только безопасные тестовые выводы/сводки, не рабочую БД/секреты. Убрать только собственные временные артефакты после фиксации, при отказе не форсировать. Ручная приёмка владельца отдельно, этап 3 не начинать.
