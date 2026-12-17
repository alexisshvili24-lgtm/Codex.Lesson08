# Результат проверки Task 37

Закреплённая ревизия: `f534363993926b342e8c30149681fcb6847643c3`. Закреплённые правила доступны и совпали по SHA-256. Проверки выполнены только в назначенном worktree. Код, тесты, ТЗ, план, правила, run.json и Git-состояние не менялись.

## Проверки

| Проверка | Статус | Фактический результат |
| --- | --- | --- |
| HEAD, ancestry и защищённые пути | PASS | HEAD совпал с закреплённой ревизией; ancestry от main и Task 36 прошёл; diff защищённых путей пуст. Перед тестами Git status был чистым. |
| `run.json` | PASS | task/branch/worktree — 37; launch и stop совпадают с Task 36, за исключением идентификаторов; рабочий каталог и `backend/__main__.py` доступны; порт владельца 8768 сохранён. GUI Manager не запускался. |
| Разрешённый runtime и изоляция | PASS | Для каждого процесса использованы отдельные временные каталоги вне worktree, Python 3.14.10, SQLite 3.50.4; pins совпали, `pip check` прошёл. Временные корни удалены после каждого завершившегося сценария. |
| Частичная дата среды и серверная арифметика | PASS | `test_real_wednesday_partial_date_and_server_arithmetic` — 1/1, 5.863 s. |
| Схема извлечения и правила календаря | PASS | `test_extraction_schema_and_calendar_business_rules` — 1/1, 0.017 s. |
| Неоднозначное «сегодня» без предложения | PASS | `test_ambiguous_named_today_requests_clarification_without_proposal` — 1/1, 4.801 s. |
| Очистка без потери состояния оплаченного диалога | PASS | `test_clear_journal_preserves_paid_dialog_state` — 1/1, 5.280 s. |
| Журнал: pagination, snapshot и границы | PASS | `test_journal_view` — 9/9, 2.895 s. |
| Полная регрессия через runner | PASS | `tests/run_suite.py --timeout 600 --timings` — 174/174 за 503.981 s. Оба теста reply-order, включая один content frame и позднее поле, прошли. |
| Полная unittest discovery | PASS | `unittest discover -s tests -p 'test_*.py' -v` — 174/174 за 512.031 s. |
| Offline fixture builders и DOM-model | FAIL | HTML и dom-json builders прошли. Node DOM-модель выполнила 19 PASS, затем FAIL: `cancel sent destructive request`; команда завершилась кодом 1. В сценарии `clearConsent=false`, но после клика счётчик POST очистки увеличился, нарушив assertion, что отмена не отправляет запрос. Это наблюдение относится к поведению UI в DOM-модели, не к реальному браузеру или живому HTTP. |
| Остальные DOM-model сценарии | NOT_EXECUTED | После первой ошибки runner остановился; 12 ожидаемых сценариев voice/TTS не запускались. |
| Реальные браузерные сценарии | NOT_EXECUTED | Встроенный изолированный браузер отклоняет локальный `file://` fixture по URL-policy; разрешены только HTTP/HTTPS, а альтернативные поверхности и обходы запрещены. Chrome/Firefox с пользовательскими профилями не использовались. См. `09-browser-availability.log`. |
| Отдельная live HTTP и ручная приёмка | NOT_EXECUTED | Task не задаёт отдельный live HTTP сценарий/runner. ASGI и Node результаты не выдаются за live HTTP. Ручная приёмка остаётся владельцу; реальные ключи, платные вызовы и устройства не использовались. |

## Итог и продвижение

`execution_status=FINISHED_WITH_FAILURE`: все четыре новых целевых Python-сценария, JournalView и оба набора по 174 теста прошли. Однако Node UI-модель показала, что отмена подтверждения очистки отправляет destructive POST. Остальные 12 UI-model сценариев и реальные browser/live-HTTP проверки не подтверждены. Файлы приложения и тестов не изменялись.

`progress_status=ON_TRACK`: частичная дата и календарная логика подтверждены новыми целевыми тестами, сохранность оплаченного состояния и полный Python regression также прошли. Ошибка подтверждения блокирует gate ручной очистки и требует исправления в пределах этапа 11; это не основание объявлять этап принятым. Реальный браузер и ручная приёмка остаются открытыми.

## Материалы текущей попытки

- `test-results/attempt-01/01-wednesday.log`
- `test-results/attempt-01/02-extraction-rules.log`
- `test-results/attempt-01/03-ambiguous-date.log`
- `test-results/attempt-01/04-clear-journal-state.log`
- `test-results/attempt-01/05-journal-view-suite.log`
- `test-results/attempt-01/06-full-runner.log`
- `test-results/attempt-01/07-unittest-discovery.log`
- `test-results/attempt-01/08-ui-fixtures-node.log`
- `test-results/attempt-01/09-browser-availability.log`