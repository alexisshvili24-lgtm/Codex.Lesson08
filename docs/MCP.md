# Этап 3 — внутренний MCP

ТЗ §4–6, 11–14; архитектура сохраняет один FastAPI backend. Выбран поддерживаемый maintenance-релиз официального SDK mcp==1.30.0. Проверены 10.12.2026 [PyPI](https://pypi.org/project/mcp/1.30.0/), [релиз](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v1.30.0), [memory streams](https://github.com/modelcontextprotocol/python-sdk/blob/v1.30.0/src/mcp/shared/memory.py), [Server.run / list_tools / call_tool](https://github.com/modelcontextprotocol/python-sdk/blob/v1.30.0/src/mcp/server/lowlevel/server.py), [ClientSession](https://github.com/modelcontextprotocol/python-sdk/blob/v1.30.0/src/mcp/client/session.py). Context7 недоступен; использованы точные первичные исходники. Версия 1.x поддерживается исправлениями, 2.x — текущая основная линия; выбрана фиксированная версия с проверенным низкоуровневым контрактом для прямой JSON-RPC трассировки. В релизе устранены известные проблемы HTTP redirect/OAuth предыдущих версий; эти сетевые транспорты в приложении вообще не используются. Это не заявление о полном аудите зависимостей. Совместимость с фактическим Python/FastAPI и pip check подтверждает TESTER.

## Граница

backend/main.py хранит внутренний RestaurantMCP в app.state. connect(context, grant=None) открывает SDK Server и ClientSession через две пары официальных in-memory streams с relay; initialize, notifications/initialized, tools/list, tools/call и ответы — реальные JSON-RPC сообщения SDK. Relay сериализует и десериализует их и пишет полный допустимый JSONL до доставки. Нет subprocess, отдельного listener, MCP HTTP, SSE, маршрута /mcp, публичного write API или клиентских MCP-запросов. Не добавлять port forwarding. В браузере сохраняется прежний read-only HTTP /api/schedule; health stage=3. Никаких внешних/платных вызовов, модели, STT/TTS, настройки ключа и пользовательские диалоги пока не подключаются. Вызовы внутренних инструментов проверяются напрямую TESTER в изолированных данных.

## Контракты инструментов

Имена и JSON inputSchema формируются из строгих Pydantic моделей backend/booking_tools.py. Неизвестные/лишние поля, bool/string/float вместо int, отсутствующие обязательные данные и некорректные диапазоны не принимаются; ошибка не повторяет сырые входные значения.

| Инструмент | Вход | Результат data |
| --- | --- | --- |
| get_restaurant_info | {} | open_hour, close_hour, timezone, tables: table_id, number, capacity |
| get_day_schedule | weekday 0..6 | weekday, open_hour, close_hour, reservations: id, table_id, weekday, start_hour, end_hour, guests, origin, status; только активные, включая seed, без чужих имён/диалогов |
| check_availability | weekday, day_offset 0..7, guests, start_hour, end_hour | существующий контракт day_schedule: tables с busy/available, selected_table_id либо null; дополнительно available_table_ids |
| create_reservation | те же поля + name 1..200, table_id из трёх | reservation_id, table_id, weekday, start_hour, end_hour, name, guests, status=active, replayed |
| cancel_reservation | {} либо названные weekday/start_hour/end_hour | поля отменённой брони, status=cancelled, replayed |

День 0=понедельник, часы 12..24, начало 12..23, конец 13..24, start<end. Относительный day_offset сверяется с текущим серверным временем Asia/Yekaterinburg; 7 разрешает явно будущий одноимённый день. Проверка не возвращает выдуманную доступность при ошибке БД. >10 гостей — пустой результат проверки, создание отклонено. Операции не создают неизвестные диалоги; минимальная запись dialogs должна уже существовать.

Каждый инструмент также публикует строгий outputSchema успешного JSON результата; SDK ClientSession проверяет его при успешном вызове. MCP CallToolResult.structuredContent — JSON {ok:true,data:{...}} либо {ok:false,error:{code,message}}, isError соответствует ошибке; текстовый content содержит безопасное пояснение, не второй непроверенный источник данных. Ошибки: INVALID_ARGUMENTS, UNKNOWN_TOOL, INVALID_TIME, DIALOG_REQUIRED, WRITE_NOT_AUTHORIZED, CONFIRMATION_EXPIRED, DIALOG_NOT_FOUND, ACTIVE_RESERVATION_EXISTS, NO_AVAILABILITY, AVAILABILITY_CHANGED, RESERVATION_NOT_FOUND, RESERVATION_CHANGED, CANCEL_MISMATCH, IDEMPOTENCY_CONFLICT, DB_UNAVAILABLE, JOURNAL_UNAVAILABLE, INTERNAL_ERROR. Отказ/тайм-аут транспорта или аудита не считается доказательством отсутствия записи.

## Подтверждение и идемпотентность

Operation и WriteGrant передаются только доверенным backend, не через параметры MCP. WriteGrant immutable, привязан к действию, диалогу, operation_id, каноническому payload и сроку. Для создания требуется именно подтверждённая неизменяемая комбинация имени/дня/сдвига/интервала/гостей/столика. Для отмены — явный запрос пользователя, текущий dialog и ожидаемый reservation_id, дополнительного вопроса о подтверждении не требуется. Никакого флага confirmed=true из модели и выбора произвольного dialog_id/reservation_id в JSON tool arguments. Нельзя использовать неподтверждённый вызов для получения гранта. На этапе 3 тесты формируют доверенные гранты в fixture; реальный пользовательский механизм сохранения предложения и подтверждения/сброса слотов интегрируется на этапах 5–7, не имитируется браузером.

BEGIN IMMEDIATE: проверка processed_operations, точной авторизации и срока, существования диалога, бизнес-инвариантов; создание выбирает наименьший свободный столик заново внутри транзакции, при изменившемся выборе требуется новое согласование, триггеры SQLite дополнительно блокируют конфликт. Отмена только активной пользовательской брони текущего диалога с ожидаемым ID и совпадающими дополнительно названными полями; seed неизменен. Отмена сохраняет историческую строку, освобождает интервал. Сброс сохранённых диалоговых слотов кроме имени относится к этапу 7. Запись операции и результата в processed_operations атомарна с бронью. При точном повторе (включая после перезапуска) возвращается исходный результат с replayed=true; это результат исходной операции, не обещание, что текущий статус с тех пор не изменился. При новом действии нужен новый доверенный ID. Не повторять write автоматически с новым ID при неизвестном результате; восстановление только по прежнему идентификатору, исходному действию и авторизации. 

Миграция SQLite v1→v2 добавочная, версия меняется в той же транзакции, исходные и пользовательские записи сохраняются; DELETE/synchronous FULL/FK/busy_timeout прежние. Тесты только на временной БД. Не менять рабочие данные. См. DATABASE.md и LOGGING.md.

## Приёмка

Предусмотрены отдельные тесты SDK handshake/discovery/JSON-RPC, всех пяти инструментов, строгих аргументов и времени, подтверждения/привязки/срока, атомарной конкурентности, идемпотентного повтора и отмены, миграции и отказа, сетевой границы, журналов и восстановления после отказа ответа. Фактический результат и совместимость зависимостей ещё не подтверждены. Этап 3 заканчивается после анализа опубликованного TESTER FINAL; никаких следующих функций до отдельного разрешения.

## Этап 7: отмена из диалога

Используется прежний cancel_reservation с nullable weekday/start_hour/end_hour. Backend распознаёт явную команду независимо от модели и создаёт WriteGrant.explicit_cancel для текущего dialog_id, operation_id, активного reservation_id, точных аргументов и срока. В модельном шаге доступен только этот tool, допускается ровно один точный вызов; модель не может удалить квалификаторы или выбрать другую бронь. Отмена/сброс контекста/идемпотентность атомарны. Нет дополнительного подтверждения, публичного write endpoint или автоматического повторения при неизвестном исходе. При ошибке финального LLM после подтверждённого MCP status cancelled сохраняется.


## Task-39 — семантический адаптер модели

Схемы и реализация пяти MCP-инструментов, SDK transport, WriteGrant, транзакции и идемпотентность неизменны. LLM-facing declarations теперь описывают ExtractedPlan/CreateIntent/CancelIntent, а не обещают совпадение формата с MCP JSON. Python проверяет контекст, вычисляет дату/интервал и передаёт canonical MCP args; для create только неизменяемое предложение, для cancel только активная бронь и извлечённые уточнения. Исходная native assistant/tool пара сохраняется с исходным call ID; реальные JSON-RPC запросы/ответы отдельно журналируются. Семантическое распознавание не заменяет проверку разрешённости и бизнес-ограничений; реальная AI-приёмка открыта.


## Task-42 — действующий семантический адаптер

CalendarPlan/CalendarReply/CalendarCancelIntent используют date из серверного календаря; canonical weekday/day_offset и параметры MCP вычисляет сервер. Локальный respond является только native function declaration LLM для ответа без MCP, не регистрируется в SDK MCP. Пять реальных MCP-инструментов, схема аргументов, WriteGrant, точное подтверждение и транзакции остаются неизменными. После фактического инструмента передаётся исходная assistant/tool пара с тем же ID; JSON финал должен соответствовать проверенному плану в календарном представлении. Обычный JSON, возвращённый вместо required tool, не выполняет действие. Реальное качество выбора даты/инструмента проверяется владельцем.
