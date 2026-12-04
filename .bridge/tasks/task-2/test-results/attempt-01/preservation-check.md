Read-only metadata checks from the assigned worktree:
1. git diff --name-status 85eda7198b8b2f37a1d14ef7ddd5090b510d6df1 HEAD -- index.html styles.css app.js tests/test_static_ui.py docs/TZ.md .bridge/tasks/task-1
   Result: empty output (PASS; expected no changes).
2. git diff --name-status 66c9a984b0664e8331227b0573416b9a6d34f7aa HEAD -- .bridge/rules .bridge/project_context.json
   Result: empty output (PASS; expected no changes).
No Git state was changed.
