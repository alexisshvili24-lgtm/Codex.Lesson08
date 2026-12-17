# Результат проверки Task-28

**Закреплённая ревизия:** `20b53b52dd1b885cf713875dd986bc9e076be56e`  
**Execution status:** FINISHED_OK  
**Progress status:** ON_TRACK

Проверки выполнены в назначенном worktree. Исходники, тесты, требования, правила и Git-состояние не изменялись. Разрешённые материалы созданы только в отчёте Task-28 и каталоге `test-results/attempt-01/`.

## Результаты

- **PASS — git_and_run_contract.** HEAD совпал с закреплённым SHA; ancestry для main base и отчётного HEAD Task-27 прошла. До создания отчётных материалов tracked/staged/untracked/ignored статус был чистым. Backend, requirements, правила, контекст проекта, TZ, технический долг, чат и Task-27 не изменены относительно подтверждённого отчёта. Отличия исходников соответствуют заданию: `app.js`, `index.html`, `styles.css`, три UI/static test fixture файла, план и память проекта. `run.json`: schema 1.0, task 28, branch/worktree ожидаемые; launch и stop совпадают с Task-27; `backend/__main__.py` доступен.
- **PASS — targeted_python_contracts.** На утверждённом Python 3.14.10, в трёх отдельных процессах с отдельным временным корнем и `ISOLATED=True`, выполнены `tests/run_suite.py --case test_static_ui --timings --timeout 90` (7/7), `test_preview_contract` (4/4) и `test_task4_contract` (4/4). Итого 15/15, каждый запуск завершился с exit 0 и уникальными START/END timing.
- **PASS — ui_fixture_node_regression.** Оба варианта `tests/build_settings_ui_fixture.py` завершились с exit 0 в изолированных каталогах; `node --version` — v24.24.0. `tests/run_settings_ui_node.js` завершился с exit 0; все 27 сценариев напечатали PASS, включая восемь новых сценариев записи, фрагментов, STT, отмены и поздних ответов. Fixture подменяет mediaDevices, MediaRecorder и fetch; реальные микрофон и сеть не использовались.
- **PASS — live_http_synthetic_boundaries.** Запущен только принадлежащий попытке backend на loopback:8768 с отдельными DB/log/TEMP. Health сообщает stage 9, STT API доступен, внешние вызовы отключены; settings сообщает `key_state=absent`. Три ресурса имеют совпадающие SHA-256 и `no-store`; проверены разметка этапа 9, voice status, неактивная кнопка микрофона и отсутствие внешнего script. Синтетический диалог создан; корректный 16-байтовый RIFF-заголовок без ключа вернул 409 `KEY_MISSING` до внешнего вызова. Неподдерживаемый MIME вернул 415, пустая и неверная сигнатуры — 422, дополнительный query — 422, чужие Host/Origin — 403. Диалог сохранил 0 реплик и 0 расходов. Приватные журнал и SQLite отвечали 404. Журнал содержал для аудио-запросов только `omitted=audio_bytes`, `size_bytes` и MIME; отдельная проверка не обнаружила RIFF, исходный тестовый текст или Base64 payload. Аудиофайлы не создавались. Собственный сервер остановлен, listener 8768 освобождён.
- **NOT_EXECUTED — isolated_browser_matrix.** Доступен только изолированный ChatGPT IAB. Смена viewport 1440/320 и zoom 200% через доступный API не поддерживается. Предыдущая попытка IAB загрузить loopback fixture завершилась `ERR_CONNECTION_REFUSED`; установленный headless browser с подтверждённым возвратом результата недоступен. Поэтому настоящий браузер, фокус/визуальный responsive и доступность не заявляю как проверенные; DOM-model 27/27 не выдаётся за browser test. Персональные профили браузеров не использовались.
- **NOT_EXECUTED — real_stt_microphone.** Реальные STT/Polza и микрофон не запускались: нет ключа/согласия на аудиозапись и платные запросы; ручная интеграционная проверка предусмотрена на этапе 11.
- **Ранее подтверждено и применимо — Task-27 backend suites.** В отчёте Task-27 на SHA `95b272b59e801d22b62e81477b497d245966a03b` зафиксированы target STT 9/9 и оба полных набора 147/147. В текущей ревизии backend, requirements и не связанные с UI тесты не изменились относительно той ревизии; они не выдаются за свежий запуск Task-28.

Первые диагностические HTTP пробы имели неверный тестовый ввод/ожидания: пустая запись закономерно вернула `STT_SIZE`, а формат числа расходов сравнивался с неподходящей строкой. Повтор с валидной синтетической RIFF-сигнатурой и проверкой фактического формата подтвердил `KEY_MISSING`, 0 расходов и 0 реплик. Первичная общая regex-проверка журнала дала неоднозначный результат; изолированное чтение полей событий и поиск известных сигнатур подтвердили omission/size/MIME без тестового payload. В приложении дефектов по этим границам не обнаружено.

## Оценка продвижения

**ON_TRACK.** Обязательные автоматические критерии текущей итерации подтверждены: 15/15 затронутых Python контрактов, builder-и, Node 27/27, run.json/ancestry и live HTTP границы без ключа. Это завершает автоматический gate UI/STT для этапа 9. Настоящий браузер, микрофон, Polza и пункты A-05–A-11/TD-01–TD-05 остаются на согласованной итоговой ручной проверке этапа 11. Этап 10 в этой итерации не начинался.

## Материалы

- [02-preview-contract.log](test-results/attempt-01/02-preview-contract.log)
- [03-task4-contract.log](test-results/attempt-01/03-task4-contract.log)
- [04-ui-fixture-builders-node.log](test-results/attempt-01/04-ui-fixture-builders-node.log)
- [04b-ui-dom-fixture-build.log](test-results/attempt-01/04b-ui-dom-fixture-build.log)
- [05-live-http.log](test-results/attempt-01/05-live-http.log)`r`n- [05-live-http-recheck.log](test-results/attempt-01/05-live-http-recheck.log)
- [05-live-http-final.log](test-results/attempt-01/05-live-http-final.log)
- [06-audio-log-boundary.log](test-results/attempt-01/06-audio-log-boundary.log)
- [07-git-run-contract.log](test-results/attempt-01/07-git-run-contract.log)`r`n- [08-browser-limits.log](test-results/attempt-01/08-browser-limits.log)(test-results/attempt-01/07-git-run-contract.log)