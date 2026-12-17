# Task-26 — результат проверки

Закреплённая ревизия: `2b3421215865aaf1bceb6b8db2ae2d188bb94629`; HEAD до и после проверок совпал. Работал только в назначенном worktree. Исходники приложения, тесты, требования, зависимости, проектные документы и Git не изменялись. Единственное отличие кода относительно авторского HEAD Task-25 — разрешённое заданием изменение `tests/settings_ui_fixture.js`.

## Проверки

| Проверка | Статус | Результат |
|---|---|---|
| Среда и изоляция | PASS | Разрешённый lesson08-test-runtime: Python 3.14.10, SQLite 3.50.4; pins/imports, `pip check` и `ISOLATED=True` успешны. Подробности и фактические команды сохранены в `test-results/attempt-01/01-static-ui.log`. |
| Статический UI набор | PASS | `tests/run_suite.py --case test_static_ui --timings --timeout 90`: 7/7, exit 0. Все семь пар timing завершились. См. `test-results/attempt-01/01-static-ui.log`. |
| Построение offline fixtures | PASS | Оба варианта `build_settings_ui_fixture.py` (`html` и `dom-json`) завершились с exit 0. См. `test-results/attempt-01/02-ui-regression.log`. |
| Node UI regression | PASS | Node v24.24.0, все 19/19 сценариев прошли, exit 0. Сценарий позднего ответа использовал существующую кнопку истории; проверил pending запрос, реальный переход, очистку журнала, завершение задержанного ответа, отсутствие устаревших данных и свежую загрузку при возврате. Число POST диалога не изменилось. См. `test-results/attempt-01/02-ui-regression.log`. |
| Контракт `run.json` | PASS | Текущий JSON строго равен безопасному наследованию task-25 с ожидаемыми task/branch/worktree; schema, launch/stop и существование `backend/__main__.py` проверены отдельным изолированным вызовом. См. `test-results/attempt-01/03-run-contract.log`. |
| Применимость результатов Task-25 | PASS | Подтверждённые ранее target journal 4/4, full runner 138/138, unittest discovery 138/138 и live HTTP PASS применимы: diff от Task-25 author HEAD содержит только `tests/settings_ui_fixture.js`; backend, Python-тесты и зависимости совпадают с проверенной ревизией. Это учёт ранее опубликованных результатов, не новый запуск. См. `test-results/attempt-01/06-git-applicability.log`. |
| Git HEAD, ancestry и защищённые пути | PASS | HEAD закреплённый; main и подтверждённый Task-25 report SHA являются предками. Защищённый diff пуст. После отчёта ожидаются только `result.md` и файлы текущего `test-results/attempt-01/`. См. `test-results/attempt-01/06-git-applicability.log`. |
| Реальный браузер и responsive-проверка | NOT_EXECUTED | In-app browser вернул `net::ERR_CONNECTION_REFUSED`, хотя task-owned сервер ответил 200 из тестовой среды. Установленный Chrome headless завершился с кодом 0, но вывел пустой DOM без результата фикстуры. Поэтому реальная браузерная регрессия, проверка клавиатуры и ширины 1440/320 не подтверждены. Обходы сетевой изоляции и пользовательский профиль не использовались. См. `test-results/attempt-01/04-headless-browser.log` и `test-results/attempt-01/05-browser-access.log`. |

## Итог и ограничения

Все автоматические критерии этой попытки прошли: static 7/7, обе fixture-сборки, Node 19/19, контракт запуска и подтверждение применимости неизменённых Task-25 наборов. Подготовленный сценарий 19 теперь проходит через действующую навигацию истории и проверяет задержанный ответ и положительный reload.

Реальная браузерная проверка не выполнена из-за отсутствия доступного изолированного пути к fixture. Это не отмечено как PASS; keyboard/responsive проверка и ручная приёмка остаются для предусмотренного этапа 11. Этап 9 в этой попытке не запускался.

`progress_status=NOT_EVALUATED` передаётся по специальному режиму оценки этой команды; отдельная оценка продвижения не проводилась.

## Материалы

- `test-results/attempt-01/01-static-ui.log`
- `test-results/attempt-01/02-ui-regression.log`
- `test-results/attempt-01/03-run-contract.log`
- `test-results/attempt-01/04-headless-browser.log`
- `test-results/attempt-01/05-browser-access.log`
- `test-results/attempt-01/06-git-applicability.log`