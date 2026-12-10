# TESTER результат — task-14

Закреплённая ревизия: `b64c272f7ffb5ff354fd0d1c4eaff94cf431707f`.

## Проверки

- **PASS — закреплённое дерево и правила.** HEAD совпал с TASK_HEAD_SHA. SHA-256 `codex.md` и `codex_guide.md` совпали с закреплёнными значениями. Ancestry от main `f5557c8…`, task-13 `96b1f46…` и task-12 `6bb32c8…` подтверждён (все коды возврата 0). Защищённый diff от task-13 пуст. Run JSON и task-13 result/все десять файлов attempt-01 прочитаны.
- **PASS — изолированное окружение.** Системный Python 3.14.10 не содержал проектных зависимостей, поэтому создан одноразовый venv в коротком `%TEMP%` и установлены `requirements.txt` без изменения runtime. Первый длинный временный путь приводил к `WinError 3` чтения схемы jsonschema; окружение пересоздано в коротком пути, после чего проверки повторены. Фактические версии: SQLite 3.50.4, FastAPI 0.165.1, Uvicorn 0.55.0, tzdata 2026.6, MCP 1.30.0, cryptography 51.0.1, AnyIO 4.16.0, Pydantic 2.14.4, Starlette 1.10.0. Изоляционный preflight подтвердил, что DB, журнал и временный каталог находятся вне worktree; `pip check` — без нарушений.
- **PASS — runner probe.** `python -B tests/run_suite.py --probe --timeout 20` завершился с кодом 0.
- **PASS — статические UI-контракты.** `python -B tests/run_suite.py --case test_static_ui --timeout 60`: 7/7, включая scope навигации, статусы рядом с действиями, подписи расходов и контракт генерации автономного fixture.
- **PASS — Python regression.** `python -B tests/run_suite.py --timeout 300`: 84/84, `OK`, 63.736 с. `python -B -m unittest discover -s tests -p "test_*.py" -v`: 84/84, `OK`, 65.574 с. Новая проверка `test_settings_navigation_scope` и `test_settings_status_near_actions_and_cost_labels` прошла; ошибок, пропусков и `ResourceWarning` нет.
- **PASS — создание offline fixture.** `tests/build_settings_ui_fixture.py` создал HTML и DOM JSON во временном каталоге, обе команды завершились с кодом 0.
- **PASS — отрицательный контроль и текущие Node-сценарии.** На старом `app.js`, извлечённом только чтением `git show 96b1f466…:app.js`, Node DOM model завершился ожидаемым кодом 1 на `ordinary key interaction reloaded settings` после стартового PASS. Текущий `node tests/run_settings_ui_node.js <fixture>` завершился с кодом 0 и выдал 8/8 PASS. Это DOM model, не браузер.
- **PASS — run.json / текущий diff.** Статические контрактные проверки включили task-14 run.json. От task-13 изменены только ожидаемые task-14 файлы: проектная память, task/run, app.js, документация этапа 4 и подготовленные тесты. Рабочий и staged diff пуст; до отчёта status содержал только материалы текущей попытки.
- **NOT_EXECUTED — настоящий браузер автономного fixture.** Встроенный браузер отказал в `file://` по действующей URL-политике. Обход протокола или загрузка fixture через альтернативный сервер не предпринимались.
- **NOT_EXECUTED — live HTTP API.** Запуск на порту из run.json `8768` получил bind `WinError 10048` (адрес занят); чужой процесс не завершался и не исследовался. Собственный backend запущен на свободном loopback `127.0.0.1:52799`; обычный GET `/api/health` завершился `httpx.ConnectTimeout`, единственный штатный elevated retry также завершился timeout. Поэтому остальные HTTP assertions не запускались. Не выполнялись обращения к Polza и операции с ключом. Оба собственных Uvicorn процесса остановлены; их PID и listener выбранного порта после остановки отсутствовали.
- **NOT_EXECUTED — live браузер и UI-взаимодействия.** IAB на собственный сервер вернул `ERR_CONNECTION_TIMED_OUT`. Уже установленный Chrome headless на том же URL завершился кодом `-2147483645`, пустым DOM/stdout и без stderr; Playwright в venv отсутствовал. Сценарии в браузере, viewport, клавиатура и визуальные свойства не подтверждены. Это ограничение доступа, не FAIL приложения.
- **NOT_EXECUTED — Windows Credential Manager.** Повтор не выполнялся: task-12 содержит подтверждённый synthetic probe, а в текущем scope реализация хранилища и зависимости не менялись. Прежний результат не засчитывается как новый PASS.
- **NOT_EXECUTED — ручная приёмка.** Она остаётся за владельцем: в частности, проверить явный статус подключения и выбор/сохранение TTS в своём экземпляре. TESTER не вводил и не читал реальные credentials и не выполнял платных запросов.

## Оценка продвижения

**ON_TRACK.** Измеримое продвижение этапа 4 подтверждено полными Python наборами, 7/7 статическими UI-контрактами, воспроизводимым negative baseline и 8/8 актуальными Node DOM-model сценариями. Ручная приёмка и настоящие браузер/live HTTP проверки остаются неподтверждёнными из-за текущей изоляции; поэтому этап 4 не закрыт. Этап 5 не начинался, TD-01–TD-05 остаются открытыми.

## Материалы этой попытки

- `test-results/attempt-01/00-environment-adjustment.log`
- `test-results/attempt-01/01-venv-create.log`
- `test-results/attempt-01/01-dependency-install.log`
- `test-results/attempt-01/01-pip-bootstrap.log`
- `test-results/attempt-01/02-environment-versions.log`
- `test-results/attempt-01/03-isolation-preflight.log`
- `test-results/attempt-01/04-pip-check.log`
- `test-results/attempt-01/05-runner-probe.log`
- `test-results/attempt-01/06-static-ui-tests.log`
- `test-results/attempt-01/07-full-runner.log`
- `test-results/attempt-01/08-unittest-discovery.log`
- `test-results/attempt-01/09-fixture-build.log`
- `test-results/attempt-01/10-node-baseline.log`
- `test-results/attempt-01/11-live-http.log`
- `test-results/attempt-01/12-browser.log`
- `test-results/attempt-01/12-headless-browser.log`
- `test-results/attempt-01/13-git-state.log`

Синтетические настройки использовались только в тестах и временной изолированной БД. Оба созданных временных корня удалены после проверок; собственные серверы остановлены. Реальные credentials, ключ Polza и приватные данные в артефакты не включены.


