"""Static and pure-function contracts for the task-5 preview fixture."""
import json
from pathlib import Path
import unittest

from serve_ui_preview import ASSET_TYPES, ROOT, asset_name, fingerprint, load_assets, parse_preview_url

PREFIX = "/task5-" + "a" * 32 + "/"


class PreviewContract(unittest.TestCase):
    def test_asset_allowlist(self):
        for name in ("index.html", "styles.css", "app.js"):
            self.assertEqual(asset_name(PREFIX, PREFIX + name), name)
            self.assertEqual(asset_name(PREFIX, PREFIX + name + "?fresh=1"), name)
        for path in ("/index.html", PREFIX + "../index.html", PREFIX + ".git/config",
                     PREFIX + "docs/TZ.md", PREFIX + "%2e%2e/app.js", PREFIX, "/"):
            self.assertIsNone(asset_name(PREFIX, path))

    def test_loopback_url_contract(self):
        self.assertEqual(parse_preview_url("http://127.0.0.1:8767" + PREFIX + "index.html"),
                         (8767, PREFIX))
        for url in ("https://127.0.0.1:8767" + PREFIX + "index.html",
                    "http://example.invalid:8767" + PREFIX + "index.html",
                    "http://127.0.0.1:8767/index.html",
                    "http://user@127.0.0.1:8767" + PREFIX + "index.html"):
            with self.assertRaises(ValueError):
                parse_preview_url(url)

    def test_snapshot_matches_worktree(self):
        assets = load_assets(ROOT)
        self.assertEqual(set(assets), {"index.html", "styles.css", "app.js"})
        self.assertEqual(set(assets), set(ASSET_TYPES))
        for name, data in assets.items():
            self.assertEqual(data, (ROOT / name).read_bytes())
            self.assertEqual(len(fingerprint(data)), 64)

    def test_task_5_launch_contract(self):
        data = json.loads((ROOT / ".bridge/tasks/task-5/run.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"schema_version": 1, "task": 5, "branch": "bridge/task-5",
                                "worktree": "task-5", "launch": {"type": "html", "entrypoint": "index.html"},
                                "stop": {"method": "none"}})
        entry = (ROOT / data["launch"]["entrypoint"]).resolve()
        self.assertTrue(entry.is_relative_to(ROOT.resolve()))
        self.assertTrue(entry.is_file())


if __name__ == "__main__":
    unittest.main()
