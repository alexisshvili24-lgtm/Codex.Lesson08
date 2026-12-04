"""Checks of the immutable task-2 launch contract; executed by TESTER."""
import hashlib
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASKS = ROOT / ".bridge" / "tasks"


def git_text_blob_sha(path):
    # Normalize checkout line endings to the stored UTF-8 text representation.
    content = path.read_text(encoding="utf-8").encode("utf-8")
    return hashlib.sha1(f"blob {len(content)}\0".encode("ascii") + content).hexdigest()


class ManagedTaskContract(unittest.TestCase):
    def test_task_2_run(self):
        data = json.loads((TASKS / "task-2" / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {
            "schema_version": 1,
            "task": 2,
            "branch": "bridge/task-2",
            "worktree": "task-2",
            "launch": {"type": "html", "entrypoint": "index.html"},
            "stop": {"method": "none"},
        })
        entry = (ROOT / data["launch"]["entrypoint"]).resolve()
        self.assertTrue(entry.is_relative_to(ROOT.resolve()))
        self.assertTrue(entry.is_file())

    def test_immutable_task_1_contract(self):
        self.assertEqual(git_text_blob_sha(TASKS / "task-1" / "task.md"),
                         "9c4445d7558866d97699ea7a5b070ad20d5cc743")
        self.assertEqual(git_text_blob_sha(TASKS / "task-1" / "run.json"),
                         "a093105337b27c3ece5b4ef589786aa93d663125")


if __name__ == "__main__":
    unittest.main()
