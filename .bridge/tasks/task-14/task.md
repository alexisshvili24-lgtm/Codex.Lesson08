# task-14 — стабильный интерфейс настроек, проверка подключения и выбор TTS

Проект project-05578ecb1c17; DELIVERY_ID=65b74b0d-6296-4198-9021-51bd394cedd0 (MANUAL_RESUME). Ветка bridge/task-14, base main f5557c895ef15007a38e9d153d935d13cba9f4b0. Источник ветки — подтверждённый CBM отчётный SHA task-13 96b1f4662d9d288f20170eae2157b293765e39fb (PR #13, RUN a7750c6f-acb3-4a62-9249-d7cd5c17eb6e).
Читать из закреплённой ревизии docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/SETTINGS.md, DATABASE.md, LOGGING.md, MCP.md и .bridge/tasks/task-13/task.md, result.md, все attempt-01. Этапы 0–3 приняты; этап 4 открыт.

Task-13 / PR #13: RUN a7750c6f-acb3-4a62-9249-d7cd5c17eb6e, FINISHED_OK / ON_TRACK / PUSHED. Авторский HEAD 84654b0d95dd1744d2b21e350afd98919059504f, подтверждённый итоговый SHA 96b1f4662d9d288f20170eae2157b293765e39fb. Прочитаны result.md и все десять логов attempt-01; отчётный коммит содержит только 11 допустимых файлов. 17/17 target (9.171 s), 81/81 runner (20.663 s), 81/81 discovery (20.962 s), без ошибок, skips и ResourceWarning. Lifetime regression PASS, исправление WinError 32 подтверждено. Python 3.14.10, SQLite 3.50.4, cryptography 51.0.1, MCP 1.30.0, pip check PASS. Windows Credential Manager — прежний synthetic PASS task-12, не новый PASS. Live HTTP/browser NOT_EXECUTED: timeout на loopback даже после разрешённого elevated retry; IAB/Edge timeout, Chrome headless не вернул DOM. Не подтверждать полноценную UI проверку этими результатами.

10.12.2026 ручная приёмка task-13: владелец открыл приложение и настройки; после перезапуска статус защищённого ключа сохранён. Скриншот показал 20,48 ₽ накопленного расхода по ключу, нулевые расходы STT/LLM/TTS приложения и timestamp 18:41:19 +05:00 — признак успешного получения метаданных Polza, не доказательство новых списаний, не полный сетевой аудит. Владелец сообщил: нажатие «Проверить подключение» мигает без видимого результата, обычный клик в password input блокирует редактирование/фокус, выбранный TTS немедленно возвращается в off. Приёмка НЕ пройдена. Источник выявлен статически: app.js querySelectorAll('[data-view]') включал #app-shell с data-view='chat'; bubbling каждого click вызывал openView и GET настроек, disabled/focus и повторную отрисовку сохранённых моделей. Статус проверки дополнительно был вынесен ниже расходов и перезаписывался чтением. Не переносить обязательный дефект в долг. Реальные ключи/полные логи владельца не получены.

Task-14 — коррекция интерфейса этапа 4 по MANUAL_RESUME DELIVERY_ID 65b74b0d-6296-4198-9021-51bd394cedd0. Источник новой ветки: подтверждённый report head task-13 96b1f4662d9d288f20170eae2157b293765e39fb, целевая base main f5557c895ef15007a38e9d153d935d13cba9f4b0. Scope навигации .pages button[data-view] (layout shell только CSS state); GET настроек только при входе/повторной попытке первоначальной загрузки, без bubbling reload. Поле ключа доступно после загрузки; независимые статусы key lifecycle, явного check и моделей рядом с кнопками; pending/success/error текстом, последняя успешная дата и пояснение расхода по ключу vs локального. Сохранять TTS draft до save, не затирать его при key/check; после неуспешной проверки не возвращать прежнюю сумму при независимом save модели; маска и очистка secret input сохранены. Backend, SQLite, зависимости, ТЗ, TD-01–TD-05 и правила CBM неизменны. Добавлены 3 Python статических/контрактных теста (84 ожидаемых всего), общие 8 JS сценариев с синтетическим API: реальный DOM в автономном HTML без loopback и Node DOM-model (без новых зависимостей, не браузер). Node — если доступен; baseline negative на старом app.js должен воспроизвести reload, затем новый пройти. Offline browser fixture с CSP connect-src none не подтверждает реальный HTTP/Polza; TESTER повторяет live browser при текущей доступности. Реальная ручная приёмка нужна, без повторного ввода ключа если тот же instance DB; новая worktree может иметь другую БД. Не переходить на этап 5, не устанавливать пакеты в постоянный runtime, не менять прежние отчёты.

TESTER не изменяет приложение, тесты, правила, постоянное окружение, Git или прежние отчёты. Не читать реальные ключи/рабочую БД и не выполнять Polza-запросы даже для проверки. Не начинать этап 5. Не устанавливать новые глобальные программы/Node/npm/browser или зависимости вне согласованной изолированной среды. Не обходить ограничения безопасности. Старые отчёты являются частью baseline.

## 0. Изоляция среды

Работать только в назначенном текущем worktree. До проверок, после каждого блока и после отчёта:
```powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
```
Исходное дерево чистое, допустимы только служебные отчётные материалы текущей попытки. В конце только result.md и разрешённые файлы .bridge/tasks/task-14/test-results/attempt-XX/ текущей попытки. Не чистить чужие файлы, не менять .gitignore и Git. CBM управляет Git-публикацией.

В PowerShell создать изолированный временный каталог вне worktree, подтвердить абсолютный путь и фактические переменные во всех сессиях, включая разрешённые elevated. Пример:
```powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("lesson08-task14-"+[guid]::NewGuid())))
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
Если dependencies не соответствуют requirements.txt, создать одноразовый venv вне worktree и установить именно объявленные зависимости с предусмотренным разрешением среды. Это не разрешение на глобальную установку, сторонние пакеты или изменение lesson08-runtime. Указать точный interpreter и фактические версии Python, SQLite, FastAPI/Uvicorn/tzdata/MCP/cryptography/AnyIO/Pydantic/Starlette, pip check. Если Windows socketpair/loopback блокируется, только штатный минимальный запрос разрешения §7.1 codex.md при допустимой политике. Не считать прошлый отказ действующим без проверки. Не выводить переменные окружения с секретами. Не читать реальный API-ключ, не использовать реальные данные. TESTER не делает даже metadata запрос Polza; обычные тесты используют injected transport.




## 1. Python regression

Существующий runner:
```powershell
& $py --version
& $py -B -m pip check
& $py -B tests/run_suite.py --probe --timeout 20
& $py -B tests/run_suite.py --case test_static_ui --timeout 60
& $py -B tests/run_suite.py --timeout 300
& $py -B -m unittest discover -s tests -p "test_*.py" -v
```
Ожидается 7/7 static (4 прежних + 3 новых) и 84/84 полный набор runner/discovery (81 прежний + 3), без skip/error/failure/ResourceWarning. Discovery ограничить 300 сек собственного процесса. Сохранить exit code, stdout/stderr и реальные числа. Новые тесты подтверждают scope навигации и отсутствие глобального [data-view], расположение aria-live статусов, подписи расхода и генерацию автономной страницы из текущих assets с CSP/без внешней сети, run.json. Сохранены все 17 тестов settings и 64 прежних. Credential Manager synthetic probe из task-12 остаётся прежним PASS, не новый; не повторять без причины при одинаковой среде и неизменном коде. Приложение использует те же dependencies.

## 2. JavaScript: воспроизведение и автономная проверка

Новый `tests/settings_ui_fixture.js` выполняет настоящие app.js обработчики с синтетическим fetch, не изменяя исходники. Два самостоятельных способа: реальный DOM в автономной HTML странице и Node DOM model без сторонних пакетов. Второй не является реальным браузером; оба не являются настоящим HTTP/Polza. Временный каталог из раздела 0; не публиковать generated HTML/JSON или browser profile в worktree; сохранить только безопасный итог/лог.

```powershell
$fixtureHtml = Join-Path $testRoot "settings-ui.html"
$fixtureTree = Join-Path $testRoot "settings-ui-dom.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
```

Команды создания — exit 0. Существующий Node (если доступен, проверить Get-Command node и node --version; требуется поддержка Object.hasOwn, BigInt, node:vm, URLSearchParams, optional chaining). Не устанавливать Node/npm/библиотеки. В Node выполнить сначала negative baseline из проверенного родителя: `git show` только чтение, вывод во временный путь, не менять checkout. 
```powershell
$oldApp = Join-Path $testRoot "task13-app.js"
git show 96b1f4662d9d288f20170eae2157b293765e39fb:app.js | Set-Content -LiteralPath $oldApp -Encoding utf8
node tests/run_settings_ui_node.js $fixtureTree $oldApp
node tests/run_settings_ui_node.js $fixtureTree
```
Ограничить каждый запуск 60 сек собственного процесса. Baseline ожидаемо exit 1 и `FAIL: ordinary key interaction reloaded settings` после начального сценария; не считать ожидаемый отрицательный контроль FAIL исправленного задания. Если старый код не воспроизводит ожидаемую причину, явно зафиксировать, не утверждать доказанность. Новый JS ожидаемо exit 0, восемь строк PASS. Node-эмуляция строится по актуальной HTML-структуре, поддерживает bubbling, focus и обработчики; это не browser DOM/рендеринг. Если Node отсутствует, NOT_EXECUTED; не скрывать и не устанавливать без разрешения. 

## 3. Автономный настоящий браузер (не требует loopback)

Открыть файл $fixtureHtml разрешённым существующим браузером/инструментом: содержит исходную разметку и точные тексты CSS и app.js, synthetic fetch, CSP connect-src 'none'. Нет внешних запросов/реального API/ключа/DB. TESTER выбирает разрешённый способ; если local file access запрещён политикой, не обходить её. В разрешённом headless браузере можно использовать новый внешний временный профиль, локальный file URI, штатные параметры headless, --dump-dom и bounded virtual time budget (например 10000 ms). Не использовать --no-sandbox, не менять защиту или системные профили; не завершать чужие процессы. Срок одного запуска 60 sec. Допустимо открыть автономный документ в разрешённом интерактивном браузере и прочитать результат в DOM. Проверить `pre#ui-regression-result[data-result="PASS"]` и восемь строк PASS. Отсутствие результата, пустой stdout или только exit 0 не PASS. При FAIL сохранить имя первого проваленного сценария и безопасную причину. Если не удаётся выполнить, конкретный NOT_EXECUTED.

Восемь общих сценариев:
- Вход в настройки: ровно один GET; поля доступны, кнопки без ключа disabled, нет автоматического check.
- Клик/focus/password input и ввод синтетического ключа не вызывают GET и не крадут фокус; один PUT, поле очищается, только маска.
- Клик/изменение TTS и обычный click на карточке: draft flash остаётся, backend off до явного Save, голос disabled.
- Явная проверка: pending видим рядом с кнопками, повтор заблокирован, только один POST, затем success + timestamp + 20,49 ₽ (из synthetic 20.485) и 0,00 ₽ локальных расходов. Не сбрасывать draft и результат обычным кликом.
- Save TTS и навигация: один PUT, сохранённый flash восстанавливается после повторного входа, все 4 choices сохраняются, ни одна не вызывает check, статус предыдущего подключения не исчезает.
- Ошибка модели сохраняет draft, provider failure и транспортный отказ выводят явную ошибку, устаревшая сумма скрыта и не восстанавливается независимым Save; повторная явная проверка восстанавливает success.
- Замена/удаление/re-add: очищать password и старую сумму, disable check/delete без ключа, recheck, переход в другой раздел очищает введённый секрет. Сохранённое значение не возвращается.
- Промпт/чат/новый диалог и schedule; ровно 6 заданных synthetic check POST всего, нет прочих внешних вызовов.
Сохранить отдельные результаты Node и настоящего автономного браузера; не подменять им live HTTP. Дополнительно визуально проверить расположение status рядом с кнопками, фокус, 1440×900/320×800, отсутствие горизонтального переполнения, читаемость error/success и клавиатуру при доступности; автоматическая DOM проверка не доказывает все визуальные свойства. Не включать в отчёт рабочие API keys/credentials, raw browser profiles или DOM с личными данными. 

## 4. Git/run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git merge-base --is-ancestor 96b1f4662d9d288f20170eae2157b293765e39fb HEAD
git merge-base --is-ancestor 6bb32c86dc06b3cf5bd9345f15074e311ebb2c91 HEAD
git diff --name-status f5557c895ef15007a38e9d153d935d13cba9f4b0 HEAD
git diff --name-status 96b1f4662d9d288f20170eae2157b293765e39fb HEAD
git diff --name-status 96b1f4662d9d288f20170eae2157b293765e39fb HEAD -- backend requirements.txt .bridge/rules .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 .bridge/tasks/task-7 .bridge/tasks/task-8 .bridge/tasks/task-9 .bridge/tasks/task-10 .bridge/tasks/task-11 .bridge/tasks/task-12 .bridge/tasks/task-13 docs/TZ.md docs/TECH_DEBT.md tests/test_settings.py tests/probe_credentials.py
```
HEAD совпадает с TASK_HEAD_SHA; ancestry exit 0; защищённый diff пуст. Изменения текущей итерации только app.js/index.html/styles.css, tests/test_static_ui.py, tests/settings_ui_fixture.js, tests/build_settings_ui_fixture.py, tests/run_settings_ui_node.js, docs/PLAN.md, docs/SETTINGS.md, .bridge/project_memory.md, .bridge/tasks/task-14/task.md и run.json (12 файлов). От main — накопленный код этапа 4, прежние отчёты task-12/13 и текущие исправления; не считать унаследованные файлы грязным деревом. Run JSON schema_version=1 task=14 branch=bridge/task-14 worktree=task-14; launch/stop идентичны task-13, python -B -m backend loopback 8768 readiness /api/health manual Ctrl+C. Все прежние run.json неизменны. Проверить отсутствие реальных секретов. Только собственные current attempt reports в конце.

## 5. Живой backend / browser регрессия

Повторить внешний isolation preflight в отдельной разрешённой сессии, запуск собственного сервера python -B -m backend --port 8768, при конфликте выбрать свободный, не завершать чужое. GET /api/health ready stage=4 external_calls=false provider_key_check_available=true; /api/settings 200, key_state absent, masked/null, TTS off, 4 choices, key_usage null; POST /api/settings/check {} без ключа -> 409, не provider; PUT invalid model/extra -> 422; Host/Origin чужой -> 403. GET/POST /mcp, /sse, /api/mcp, /api/reservations, /api/chat, /api/stt, /api/tts -> 404, личные файлы/DB/log/backend -> 404. GET /api/schedule на 7 днях, 20 seed, 76 часов, правильная вместимость, invalid query 422. GET /, CSS/JS 200, hashes локальных файлов совпадают, no-store. Listener только loopback собственного процесса, без нового публичного MCP. В живом сервере без fixture не сохранять ключ, не инициировать запрос Polza; verify no provider events/paid calls. При необходимости изолированный браузерный fixture может запустить create_app с MemorySource и fake transport, без изменения исходников; явным образом отмечать fixture вместо реального production provider. Проверять только согласованные локальные endpoints.

Browser: дополнительно проверить точные сценарии task-14 из автономной проверки на реально запущенном приложении с разрешённым синтетическим fixture. «Настройки» (интерфейс, маска отсутствующего/сохранённого ключа на fixture, disabled check/delete без ключа, save/replace/delete с synthetic key только в fixture, кнопки/статус ожидания/ошибки, TTS выбор, reload/restart persistence, voice disabled до этапа 10, суммы/unknown и no localStorage; отсутствие provider вызова без явной проверки, provider fixture error/ok), возврат «Промпт» и к диалогам, «Столик на среду», «Большая компания», новый/старый диалог. Клавиатура, видимый focus, 1440×900 и 320×800 без horizontal overflow, длинные значения, 200% zoom если доступно; реальные resource hashes и network trace если доступны. Не подменять отсутствие browser/loopback результатом ASGI, preview или статическим анализом. При отказе IAB/loopback оценить допустимые альтернативы, затем NOT_EXECUTED; не повторять бессмысленно и не обходить политику. Завершить собственный сервер Ctrl+C, подтвердить освобождение порта, очистить только идентифицированные временные артефакты. Сохранить безопасные наблюдения и финальный Git status.




## 6. Gate
PASS только фактически подтверждённых проверок; FAIL наблюдаемое нарушение; NOT_EXECUTED актуальное ограничение. Измеримое продвижение — исходный дефект воспроизводится baseline (где доступно), исправленные JS сценарии проходят, 84/84 Python, ручной gate ещё предстоит. Не выдавать Node модель за браузер или автономный fixture за реальный HTTP. При недоступности браузера ручная проверка владельцем обязательна. Повторно не выполнять real Polza в TESTER. Технический долг TD-01–TD-05 остаётся, обнаруженный UI дефект не отложен. Не начинать этап 5 и не сливать PR. 
