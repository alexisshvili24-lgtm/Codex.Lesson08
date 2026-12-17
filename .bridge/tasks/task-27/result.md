# Результат проверки Task-27

Проверка выполнена в назначенном worktree на закреплённом TASK_HEAD_SHA 95b272b59e801d22b62e81477b497d245966a03b. Исходники, тесты, требования, правила и Git-состояние не изменялись. В репозитории созданы только этот отчёт и материалы текущей попытки.

**Execution status:** FINISHED_OK  
**Progress status:** NOT_EVALUATED — это обязательный режим оценки для данной попытки CBM.

## Результаты

- **PASS — approved_runtime_preflight.** Изолированный lesson08-test-runtime: Python 3.14.10, SQLite 3.50.4, закреплённые версии зависимостей, imports и pip check; ISOLATED=True.
- **PASS — capture_probe.** Проба захвата прошла; stdout/stderr и метаданные выхода согласованы.
- **PASS — targeted_stt_runner.** tests/run_suite.py --case test_stt --timings --timeout 120: 9/9, exit 0, девять уникальных пар START/END.
- **PASS — full_runner.** tests/run_suite.py --timings --timeout 600: 147/147, exit 0, без failures/errors/skips; 147 уникальных пар START/END.
- **PASS — unittest_discovery.** python -B -m unittest discover -s tests -p "test_*.py" -v: 147/147, exit 0, ISOLATED=True. Первая диагностическая команда выбрала системный Python без пакетов и не считается запуском набора; обязательный сценарий затем выполнен с утверждённым runtime.
- **PASS — ui_fixture_and_node.** Оба варианта tests/build_settings_ui_fixture.py завершились с exit 0; Node v24.24.0 выполнил 19/19 проверок с exit 0.
- **PASS — live_http_synthetic_stt.** На собственном loopback backend проверены stage 9, stt_api_available=true, external_calls=false, отсутствие настроенного ключа, SHA/no-store трёх статических ресурсов, синтетический диалог, KEY_MISSING до внешнего вызова, MIME 415, пустой/невалидный контейнер 422, лишний query 422 и запреты foreign Host/Origin 403. Диалог остался без реплик и расходов; журнал содержит только метаданные размера аудио, синтетические байты/Base64 и аудиофайлы отсутствуют. Пути журнала и SQLite не раздаются. Собственный сервер остановлен, порт 8768 освобождён.
- **PASS — git_and_run_contract.** HEAD совпал с закреплённой ревизией; обе проверки ancestry прошли; защищённый diff, tracked diff и staged diff пусты. run.json имеет schema 1, task 27, ожидаемые branch/worktree поля, наследует launch и stop от task-26; backend/__main__.py доступен.
- **NOT_EXECUTED — browser_fixture_matrix.** Изолированный ChatGPT IAB при обращении к локальному UI fixture вернул ERR_CONNECTION_REFUSED, хотя host loopback отвечал. Доступный CUA API не предоставляет смену viewport для 1440/320. Существующие профили Chrome/Firefox не использовались; другой изолированный browser automation инструмент недоступен. Поэтому матрица responsive, browser focus и отображение JSONL в браузере не выполнены.
- **NOT_EXECUTED — real_stt_and_microphone.** Реальный STT/Polza и микрофон не запускались: попытка требует внешнего ключа/аудиозаписи и запрещена сценарием; подтверждение владельцем предусмотрено на этапе 11.

## Оценка границ этапа

Наблюдения подтверждают backend часть Task-27 и перечисленные регрессии. progress_status оставлен NOT_EVALUATED по установленному режиму CBM. Полный gate этапа 9 остаётся открытым: пользовательская диктовка, микрофон, последовательные фрагменты, отправка во время записи, освобождение аудио, UI сценарии и интеграция со штатным turn ещё не подтверждены. Этап 10 не начинался.

## Материалы

- [01-preflight-capture-probe.log](test-results/attempt-01/01-preflight-capture-probe.log)
- [02-target-stt.log](test-results/attempt-01/02-target-stt.log)
- [03-full-runner.log](test-results/attempt-01/03-full-runner.log)
- [04-unittest-discover.log](test-results/attempt-01/04-unittest-discover.log)
- [05-ui-build-node.log](test-results/attempt-01/05-ui-build-node.log)
- [06-live-http.log](test-results/attempt-01/06-live-http.log)
- [07-git-run-contract.log](test-results/attempt-01/07-git-run-contract.log)
- [08-browser-limits.log](test-results/attempt-01/08-browser-limits.log)