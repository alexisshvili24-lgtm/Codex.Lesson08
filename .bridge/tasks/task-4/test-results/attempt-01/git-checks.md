# Read-only Git checks

- Назначенный WORKTREE доступен; git rev-parse --show-toplevel: D:/Programming/lessons/Codex/lesson08/.cbm-worktrees/managed-task-4.
- git rev-parse HEAD: 5ec852cdb48e535ff983e0e005b64348842a9796 — совпадает с TASK_HEAD_SHA.
- Защищённый diff относительно подтверждённого task-3 для task-1/task-2/task-3, прежних тестов, README, TECH_DEBT, rules и project_context пустой (exit 0).
- Защищённый diff правил/project_context относительно закреплённого main SHA пустой (exit 0).
- Предыдущий подтверждённый task-3 SHA — предок HEAD (git merge-base --is-ancestor exit 0).
- Закреплённый rules/main SHA — предок HEAD (git merge-base --is-ancestor exit 0).
- Полный diff от task-3 содержит ровно 9 ожидаемых файлов task-4: изменены .bridge/project_memory.md, app.js, docs/PLAN.md, docs/TZ.md, index.html, styles.css; добавлены task-4/run.json, task-4/task.md и tests/test_task4_contract.py.
- Diff от main содержит ожидаемые накопленные артефакты этапа 0 и исторические отчёты.
- Все выполненные Git-команды были read-only. Git-состояние не изменялось.