# Результат проверки task-17

## Основание

Проверка выполнена в назначенном worktree на закреплённом `HEAD=7510718e41da91930ac337e60b2f1f2f5f6b6add`. Прочитаны закреплённые правила TESTER, задание task-17, проектный контекст, ТЗ, план, проектная память, технический долг и указанные материалы task-16. Исходники и тесты не изменялись. Все Python-команды использовали подготовленный `lesson08-test-runtime` (Python 3.14.10), без установки зависимостей. Данные сервера и fixtures были изолированы во временном каталоге за пределами назначенного worktree.

## Проверки

| Проверка | Статус | Наблюдение |
|---|---|---|
| Среда и зависимости | PASS | Python 3.14.10, SQLite 3.50.4; версии прямых зависимостей совпали с `requirements.txt`; импорты прошли; `pip check` сообщил `No broken requirements found`. |
| Runner probe | PASS | `tests/run_suite.py --probe --timeout 20`, exit 0. |
| Агент диалога | PASS | `tests/run_suite.py --case test_dialog_agent --timeout 240`: 16/16, exit 0. |
| Статический UI | PASS | `tests/run_suite.py --case test_static_ui --timeout 60`: 7/7, exit 0. |
| Полный runner | FAIL | `tests/run_suite.py --timeout 300`: 116 tests, один сбой `test_task4_contract.Task4Contract.test_demo_error_action`, exit 1. Проверка task-4 ожидает прежнее сообщение об ошибке API-ключа, которого текущий `app.js` не содержит. По одной этой проверке нельзя установить, утрачено ли требуемое поведение или контрактное ожидание устарело; код не менялся. |
| unittest discovery | FAIL | `python -B -m unittest discover -s tests -p "test_*.py" -v`: 116 tests, тот же один сбой `test_demo_error_action`, exit 1. |
| UI fixture и Node | PASS | Подготовлены HTML и DOM JSON fixtures; Node v24.22.3; `tests/run_settings_ui_node.js`: 12/12 сценариев PASS. Это DOM-модель, не браузер. |
| Live HTTP и перезапуск | PASS | Изолированный сервер проверен на собственном loopback-порту и временной БД: health stage 5, `external_calls=false`, функции чата/probe доступны; ключ отсутствует, model calls разрешены как функция; расписание доступно; список диалогов изначально пуст; явное создание/чтение возвращает пустой диалог, пустые слоты и историю, без резерва и с нулевой стоимостью; prompt сохраняется; пустой turn отклонён с 422; assets имеют `no-store` и совпали по SHA-256 с локальными файлами; закрытые пути и отсутствующие API отвечают 404; чужие Host/Origin отклонены с 403. После остановки и собственного перезапуска временного сервера диалог и prompt сохранились. Платных запросов, ключей и обращений к Polza не было. |
| Git и `run.json` | PASS | HEAD совпал с закреплённым SHA; три требуемые базы являются предками. Защищённый diff после отчётного HEAD task-16 пуст. `.bridge/tasks/task-17/run.json` имеет schema 1, task 17, branch/worktree task-17; launch и stop совпадают с task-16. До формирования отчёта рабочее дерево не содержало изменений вне разрешённых материалов попытки. |
| Настоящий браузер | NOT_EXECUTED | Изолированный in-app browser отклонил offline `file://` фикстуру: политика разрешает только `http:`/`https:` и запретила альтернативный обход. Не выдаю Node DOM-модель за браузерный тест. Подробность — в `test-results/attempt-01/11-browser-attempt.log`. |
| Реальная интеграция провайдера | NOT_EXECUTED | Запрещена для TESTER этим заданием; никаких реальных ключей или платных обращений не выполнялось. Ранее подтверждённый владельцем сценарий task-16 не считается новым тестом task-17. |

## Продвижение

**ON_TRACK.** Новые целевые тесты диалога (16/16), UI DOM-сценарии (12/12) и изолированные HTTP-проверки прошли; диалог и общий prompt сохраняются после рестарта. Полный regression gate пока не чистый: assertion task-4 для сообщения об ошибке API-ключа отсутствует в текущем `app.js` и одинаково падает в runner и discovery. На следующем разрешённом шаге нужно сопоставить ожидаемое поведение с task-4 и решить, чинить приложение или контрактный тест. Настоящий браузерный автотест не выполнен по ограничению инструмента. Поэтому этап 5 не закрыт: нужны сверка контракта task-4 с актуальным поведением, успешный полный набор, реальная браузерная проверка в разрешённой среде и отдельная ручная приёмка владельца. Технический долг TD-01–TD-05 остаётся открытым. Этап 6 не начинался.

## Материалы этой попытки

- `test-results/attempt-01/01-environment-preflight.log`
- `test-results/attempt-01/02-runner-probe.log`
- `test-results/attempt-01/03-target-dialog-agent.log`
- `test-results/attempt-01/04-target-static-ui.log`
- `test-results/attempt-01/05-full-runner.log`
- `test-results/attempt-01/06-node-ui-tests.log`
- `test-results/attempt-01/07-isolated-rerun-environment.log`
- `test-results/attempt-01/08-unittest-discovery.log`
- `test-results/attempt-01/08-unittest-discovery.stdout.log`
- `test-results/attempt-01/08-unittest-discovery.stderr.log`
- `test-results/attempt-01/09-live-http.log`
- `test-results/attempt-01/10-git-run-contract.log`
- `test-results/attempt-01/11-browser-attempt.log`
