# Read-only Git checks

- Worktree root: D:/Programming/lessons/Codex/lesson08/.cbm-worktrees/managed-task-3
- git rev-parse HEAD: 1a3d9dd5ffc2d5046e0dac658409f205f1bb782f (совпадает с назначенным TASK_HEAD_SHA).
- git branch --show-current: cbm/task-3; задание допускает detached HEAD и не требует сверять имя локальной ветки с декларативным branch в run.json.
- Защищённый diff task-2 для исходников, тестов, README, ТЗ, TECH_DEBT, task-1 и task-2: пустой, exit 0.
- Защищённый diff закреплённых правил и project_context относительно main: пустой, exit 0.
- task-2 SHA является предком HEAD: exit 0.
- закреплённый main/rules SHA является предком HEAD: exit 0.
- Полный diff от task-2: только .bridge/project_memory.md, .bridge/rules/codex.md, .bridge/tasks/task-3/run.json, .bridge/tasks/task-3/task.md, docs/PLAN.md — ровно ожидаемые файлы задания.
- Полный diff от main: ожидаемые материалы этапа 0 и исторические отчёты; новых отличий сверх task-3 нет.
- Git-состояние не изменялось.