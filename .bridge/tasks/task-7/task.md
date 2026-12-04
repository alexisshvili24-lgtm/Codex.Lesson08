# task-7 — завершение API-тестов этапа 1

Проект: project-05578ecb1c17. Ветка: bridge/task-7. Base: main.
Подтверждённый итоговый head task-6 / PR #6: 32c79d574e037f98df0451f5b265f85d4bdc9880.
Актуальный main (включён вторым родителем): 22c867d9b73f83a2518619b9e11d836312b59189.
Разрешение NORMAL_RESULT 140c1c00-2fed-415b-a578-431a7c1b3412, RUN 75d7b76a-82f9-4c69-9eb5-7dea2956695b.
ТЗ: docs/TZ.md. План: docs/PLAN.md. Контракт: docs/LOGGING.md. Долг: docs/TECH_DEBT.md. Этап 1.

## Цель и границы

Task-6: RUN 75d7b76a-82f9-4c69-9eb5-7dea2956695b, FINISHED_OK / ON_TRACK / PUSHED, подтверждённый итоговый SHA 32c79d574e037f98df0451f5b265f85d4bdc9880. Python 3.14.10, FastAPI 0.165.1, uvicorn 0.55.0, tzdata 2026.6 в разрешённом временном venv, pip check PASS. В системном Python FastAPI отсутствовал; первоначальная ошибка импорта устранена только в тестовом окружении. 20/27 unittest PASS в отдельных запусках, семь API-кейсов NOT_EXECUTED: полный suite не завершился за 20 секунд, отдельный health-тест также завис; assert failure не наблюдался. Неподтверждённый тест нельзя считать успешным. Прямые HTTP 200/400/404/405/413/415/422, браузер 1440/320, SHA-256 ресурсов, защита файлов, JSONL append/lifecycle/корреляция, отказ startup при недоступном журнале, освобождение портов — PASS. Остаток временного venv не удалён из-за Access Denied на .pyd; не пытаться удалять прежние/неизвестные файлы или процессы. Причина зависания точно не установлена: возможны преждевременный http.disconnect в самописном ASGI-транспорте, async test runner и ограничения Windows/sandbox. Реальный backend не демонстрировал зависания; исправлять его вслепую не будем. Этап 1 не принят; 7 API-тестов не отложены в долг.

Исправлена тестовая инфраструктура, а не работающий сервер: ASGI receive больше не выдаёт ложный disconnect до последней части ответа, используется обычный asyncio.run(debug=False) вместо IsolatedAsyncioTestCase, запросы и тесты имеют ограничение времени; отдельный runner выводит фазу, стек и завершает только собственный процесс при жёстком deadline. Добавлены два теста транспорта (disconnect после полного ответа, зависший ответ диагностируется) и один контракт task-7. Все семь API-кейсов и прежние проверки сохранены с их исходными утверждениями, новых зависимостей нет. Это проверяемая гипотеза исправления тестового стенда, не установленная первопричина.

Относительно main накоплены материалы task-6 и его отчёт. Относительно подтверждённого head task-6 изменены tests/test_backend.py, добавлен tests/run_suite.py, актуализированы PLAN и память, добавлены task-7/task.md и run.json. Семь файлов .bridge/rules/ включены без редакции из опубликованного main 1.6. Остальной backend, UI, зависимости, ТЗ, LOGGING, TECH_DEBT, прежние тесты, задания и отчёты неизменны. Только новое назначенное worktree. TESTER не меняет код, тесты, документы и Git; публикация CBM. Без SQLite, MCP приложения, внешних API, аудио, CI/контейнеров.

## 1. Среда и локализация зависания

Использовать существующую разрешённую проектную среду или временный изолированный venv **вне worktree** только если установка согласована и допускается текущей политикой. Не устанавливать глобально, не использовать частично удалённый venv task-6. Проверить реальный интерпретатор, Python и версии fastapi/uvicorn/tzdata по requirements.txt, pip check. Во всех командах использовать именно этот интерпретатор; ниже python — подтверждённый интерпретатор, при необходимости подставить полный путь временного venv. Не выводить секреты или все переменные окружения.

```powershell
python --version
python -B -c "from importlib.metadata import version; print({x:version(x) for x in ('fastapi','uvicorn','tzdata')})"
python -B -m pip check
python -B tests/run_suite.py --probe --timeout 20
python -B tests/run_suite.py --case test_backend.TransportTests --timeout 45
python -B tests/run_suite.py --case test_backend.APITests.test_credentials_in_query_and_headers --timeout 45
python -B tests/run_suite.py --case test_backend.APITests.test_health_and_json_audit --timeout 45
python -B tests/run_suite.py --case test_backend.APITests --timeout 120
python -B tests/run_suite.py --timeout 150
```

Probe должен показать before asyncio.run → event loop entered → task scheduling completed → asyncio.run returned, exit 0. 2/2 TransportTests, обе целевые проверки по одной, затем 7/7 API и 30/30 полный suite, без skip/error/failure, exit 0. Runner сам ограничивает длительность процесса, не требуется обрывать его через прежние 20 секунд. Сохранять stdout/stderr и exit code; отличать зависание при создании/закрытии loop, загрузке suite, ожидании ответа, синхронном I/O и другую ошибку по фактическому traceback. Не удалять assertions, не изменять политику asyncio глобально и не замещать результаты живыми HTTP-проверками. При ошибке/тайм-ауте показать конкретный case и последнюю фазу. Если обнаружен отказ песочницы или локального socket/loopback, использовать только штатный минимальный запрос разрешения при допустимости действующей политикой и §7.1 codex.md; запросить разрешение на конкретную необходимую проверку, не обходить отказ. Повторить не более одного раза в таком разрешённом окружении, если диагностика обосновывает попытку. Если причина не локализована — зафиксировать неопределённость. Не объявлять тест успешным только потому, что его прямой HTTP-эквивалент прошёл.

Дополнительно выполнить штатный discovery (без замены обязательных проверок) с ограничением срока своего процесса:
```powershell
python -B -m unittest discover -s tests -p "test_*.py" -v
```
Ожидается те же 30/30. Если недоступен именно этот способ запуска, зафиксировать различие с подготовленным runner, фактический traceback/ограничение. Отдельно проверить результаты семи API-кейсов: health/audit correlation; invalid JSON/size/media/schema/route/method; безопасное 500 с координатами; статические ресурсы и запрет доступа к репозиторию; 503 до вызова обработчика/startup failure; 503 после сбоя записи результата; маскирование синтетических query/header credentials.

## 2. Сохранность Git и run.json

```powershell
git rev-parse HEAD
git merge-base --is-ancestor 32c79d574e037f98df0451f5b265f85d4bdc9880 HEAD
git merge-base --is-ancestor 22c867d9b73f83a2518619b9e11d836312b59189 HEAD
git diff --name-status 32c79d574e037f98df0451f5b265f85d4bdc9880 HEAD -- backend index.html styles.css app.js requirements.txt README.md .gitignore docs/TZ.md docs/LOGGING.md docs/TECH_DEBT.md .bridge/project_context.json .bridge/tasks/task-1 .bridge/tasks/task-2 .bridge/tasks/task-3 .bridge/tasks/task-4 .bridge/tasks/task-5 .bridge/tasks/task-6 tests/test_static_ui.py tests/test_task2_contract.py tests/test_task4_contract.py tests/serve_ui_preview.py tests/test_preview_contract.py
git diff --name-status 22c867d9b73f83a2518619b9e11d836312b59189 HEAD -- .bridge/rules .bridge/project_context.json
git diff --name-status 32c79d574e037f98df0451f5b265f85d4bdc9880 HEAD
git diff --name-status 22c867d9b73f83a2518619b9e11d836312b59189 HEAD
```
Ancestry exit 0, HEAD соответствует TASK_HEAD_SHA, защищённые diff пустые. Diff от task-6: семь правил из main плюс шесть перечисленных файлов текущей итерации. Diff от main — накопленный этап 1 и история task-6. run.json strict UTF-8/JSON, task 7, branch bridge/task-7, worktree task-7, launch и stop неизменны относительно task-6: server python -B -m backend, loopback 8768, readiness /api/health, manual Ctrl+C только собственному процессу. Проверить файлы и отсутствие опасных команд; прежние run.json неизменны. Не требовать GUI Manager от TESTER. Не утверждать, что системный python владельца уже содержит зависимости: в task-6 их не было, venv TESTER временный. Сообщить фактическую доступность и ограничения запуска, необходимые для ручной приёмки; не устанавливать пакеты в Manager или системное окружение, не создавать постоянную среду в worktree. 

## 3. Регрессия реального сервера и журнала

Повторить подготовленные команды и сценарии §3 исторического task-6/task.md (текущая проверка выполняется только в новом назначенном worktree; идентификаторы временных каталогов — новые, например lesson08-task7-<guid>). Собственный локальный процесс, синтетические данные и отдельный временный JSONL вне worktree, не трогать старые venv/логи. Проверить HTTP 200, 400, 404, 405, 413, 415, 422, SHA-256 всех трёх HTTP-ресурсов, no-store, запрет доступа к журналу, .git, ТЗ и backend, запуск/остановку и освобождение портов. Проверить журнал не только на health, но и на отрицательных запросах: безопасные тела/status/code, общая корреляция request/response, duration, error level, +05:00, отсутствие статических ресурсов и секретов; при повторном старте append сохраняет предыдущие строки. Отдельно startup failure с путём журнала на свой временный каталог, CRITICAL JOURNAL_UNAVAILABLE и отсутствие listener. 500 и 503 после ошибки записи проверять семью подготовленными изолированными API-кейсами, не добавлять публичные fault endpoints. Ручная приёмка владельца через CBM отдельно.

В реальном разрешённом браузере свежая версия с текущего URL: сверить фактическую идентичность HTML/CSS/JS (независимое HTTP сравнение байтов и текущий origin/DOM), проверить три колонки 1440 и адаптивность 320, контекст скрывается в настройках/промпте и возвращается в чат, иконки mic/send, новый диалог, синтетический ввод и демо-отправку, ошибку LLM, JSON /api/health. Оценить доступные инструменты по текущим правилам, не обходить ограничения, не захватывать системный ввод. TD-01–TD-05 остаются на этапе 11, не выдавать отсутствие полного сетевого инструмента за PASS. Остановить только свои процессы; убрать только свои временные артефакты после тестов, при отказе доступа не пытаться принудительно удалять, зафиксировать. Не публиковать реальные журналы/секреты; безопасные тестовые выборки и traceback разрешены.

## 4. Gate

PASS — конкретная проверка успешно завершена, FAIL — доказанное нарушение, NOT_EXECUTED — актуальное ограничение. Отдельно отметить probe, 2 transport, 7 API, полный suite 30, штатный discovery, Git/run.json, реальный HTTP/JSONL/browser, startup/stop и безопасность. Наблюдаемый прогресс — новые достоверные результаты семи ранее незавершённых тестов и устранение неопределённости зависания, не повтор только прежних PASS. При timeout сохранить стек и фазу, не скрывать проблему в техдолге. Владелец отдельно принимает этап 1; этап 2 не начинать. CBM публикует только предусмотренные отчёты.
