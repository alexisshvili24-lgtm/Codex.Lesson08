# task-9 — SQLite и недельное расписание

Проект project-05578ecb1c17. Ветка bridge/task-9. Base main bc3e30ad889b3d6910757f479d89acb22f2d5579 (принятый merge этапа 1). Предшествующий task-8 / PR #8, подтверждённый отчёт 70fc482aeab913ad61f5c79a0411fee1c91b67af. Разрешение MANUAL_RESUME ae73dff5-95d6-4938-96a9-1e47fe02ebba.
ТЗ docs/TZ.md; план docs/PLAN.md; docs/DATABASE.md, docs/LOGGING.md; долг docs/TECH_DEBT.md. Этап 2.

Task-8: RUN 68667b06-bde3-4095-9db8-b6f12244aa09, FINISHED_WITH_FAILURE / ON_TRACK / PUSHED, отчётный SHA 70fc482aeab913ad61f5c79a0411fee1c91b67af. 32/32 unittest runner и discovery, 8/8 API, telemetry regression, прямой HTTP, JSONL, безопасность приватных путей, append, startup/stop PASS; Python 3.14.10, FastAPI 0.165.1, Starlette 1.10.0, Uvicorn 0.55.0, tzdata 2026.6, opentelemetry-api 1.46.0 в разрешённом временном venv. Браузер 1440 PASS; 320×800 отмечен FAIL только из-за расположения composer ниже первого viewport, доступен обычной вертикальной прокруткой, горизонтального overflow нет. HTML/CSS/JS совпадали с принятым stage-0; §8.1 ТЗ разрешает естественный вертикальный поток, не требует всех зон на первом экране. Исторический FAIL не переписан; независимая оценка не выявила нарушения ТЗ. Владелец 4 декабря принял этап 1; PR #8 слит обычным merge bc3e30ad889b3d6910757f479d89acb22f2d5579, #6/7 закрыты GitHub как слитые, ancestry и ветки сохранены. Фактический Python ручного запуска отдельно не подтверждён; временный venv TESTER удалён. TD-01–TD-05 остаются на этапе 11.

Task-9: первое задание этапа 2 от принятого main bc3e30ad889b3d6910757f479d89acb22f2d5579, MANUAL_RESUME ae73dff5-95d6-4938-96a9-1e47fe02ebba. Слой SQLite через стандартный sqlite3, без новых зависимостей. Файл data/restaurant.sqlite3, изоляция тестов через LESSON08_DB_PATH и LESSON08_LOG_PATH. Версия схемы 1, STRICT и FK, три фиксированных стола, минимальная сущность dialogs для FK и будущей связи, reservations с ограничениями, частичным UNIQUE активного dialog_id и триггерами вместимости/пересечения/неизменности seed. Остальные таблицы §13 вводятся на своих этапах, финансовые суммы по существующему Decimal-контракту будущих usage_events, без float. Генератор детерминированный, 20 записей / 76 столико-часов из 252, 1 полнодневная, 1 одночасовая, остальные 2–6ч; разные дни/столы, единовременно максимум одна seed-бронь. Инициализация DDL/seed/version в BEGIN IMMEDIATE; повторный startup проверяет версию/целостность, не пересоздаёт. Неизвестная версия/непустая БД без версии — отказ без сброса. DELETE rollback journal, synchronous FULL, busy_timeout 3000 ms, FK включены и проверяются на каждом соединении. WAL пока не нужен для коротких транзакций и одного процесса, официальная документация https://www.sqlite.org/wal.html отмечает WAL-reset bug и исправления 3.51.3/3.44.6/3.50.7; фактическую версию SQLite проверяет TESTER. SQL audit через единый JSONL: запрос, параметры, результат/строки, длительность, ошибки, транзакции с общей корреляцией. При сбое записи не продолжать операцию; если commit уже завершён, не обещать rollback, сообщить о неопределённости. GET /api/schedule — только чтение дня, фильтр вместимости и интервал; UI читает фактические интервалы, без фальшивого fallback, защищён от запоздавших ответов. Демонстрационные диалоги/стоимости/параметры, модели и голос по-прежнему не реализованы; запись пользовательской брони и MCP не доступны. Часовые правила — отдельные чистые функции для следующих этапов; день Monday=0..Sunday=6; 24 только end; прошлое сегодня определяется по серверному времени Asia/Yekaterinburg, будущий одноимённый день задаётся offset=7. Не добавлять публичные write endpoints. ТЗ и реестр долга неизменны.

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

Ancestry exit 0; защищённый diff пуст, HEAD соответствует TASK_HEAD_SHA. Изменены только backend/config.py и main.py, добавлены database.py/schema.py/schedule.py, JS и минимальные текстовые/ARIA изменения HTML, .gitignore, README, docs/DATABASE.md, LOGGING, PLAN, память, test_backend/test_static_ui (только новый контракт stage=2/SQL lifecycle и один same-origin read API), test_database.py, task-9/task.md/run.json. CSS и прежние правила/отчёты неизменны. run.json strict UTF-8/JSON, task=9, branch bridge/task-9, worktree task-9, launch/stop наследуются от task-8: server python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C своего процесса. Проверить entrypoint, отсутствие опасных команд, неизменность прежних run.json; не требовать GUI Manager от TESTER.

## 3. Реальный backend и сохранение расписания

Изолированное окружение, новая временная папка вне worktree, только собственные данные. В сессии сервера:
```powershell
$testRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task9-"+[guid]::NewGuid())
$env:LESSON08_DB_PATH = Join-Path $testRoot "restaurant.sqlite3"
$env:LESSON08_LOG_PATH = Join-Path $testRoot "events.jsonl"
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
Health stage=2, external_calls=false; все 7 дней, три столика каждый без фильтра, интервалы суммарно 76, выбран table_4 для понедельника 18–20 (table_2 занят весь день), пятница 8 гостей только table_10, 11 гостей пусто. Запросить day=7, инъекцию weekday=0%20OR%201=1, guests=0, start без end, конец раньше начала → 422; POST /api/schedule → 405; /data/restaurant.sqlite3 и прежние приватные пути → 404; /api/diagnostics/check и негативные HTTP статусы предыдущего task-8 повторить с синтетическими данными. SHA-256 трёх HTTP-ассетов соответствует текущему worktree, no-store. Не читать или изменять рабочую БД.

Сохранить семь JSON data объектов до/после обычной остановки собственного сервера и повторного запуска с тем же временным DB/log path. Сравнить расписание и ID исходных строк через подготовленные тесты; одинаковые данные, отсутствие повторных seed INSERT в журнале рестарта. JSONL parse всех строк: lifecycle, SQL request/response, BEGIN/COMMIT, schema_ready, HTTP request/response с общим operation_id, параметры и строки результата, UTC+05, неотрицательные duration, error code; нет статических событий и синтетического ключа. Ошибку старта журнала проверить на собственном временном каталоге как в task-8, отсутствие listener. Отдельно запустить с LESSON08_DB_PATH на собственный временный каталог, проверить отказ без listener и безопасную диагностическую запись sql error; не подменять данные. Остановить только свои серверы и подтвердить освобождение портов. Не добавлять тестовые файлы в worktree и не удалять чужие данные.

## 4. Реальный браузер

Свежий документ текущего URL, удостоверить origin/DOM/хеши. 1440×900: прежняя компоновка, иконки и скрытие контекста в Prompt/Settings; в первом учебном диалоге расписание среды из API, только столы 4 и 10, сравнить все занятые интервалы/доступность 18–20 и выбранный стол с HTTP JSON; заголовок/статус не утверждает создание брони. Перейти в «Большая компания»: пятница, только 10 мест, интервалы именно пятницы, без выбранного интервала/стола. Перейти в «Ужин на выходных»: имя, дня/расписания нет. Новый диалог пуст, расписание отсутствует; возврат к старому загружает его день; быстро переключаться между тремя, не допускать запоздавших данных чужого чата. Если доступен разрешённый способ смоделировать недоступный локальный backend, открыть страницу, остановить собственный сервер и переключить диалог: понятная ошибка расписания, отсутствие старых/fake свободных столов; затем перезапуск и повторное открытие диалога восстанавливают данные. Если инструмент недоступен, отдельно NOT_EXECUTED, не подменять статикой. На 320×800 проверить отсутствие горизонтального overflow и достижимость поля ввода, меню, расписания и кнопок обычной вертикальной прокруткой; не требовать всё в первом viewport (ТЗ §8.1, task-8 исторический FAIL сохранён). Клавиатурный фокус, безопасный вывод текста, loading/error/empty. Не запрашивать микрофон, не вводить ключи, не выполнять внешние запросы и платные действия; нет MCP, создания/отмены пользовательских броней, реальной модели. TD-01–TD-05 остаются на этапе 11, полный network audit не считать выполненным при отсутствии инструмента. При недоступности браузерных способов — конкретный NOT_EXECUTED.

## 5. Gate

Отдельно фиксировать все автотесты и фактическую SQLite-конфигурацию, seed/долговечность/транзакции/конкурентность/ограничения, SQL/HTTP JSONL, API/браузер, Git/run.json и безопасное завершение. PASS только по факту, FAIL — доказанное нарушение, NOT_EXECUTED — актуальное ограничение. Измеримое продвижение — фактические новые подтверждения SQLite и расписания, не повтор прежних PASS. TESTER не пишет код, тесты, ТЗ и отчётные Git-коммиты; CBM публикует разрешённые материалы. Сохранить только безопасные тестовые выводы/сводки, не рабочую БД/секреты. Убрать только собственные временные артефакты после фиксации, при отказе не форсировать. Ручная приёмка владельца отдельно, этап 3 не начинать.
