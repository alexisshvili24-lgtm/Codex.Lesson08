# Результат проверки task-18

## Основание

Проверка выполнена в назначенном worktree на закреплённом `HEAD=a2f907ee25cb81e13792f35f561d3184014129f8`. Сверены SHA постоянных правил; прочитаны task-18, task-17 и его отчёт/13 материалов, task-4 C5, проектный контекст, ТЗ, план, память и технический долг. Все Python-сценарии запущены подготовленным `lesson08-test-runtime` (Python 3.14.10), с изолированными временными БД/логами. Зависимости не устанавливались. Исходники и тесты не изменялись.

## Проверки

| Проверка | Статус | Результат |
|---|---|---|
| Среда и зависимости | PASS | Python 3.14.10, SQLite 3.50.4; версии прямых зависимостей совпали с `requirements.txt`; импорты прошли; `pip check` — `No broken requirements found`. |
| Runner probe | PASS | `tests/run_suite.py --probe --timeout 20`, exit 0. |
| Контракт task-4 | PASS | `tests/run_suite.py --case test_task4_contract --timeout 60`: 4/4, включая live error action C5, exit 0. |
| Synthetic 401 в реальном ASGI turn | PASS | `test_invalid_key_real_turn_does_not_retry_and_keeps_history`: 1/1, exit 0. Проверка подтвердила ошибку `LLM_INVALID_KEY`, сохранённую реплику/код и отсутствие повтора. |
| Static UI | PASS | `test_static_ui`: 7/7, exit 0. |
| Полный runner | PASS | `tests/run_suite.py --timeout 300`: 117/117, exit 0. |
| unittest discovery | PASS | `python -B -m unittest discover -s tests -p "test_*.py" -v`: 117/117, exit 0. |
| UI fixture и Node | PASS | HTML/DOM JSON fixtures собраны; Node v24.22.3; 14/14 сценариев прошли, включая `KEY_MISSING` и `LLM_INVALID_KEY`, сохранение текста ошибки в истории и отсутствие повторной отправки. |
| Отрицательный контроль task-17 | PASS | Старый `app.js` прочитан из закреплённого отчётного commit без изменения Git/worktree. Node завершился ожидаемым exit 1 после 12 прежних PASS с `notice missing expected message`; это подтверждает, что новые сценарии обнаруживают старое поведение. |
| Live HTTP | PASS | Изолированный сервер: health stage 5 и `external_calls=false`; ключ отсутствует; schedule, prompt и dialog list/create/get доступны; закрытые пути/API отвечают 404. `/`, `/styles.css`, `/app.js` вернули 200, `no-store`, их SHA-256 совпали с файлами worktree. Валидная реплика, ключ и запросы к провайдеру не отправлялись. |
| Git и `run.json` | PASS | HEAD совпал с закреплённым SHA; три предка подтверждены. Diff от task-17 состоит ровно из девяти разрешённых файлов; защищённый diff пуст. `run.json` соответствует task 18, ветке/worktree `bridge/task-18`, schema 1; launch/stop совпадают с task-17. До отчёта изменений вне разрешённых материалов попытки не было. |
| Offline browser fixture | NOT_EXECUTED | В предыдущей попытке тот же IAB явно запретил схему `file://` и альтернативные обходы. В этой попытке запрет не обходился; подробности в `11-browser-attempt.log`. |
| Live browser UI | NOT_EXECUTED | IAB не смог соединиться с собственным loopback-сервером (`ERR_CONNECTION_TIMED_OUT`) даже при foreground-запуске. Альтернативные адреса/поверхности не использовались. HTTP-проверки выполнены отдельно; это не browser PASS. |
| Реальная интеграция Polza | NOT_EXECUTED | Задание запрещает реальные ключи и внешние вызовы; сценарии использовали только синтетический транспорт. |

## Продвижение

**ON_TRACK.** Единственный регрессионный сбой task-17 устранён: C5 task-4 проходит, новый synthetic 401/история проходит, полный runner и discovery чистые (117/117), Node DOM suite — 14/14. Изменённый интерфейс также отдан из live HTTP сервера с совпадающими SHA-256 и `no-store`. Визуальная браузерная проверка не выполнена по текущему ограничению IAB. Этап 5 не принят: после подтверждения отчёта нужна отдельная ручная приёмка владельца полноценного текстового агента, истории, промпта, стоимости и restart; платный probe повторять не следует без причины и согласия. Этап 6 не начинался. TD-01–TD-05 остаются открытыми.

## Материалы этой попытки

- `test-results/attempt-01/01-environment-preflight.log`
- `test-results/attempt-01/02-runner-probe.log`
- `test-results/attempt-01/03-task4-contract.log`
- `test-results/attempt-01/04-invalid-key-real-turn.log`
- `test-results/attempt-01/05-static-ui.log`
- `test-results/attempt-01/06-full-runner.log`
- `test-results/attempt-01/06-full-runner.stdout.log`
- `test-results/attempt-01/06-full-runner.stderr.log`
- `test-results/attempt-01/07-node-ui-tests.log`
- `test-results/attempt-01/08-ui-negative-control.log`
- `test-results/attempt-01/09-unittest-discovery.log`
- `test-results/attempt-01/09-unittest-discovery.stdout.log`
- `test-results/attempt-01/09-unittest-discovery.stderr.log`
- `test-results/attempt-01/10-live-http.log`
- `test-results/attempt-01/11-browser-attempt.log`
- `test-results/attempt-01/12-git-run-contract.log`
