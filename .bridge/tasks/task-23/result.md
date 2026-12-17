# Результат TESTER — Task-23

## Основание

Проверка выполнена в назначенном worktree на закреплённом HEAD 215a535762bc2c8658b91491400fbf847b9ff761. Прочитаны закреплённые codex.md и codex_guide.md, task-23, project context, актуальные ТЗ, план, технический долг, проектная память, CHAT, а также task-22 и опубликованный результат task-22.

Python запускался только из согласованного lesson08-test-runtime (3.14.10, SQLite 3.50.4). Preflight подтвердил совпадение pins, импорты и pip check; каждый Python-прогон использовал новый временный корень вне worktree и ISOLATED=True. Использован обычный sandbox; установки зависимостей не было.

## Проверки

| Проверка | Статус | Результат |
|---|---|---|
| Python preflight и изоляция | PASS | Python 3.14.10, SQLite 3.50.4, pins/imports совпали, pip check без ошибок. |
| Контракт runner timeout | PASS | Пять отдельных probe: default завершился с deadline 120s; 5s и 600s приняты, probe завершился с exit 0; 601s и 4s отклонены argparse с exit 2 и сообщением --timeout must be 5..600 seconds. |
| Полный runner --timings --timeout 600 | NOT_EXECUTED | Один процесс был запущен с ISOLATED=True, но сборщик результата PowerShell завершился после ожидания процесса из-за некорректного регулярного выражения при редактировании пути Python stdlib. Он не сохранил exit code, длительность, timing-счётчики или сводку. Временный каталог захвата не был доступен в следующем shell. Повторный полный прогон не делался: задание предписывает запускать его один раз и запрещает слепой повтор. Успех или сбой приложения по этому процессу не установлен. |
| Независимый unittest discover | PASS | 134 теста, OK, exit 0 за 333.306s; failures/errors/skips нет. |
| Node DOM UI-регрессия | PASS | Оба fixture builder завершились, Node v24.24.0, 17/17, exit 0. DOM-model не является реальным браузером. |
| Контракт run.json | PASS | Штатный test_static_ui.StaticContract.test_offline_ui_fixture_contract прошёл 1/1 через run_suite.py, exit 0. Дополнительная сверка: строгий JSON, schema_version=1, task=23, branch/worktree корректны; launch.working_directory равен ., backend/__main__.py существует, launch/stop совпадают с task-22. Launch использует только python -B -m backend и loopback readiness/browser URL; секретов, PID и внешних действий нет. |
| Git ancestry и сохранность | PASS | HEAD закреплённый; base main и task-22 являются предками. Защищённый diff, tracked и staged diff пусты; старые task-отчёты не изменены. До тестов дерево было чистым; после — только разрешённые 12 файлов материалов текущей попытки. |
| Synthetic browser fixture | NOT_EXECUTED | Существующий builder создал fixture; локальный host-проверочный запрос вернул HTTP 200. Встроенный IAB при открытии loopback URL сообщил net::ERR_CONNECTION_REFUSED. В текущем runtime Playwright/Puppeteer и browser executables отсутствуют. Не использовались пользовательский Chrome, системный ввод, прокси или туннель. |
| Живой UI в браузере | NOT_EXECUTED | Fixture недоступен встроенному браузеру; поэтому визуальные сценарии 1440/320, навигацию и фокус не запускал. Ранее подтверждённый HTTP набор task-21 не выдаётся за новый результат. |
| Реальные вызовы Polza | NOT_EXECUTED | Не запускались; ключи и платные запросы запрещены заданием. |

## Анализ продвижения

Новый unittest discover завершил все 134 теста за 333.306s, то есть полный набор прошёл в заданном временном бюджете 600s. Это конкретное новое доказательство, что прежний 300-секундный предел не позволял завершить независимый набор в этой среде. Runner с timing-обвязкой был запущен, но его результат нельзя достоверно восстановить после ошибки сборщика. Поэтому обязательные 134/134 для обоих полных прогонов не подтверждены, и gate этапа 7 остаётся открытым. Корневая причина длительности не установлена; завершение discovery при большем лимите не считается исправлением производительности.

Независимая оценка продвижения: ON_TRACK — получено новое полное прохождение discovery в пределах согласованного лимита; при этом текущего подтверждения недостаточно для закрытия gate. Этап 8 не начинать.

## Материалы

- test-results/attempt-01/01-environment-preflight.log
- test-results/attempt-01/02-probe-default.log
- test-results/attempt-01/03-probe-5s.log
- test-results/attempt-01/04-probe-600s.log
- test-results/attempt-01/05-probe-601s-rejected.log
- test-results/attempt-01/06-probe-4s-rejected.log
- test-results/attempt-01/07-unittest-discovery.log
- test-results/attempt-01/08-node-ui-tests.log
- test-results/attempt-01/09-run-json-static-contract.log
- test-results/attempt-01/10-browser-fixture-server.log
- test-results/attempt-01/11-browser-availability.log
- test-results/attempt-01/12-full-runner-result-unavailable.log