"""Task-4 static contracts. Runtime checks are separate and run only by TESTER."""
import json
import re
import unittest
from pathlib import Path
from html.parser import HTMLParser

ROOT = Path(__file__).resolve().parents[1]

class IconMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = {}
        self.current = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "button" and a.get("id") in ("mic", "send"):
            self.current = a["id"]
            self.buttons[self.current] = {"attrs": a, "svg": None, "text": []}
        elif tag == "svg" and self.current:
            self.buttons[self.current]["svg"] = a
    def handle_endtag(self, tag):
        if tag == "button":
            self.current = None
    def handle_data(self, data):
        if self.current and data.strip():
            self.buttons[self.current]["text"].append(data.strip())

class Task4Contract(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.css = (ROOT / "styles.css").read_text(encoding="utf-8")
        self.js = (ROOT / "app.js").read_text(encoding="utf-8")
    def test_icon_only_controls(self):
        parser = IconMarkup()
        parser.feed(self.html)
        self.assertEqual(set(parser.buttons), {"mic", "send"})
        for key, name, kind in (("mic", "Микрофон", "button"), ("send", "Отправить", "submit")):
            b = parser.buttons[key]
            self.assertEqual(b["attrs"]["aria-label"], name)
            self.assertTrue(b["attrs"]["title"])
            self.assertEqual(b["attrs"]["type"], kind)
            self.assertIn("icon-button", b["attrs"]["class"].split())
            self.assertEqual(b["text"], [])
            self.assertIsNotNone(b["svg"])
            self.assertEqual(b["svg"]["aria-hidden"], "true")
            self.assertEqual(b["svg"]["focusable"], "false")
        self.assertIn("disabled", parser.buttons["send"]["attrs"])
    def test_layout_contract(self):
        self.assertIn('class="history"', self.html)
        self.assertIn('id="context-panel"', self.html)
        self.assertIn('id="app-shell"', self.html)
        self.assertIn('byId("context-panel").hidden=name!=="chat"', self.js)
        self.assertIn('byId("app-shell").dataset.view=name', self.js)
        self.assertRegex(self.css, r'\.sidebar\{[^}]*position:sticky;[^}]*height:100dvh;')
        self.assertRegex(self.css, r'\.history\{[^}]*overflow-y:auto;')
        self.assertRegex(self.css, r'\.composer\{[^}]*align-items:start')
        self.assertIn('var(--icon-size)', self.css)
    def test_live_error_action_contract(self):
        # Task-4 C5 concerned the demonstration state. TZ 8.2 now
        # requires the real error reason and an appropriate next action.
        # This is only a static contract; the Node fixture exercises the
        # actual formatter via KEY_MISSING, LLM_INVALID_KEY and LLM_FORMAT.
        self.assertIn("Проверьте подключение и API-ключ", self.js)
        self.assertIn('if(code==="KEY_MISSING"||code==="LLM_INVALID_KEY")', self.js)
        self.assertIn("turnErrorText(event.code,event.message)", self.js)
        self.assertIn("turnErrorText(t.error_code)", self.js)
        self.assertNotIn("Повторите отправку.", self.js)
    def test_run_contract_task4(self):
        data = json.loads((ROOT / ".bridge/tasks/task-4/run.json").read_text(encoding="utf-8"))
        self.assertEqual(data, {"schema_version":1,"task":4,"branch":"bridge/task-4","worktree":"task-4","launch":{"type":"html","entrypoint":"index.html"},"stop":{"method":"none"}})
        entry = (ROOT / data["launch"]["entrypoint"]).resolve()
        self.assertTrue(entry.is_relative_to(ROOT.resolve()))
        self.assertTrue(entry.is_file())

if __name__ == "__main__":
    unittest.main()
