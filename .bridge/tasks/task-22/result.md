# Результат TESTER — Task-22

## Основание и среда

Проверка выполнена в назначенном дереве на закреплённом HEAD `28e07a1b8db2225e0f7e47fa4a145c9064bba7c9`. Прочитаны закреплённые правила TESTER, task-22, project context, актуальные ТЗ/план/технический долг/память/история проекта и материалы task-21, перечисленные заданием.

Python использовался только из согласованного `lesson08-test-runtime`: 3.14.10, SQLite 3.50.4; pins совпали, импорты прошли, `pip check` сообщил `No broken requirements found`. Для каждого Python-прогона создавался свежий временный корень вне worktree; проверка приложения подтвердила `ISOLATED=True`. Использован обычный sandbox-режим. Синтетический I/O тест не имеет порога PASS: 30 write/flush/fsync операций по 256 байт, медиана 3.132 мс, максимум 5.853 мс, всего 101.130 мс; процесс 0.513 с.

## Проверки

| Проверка | Статус | Наблюдение |
|---|---|---|
| Закреплённая среда и изоляция | PASS | Python 3.14.10, SQLite 3.50.4, зависимости совпали с pins, импорты и `pip check` успешны; временные пути изолированы. |
| Синтетический I/O | PASS | 30 операций завершены; результат диагностический, без критерия производительности. |
| Runner probe | PASS | `tests/run_suite.py --probe --timeout 20`, exit 0, процесс 0.914 с. |
| MCP: недоступная БД | PASS | Изолированный целевой кейс, 1/1; тест 1.018 с, процесс 5.103 с. |
| MCP: SDK handshake/discovery | PASS | Изолированный целевой кейс, 1/1; тест 1.067 с, процесс 4.991 с. |
| Полный Python runner с timing | FAIL | `tests/run_suite.py --timings --timeout 300` завершился watchdog timeout через 301.021 с (exit 1), при 134 обнаруженных кейсах. Было 96 `TIMING_START` и 95 `TIMING_END`; последним начатым без `TIMING_END` оказался `test_mcp.MCPTests.test_selected_table_change_requires_confirmation`. Стек watchdog: `backend/journal.py:117 write` → `backend/database.py:30 event` → `:38 execute` → `:130 initialize` → `tests/test_mcp.py:43 setUp`. В журнале 94 стандартные строки `... ok`; ещё один завершённый timing-кейс `test_database.DatabaseTests.test_journal_failure_prevents_write` завершился `TIMING_END` после диагностического JSON-лога, без стандартной строки статуса. Сводка 134/134 не получена. |
| Независимый unittest discovery | FAIL | `python -B -m unittest discover -s tests -p "test_*.py" -v` остановлен внешним лимитом после 300.894 с. 89 завершённых `ok`; последним начатым, но не завершившимся был `test_mcp.MCPTests.test_database_unavailable_is_error_not_free_schedule`. Сводки полного набора нет. |
| Локализация модуля MCP | PASS | Единственный разрешённый локализующий прогон после тайм-аутов: `tests/run_suite.py --case test_mcp --timings --timeout 180`; 16/16, 23.439 с, exit 0. В том числе кейсы БД и SDK прошли; `test_selected_table_change_requires_confirmation` прошёл за 1.444 с. Это не заменяет полный gate. |
| Node DOM UI-регрессия | PASS | Оба fixture builder завершились, Node 24.24.0, 17/17 сценариев, exit 0. Проверены, в частности, сохранённая отмена при ошибке финального ответа и повторная бронь. Это DOM-модель, не браузер. |
| run.json: существующий offline contract | PASS | `tests/run_suite.py --case test_static_ui.StaticContract.test_offline_ui_fixture_contract --timings --timeout 90`, 1/1, exit 0. Дополнительная проверка условий run.json задания: строгий JSON, task/branch/worktree, launch/stop наследуются от task-21, рабочая директория и entry point существуют. |
| Прямой вызов unittest контракта | NOT_EXECUTED | Первый диагностический вызов напрямую из корня не загрузил `build_settings_ui_fixture` из-за отсутствующего в этом способе запуска пути `tests` в `sys.path`; assertion метода не выполнялся. Тот же контракт затем успешно проверен штатным runner (предыдущая строка). Файл лога содержит эту ошибку вызова, не дефект приложения. |
| Git HEAD, ancestry и сохранность | PASS | HEAD совпал с закреплённым SHA; обе проверки ancestry завершились кодом 0; защищённый diff, tracked diff и staged diff пусты. До тестов дерево было чистым; после — только разрешённые 12 файлов логов текущей попытки. |
| Настоящий браузерный UI | NOT_EXECUTED | В назначенном runtime нет Playwright/Puppeteer и browser executable в PATH. Доступный компьютерный UI-путь потребовал бы системного ввода, не разрешённого заданием. UI-сценарий не подменялся DOM-моделью. |
| Реальные вызовы Polza | NOT_EXECUTED | Не запускались: нет разрешённых реальных ключей/платных запросов; это ограничение явно задано task-22. |

## Разбор длительности

Текущие два тайм-аута произошли на разных MCP setup-кейсах. В полном runner один тест завис в `database.initialize` на записи журнала; в discovery остановка произошла при setup другого теста. Оба целевых кейса прошли изолированно, а весь `test_mcp` прошёл отдельно. Синтетические fsync-записи были быстрыми, но такой замер не доказывает отсутствие эпизодической задержки хранилища.

В завершившейся части полного runner десять наибольших зарегистрированных длительностей (это только первые завершённые кейсы, не рейтинг полного набора): 17.630, 14.160, 13.570, 11.790, 10.580, 10.440, 10.410, 10.160, 9.510 и 8.680 с. Для сравнения, исторический task-20 сообщил 100.419/99.103 с на полный набор 134 теста. У task-21 прежние прогоны также истекали по 300 секунд, но на иных последних кейсах. Наблюдения не устанавливают конкретную первопричину и не подтверждают отдельный дефект SQLite, MCP или fsync; повторять полный набор вслепую не следует.

## Вывод и продвижение

Автоматический gate этапа 7 **не пройден**: обязательные 134/134 runner и 134/134 discovery не подтверждены. Частичные PASS и локализующий прогон не эквивалентны полному gate; переход к этапу 8 не обоснован. Причина деградации/нестабильности длительности остаётся неустановленной. Для разрешённого режима этого задания передано `progress_status=NOT_EVALUATED` без дополнительной оценки продвижения.

## Материалы попытки

- `test-results/attempt-01/01-environment-preflight.log`
- `test-results/attempt-01/02-synthetic-fsync.log`
- `test-results/attempt-01/03-runner-probe.log`
- `test-results/attempt-01/04-mcp-db-isolated.log`
- `test-results/attempt-01/05-mcp-sdk-isolated.log`
- `test-results/attempt-01/06-full-runner-timings.log`
- `test-results/attempt-01/07-unittest-discovery.log`
- `test-results/attempt-01/08-mcp-module-localization.log`
- `test-results/attempt-01/09-node-ui-tests.log`
- `test-results/attempt-01/10-run-json-static-contract.log`
- `test-results/attempt-01/11-run-json-static-contract-runner.log`
- `test-results/attempt-01/12-browser-availability.log`