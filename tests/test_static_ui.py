"""Static contract checks. Run only by TESTER."""
import json
import re
import unittest
from pathlib import Path
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]

class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.assets = []
        self.labels = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            self.ids.append(a["id"])
        if tag in ("script", "link"):
            self.assets.append(a.get("src", a.get("href", "")))
        if tag == "label" and "for" in a:
            self.labels.append(a["for"])

class StaticContract(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.css = (ROOT / "styles.css").read_text(encoding="utf-8")
        self.js = (ROOT / "app.js").read_text(encoding="utf-8")
    def test_markup_contract(self):
        p = Markup()
        p.feed(self.html)
        self.assertEqual(len(p.ids), len(set(p.ids)))
        self.assertTrue(set(p.labels) <= set(p.ids))
        self.assertTrue(set(re.findall(r'byId\("([^"]+)"\)', self.js)) <= set(p.ids))
        self.assertEqual(set(p.assets), {"styles.css", "app.js"})
        for x in ("chat", "prompt", "settings", "new-chat", "booking", "schedule", "cost", "mic", "send", "start-session", "end-session", "tts", "voice"):
            self.assertIn(x, p.ids)
    def test_scope_and_tokens(self):
        self.assertEqual(self.js.count("fetch("), 2)
        self.assertIn("fetch(settingsPaths[action],options)", self.js)
        self.assertIn('const settingsPaths={read:"/api/settings",key:"/api/settings/key",models:"/api/settings/models",check:"/api/settings/check"}', self.js)
        self.assertIn('fetch("/api/schedule?"', self.js)
        for x in ("XMLHttpRequest", "WebSocket", "getUserMedia", "localStorage"):
            self.assertNotIn(x, self.js)
        for x in ("--accent:", "--text:", "--control:", "var(--accent)", "grid-template-columns", ":focus-visible", "prefers-reduced-motion"):
            self.assertIn(x, self.css)
        for x in ("Отключить озвучивание агента", "GigaAM-v3", "DeepSeek Flash", "Gemini Flash Lite TTS", "Microsoft MAI-Voice-2-Flash"):
            self.assertIn(x, self.html)
    def test_run_contract(self):
        p = ROOT / ".bridge/tasks/task-1/run.json"
        data = json.loads(p.read_text(encoding="utf-8"))
        self.assertEqual(data, {"schema_version":1,"task":1,"branch":"bridge/task-1","worktree":"task-1","launch":{"type":"html","entrypoint":"index.html"},"stop":{"method":"none"}})
        self.assertTrue((ROOT / data["launch"]["entrypoint"]).is_file())
    def test_documents(self):
        for name in ("docs/TZ.md", "docs/PLAN.md", "docs/TECH_DEBT.md", ".bridge/project_memory.md"):
            self.assertTrue((ROOT / name).is_file())

if __name__ == "__main__":
    unittest.main()
