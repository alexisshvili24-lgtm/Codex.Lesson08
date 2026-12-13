# Task-29 — этап 10: TTS adapter, безопасное аудио и финансовый учёт

Task-28 / PR #28: RUN ddd3fe51-bca4-4ec7-8f84-f48a0cc982be, FINISHED_OK / NOT_EVALUATED / PUSHED (в result.md содержательная оценка ON_TRACK). Авторский HEAD 20b53b52dd1b885cf713875dd986bc9e076be56e, подтверждённый итоговый SHA 5d465b3dda8b7757efa45f07385967fbb2a72717; report-only commit. result.md, все десять опубликованных логов и три diagnostic файла прочитаны. Node 27/27, оба builder, Git/run.json PASS; 15/15 затронутых Python контрактов по отчёту, из них preview 4/4 и task4 4/4 с отдельными логами, static 7/7 только в сводке (01-static-ui.log не опубликован). В task-29 full runner/discovery повторно подтвердят static. Live HTTP: первые ошибочные ожидания тестового ввода/формата стоимости исправлены, итоговые корректные 409/422/403/415, zero turns/cost, assets SHA/no-store, private paths 404, no audio files, listener free. Два поздних общего regex FAIL в проверке payload сохранены; отдельный 06-audio-log-boundary подтверждает по точным полям request.body только omitted,size_bytes,mime, отсутствуют RIFF, исходный тестовый текст и matching Base64. Backend не изменялся относительно task-27, где та же граница 21/21 PASS и 9/9 STT, 147/147 оба полных набора. Признаков утечки не подтверждено; не переписываем исходные FAIL, повторяем точную структурную проверку в новой итерации. PARTIAL_REPORT SAFE только для реального браузера и реальных STT/микрофона NOT_EXECUTED; текущий браузерный инвентарь без viewport/zoom, новой попытки не было. Автоматический gate этапа 9 принят на основании совокупности результатов, ручная приёмка остаётся этапом 11.

Task-29 — первая итерация этапа 10: внутренний TTS adapter, проверка протокола и учёта. NORMAL_RESULT DELIVERY_ID 09cc4293-615b-40e8-80c7-037f40c7a4e9; источник 5d465b3dda8b7757efa45f07385967fbb2a72717, base main 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473. Сверены 14.12.2026 каталог https://polza.ai/collections/tts, карточки https://polza.ai/models/google/gemini-3.8-flash-tts, https://polza.ai/models/google/gemini-3.8-flash-lite-tts, https://polza.ai/models/microsoft/mai-voice-2-flash и https://polza.ai/docs/api-reference/audio/speech: ID всех трёх моделей присутствуют; POST /api/v1/audio/speech, input до 5000, voice, response_format mp3, документированный JSON audio Base64, contentType, model, duration, usage.cost_rub. Каталог показывает также скачивание аудио; принимаем ограниченный binary MP3/WAV, без выдуманной цены или подтверждения фактической модели для binary. Не переносим OpenAI speed/instructions на другие модели. Документация Polza по допустимым voice для Gemini/MAI неполна (таблица описывает OpenAI/ElevenLabs, каталог пример flash alloy, lite карточка описывает ту же схему). Microsoft https://learn.microsoft.com/en-us/azure/ai-services/speech-service/language-support документирует native ru-RU-Masha:MAI-Voice-2-Flash и ru-RU-Lev:MAI-Voice-2-Flash; это кандидаты, не подтверждённые Polza. Внутренний model-specific candidate registry не объявляется проверенным списком голосов и пока не подключён к настройкам/публичному UI. Синтетически проверяем запрос/ответ/учёт всех трёх моделей; реальные mapping/формат/стоимость только владелец на этапе 11. Не отправлять реальный запрос в TESTER. Адаптер читает только завершённую текущую reply_text из SQLite, off без ключа, общий model lock, текущий ключ/назначение перед каждой попыткой, durable usage row до отправки, одна транспортная повторная попытка, запрет повторной TTS для того же turn_id в т.ч. после рестарта, exact Decimal либо unknown, аудио только память, лимиты 5000 символов/8 MiB decoded/12 MiB response/90 s attempt, никаких raw/Base64 в журнале; допускается только безопасный мета-контекст с явной причиной omission. Не изменять схему или зависимости. В этой итерации нет HTTP/LLM/UI подключения TTS, прежний stage 9 health и voice disabled сохраняются. После проверки адаптера в том же этапе 10 подключить настройку голоса, минимальную согласованную миграцию при необходимости, озвучивание после завершённого turn, отображение текста и стоимости, ошибки и release/playback lifecycle. Не объявлять этап 10 завершённым после Task-29. A-05–A-11/TD-01–TD-05 остаются OPEN.

Читать закреплённые docs/TZ.md, docs/PLAN.md, docs/TECH_DEBT.md, .bridge/project_memory.md, docs/CHAT.md, .bridge/tasks/task-28/task.md/result.md. TESTER только исполняет готовые проверки. Не изменять приложение, тесты, Git, CBM, защиту, зависимости или рабочие данные. Не использовать ключи, настоящий микрофон, аудио пользователя, реальные внешние вызовы. tests/test_tts.py использует строго синтетическую подмену транспорта.

## 0. Закреплённая ревизия, среда, приватность

Работать только в текущем назначенном worktree. До тестов, после каждого блока и после отчёта сверить HEAD и чистоту (tracked/staged/untracked/ignored); не изменять Git. Точное имя дерева даёт CBM, не выводить его из номера task. Все Python-команды используют согласованный постоянный lesson08-test-runtime, тот же Python 3.14.10 и pins, что в Task-21. Не запускать системный Python, runtime приложения, pip install, новый venv. Не переключать среду без проверки.

Перед каждым независимым процессом создать свежий временный корень вне worktree, в той же разрешённой локальной среде. Пример для одной PowerShell-сессии:

~~~powershell
$worktree = (Resolve-Path '.').Path
$testRoot = [System.IO.Path]::GetFullPath((Join-Path ([System.IO.Path]::GetTempPath()) ("l29-"+[guid]::NewGuid())))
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

## 1. Git и run.json

~~~powershell
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all --ignored=matching
git diff --name-status HEAD
git diff --cached --name-status
git merge-base --is-ancestor 0f2e95ad416f1c90e9c6f0d34c34bb7e57fa2473 HEAD
git merge-base --is-ancestor 5d465b3dda8b7757efa45f07385967fbb2a72717 HEAD
git diff --name-status 5d465b3dda8b7757efa45f07385967fbb2a72717 HEAD
git diff --name-status 5d465b3dda8b7757efa45f07385967fbb2a72717 HEAD -- .bridge/rules .bridge/project_context.json .bridge/tasks/task-28 docs/TZ.md docs/TECH_DEBT.md docs/CHAT.md requirements.txt backend/schema.py backend/database.py backend/main.py backend/dialog_agent.py app.js index.html styles.css
~~~

HEAD=TASK_HEAD_SHA, оба ancestry exit 0. Последний diff пуст. Изменения только backend/tts.py, backend/settings.py, tests/test_tts.py, tests/test_static_ui.py, docs/PLAN.md, .bridge/project_memory.md, task-29/task.md и run.json. Относительно main — накопленная цепочка с сохранением прежних заданий/run/results/test-results/diagnostics. До тестов дерево чистое, после только разрешённые материалы попытки. run.json schema 1, task/branch/worktree 29, launch/stop точно наследуют task-28, backend/__main__.py доступен, проверка StaticContract.test_offline_ui_fixture_contract плюс отдельная read-only проверка JSON. Не запускать GUI CBM.

## 2. Автоматические тесты

В каждом свежем TEMP, ISOLATED=True; без внешней сети.

~~~powershell
& $py -B tests/run_suite.py --case test_tts --timings --timeout 120
& $py -B tests/run_suite.py --timings --timeout 600
& $py -B -m unittest discover -s tests -p "test_*.py" -v
~~~

Ожидается target TTS 11/11, полный runner и discovery 158/158 каждый, exit 0 без failures/errors/skips; для runner уникальные пары timing. Целевые тесты проверяют: три выбранные модели и точный сохранённый reply_text; off без ключа и расходов; ошибочный голос/отсутствие ключа/pending turn; binary MP3 и unknown, JSON exact Decimal и units; ошибки формата/модели/аудио с сохранением текста и стоимости; явный HTTP отказ без повторов; один transport retry и две durable попытки; replay после restart и старая реплика; shared lock и journal failure до запроса; cancellation, response limit, reflected secret; границы текста и candidate voice. Не выдавать синтетический контейнер за реальное воспроизведение. Сохранить результат с фактическим exit, временем, полными безопасными per-case строками, включая отсутствовавший отдельный static 7/7 в Task-28. Использовать захват task-24 §2, как в task-27; сохранить вывод до завершения каждого tool-сеанса, свежий TEMP для каждого, outer deadline 630 s только для получения runner watchdog; discovery 600 s. Никаких слепых повторов, дальнейшего повышения timeout или отключения fsync/audit. Зафиксировать причины FAIL с безопасным стеком. Не публиковать raw audio, Base64, реальные логи/БД и секреты.

## 3. UI и сохранение голосового/текстового режима

~~~powershell
$fixtureHtml=Join-Path $testRoot "stage10-adapter-ui.html"
$fixtureTree=Join-Path $testRoot "stage10-adapter-ui.json"
& $py -B tests/build_settings_ui_fixture.py --output $fixtureHtml
& $py -B tests/build_settings_ui_fixture.py --format dom-json --output $fixtureTree
node --version
node tests/run_settings_ui_node.js $fixtureTree
~~~

Ожидается 27/27, оба builder и Node exit 0. Сохранить все 27 имён/статусов. UI остаётся проверенным этапом 9; голос TTS пока disabled, нет нового HTTP метода TTS. Прежние ввод, STT, настройки, поток, MCP, расходы, журнал, отмена и повторная бронь работоспособны. При текущей доступности разрешённого изолированного браузера выполнить тот же offline fixture без реальных устройств и проверить фокус, длинный текст, 1440/320 и zoom 200%. Выбор доступного разрешённого инструмента за TESTER; если один аспект недоступен, проверить другие доступные и указать конкретный NOT_EXECUTED. Не использовать пользовательский профиль, системный ввод, прокси/туннели и новые установки. Не считать DOM-model настоящим браузером.

## 4. Live HTTP и точная граница аудио без ключа

Свежий TEMP, свободный loopback 8768, только собственный backend через утверждённый Python -B -m backend. GET health остаётся stage 9/stt_api_available true/external_calls false; отсутствие ключа, SHA/no-store index.html/app.js/styles.css, UI этап 9. Повторить no-key STT Task-28 §4 с валидной синтетической RIFF-сигнатурой и 409 KEY_MISSING, неверным MIME 415, пустым/неверным контейнером 422, лишним query 422, foreign Host/Origin 403, диалог без реплик/расходов, приватные пути 404. При проверке расходов сравнивать фактический Decimal, не строковое представление. Для аудио HTTP аудит читать JSONL как JSON-объекты, проверить только события запроса STT: request.body имеет точно omitted,size_bytes,mime, omitted=audio_bytes, размер и MIME соответствуют отправленному фрагменту. Отдельно искать точные уникальные тестовые байты RIFF и malformed payload и их точный Base64 в файле; не использовать общий regex по словам audio/size/metadata. Не публиковать сам JSONL или аудио. Нет аудиофайлов. Проверить, что /api/dialogs/tts не является новым доступным методом (404, никаких расходов/запросов). Остановить только собственный процесс, подтвердить освобождение listener. При отказе разрешённого loopback — NOT_EXECUTED, не обходить.

## 5. Gate

Task-29 PASS при 11/11 target, 158/158 оба полных набора, 27/27 Node, builder/run.json/ancestry PASS, live HTTP подтверждён либо конкретно недоступен разрешённому инструменту, отсутствие блокирующих дефектов. Реальный Polza, действительная совместимость голосов, playback и реальные расходы NOT_EXECUTED; внутренняя реализация не является готовым пользовательским TTS. Следующая разрешённая итерация этапа 10 — подключение адаптера к новому завершённому turn, настройка голосов/выключения и безопасное воспроизведение без повторного STT/LLM, повторная проверка автоматического gate. Не переходить к этапу 11 до подтверждения функциональной интеграции; реальные проверки остаются на этапе 11, без промежуточного merge, CI/GHCR/VPS и платных вызовов. Формальный progress_status по режиму CBM, не изменять машинный контракт FINAL.
