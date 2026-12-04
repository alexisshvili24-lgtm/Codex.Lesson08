# Попытки запуска fixture и разрешения

1. `python -B tests/serve_ui_preview.py` через Start-Process в обычной песочнице вывел ready для `http://127.0.0.1:50807/task5-cb90b7cf78e6426da2e2ffe90860bacf/index.html`, root совпал с worktree, но отдельная verify получила `PermissionError [WinError 10013]` при loopback connect. Позднее процесс/порт уже не слушал: verify с тем URL получила `ConnectionRefusedError [WinError 10061]`. На том URL браузер не проверялся.
2. Foreground `python -B tests/serve_ui_preview.py` в обычной песочнице вывел ready для нового URL на 64566. Verify завершилась `TimeoutError`, встроенный браузер — `net::ERR_CONNECTION_TIMED_OUT`; источник точного отказа не установлен. Этот URL не использовался как основание D1/C/B.
3. После этого применён штатный `sandbox_permissions=require_escalated` для запуска того же allowlist fixture и локальной verify. Запуск завершился с ready URL на 64214; probe 3/3 PASS. Это был новый run и новый URL.
4. Второй штатный запрос `require_escalated` на `--verify` завершился exit 0. В свежей вкладке открыт точный URL 64214; сервер залогировал browser_or_other GET 200 для HTML/CSS/JS, совпадающие SHA-256 и run. Проверка завершена по D1.
5. Временный процесс остановлен Ctrl+C в собственном exec session. Session завершилась; `Get-NetTCPConnection -LocalPort 64214 -State Listen` не обнаружил listener, отдельная loopback-проверка не установила соединение (`CONNECT_NO_LISTENER`).

Не отключались защитные механизмы, не менялись настройки и не использовались чужие процессы или прежние URL.