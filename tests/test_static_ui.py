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
        self.assertEqual(set(p.assets), {"styles.css", "app.js", "live.js"})
        self.assertIn("Учебный агент · этап 10",self.html)
        self.assertNotIn("Учебный агент · этап 5",self.html)
        for x in ("chat", "prompt", "settings", "new-chat", "booking", "schedule", "cost", "mic", "send", "tts", "voice", "stop-generation", "generation-controls", "generation-elapsed"):
            self.assertIn(x, p.ids)
        for x in ("start-session","end-session","session-state"):
            self.assertNotIn(x,p.ids)
        self.assertNotIn("Начать сеанс",self.html)
        self.assertNotIn("Завершить сеанс",self.html)
    def test_scope_and_tokens(self):
        # Task-43 adds one explicitly authorized stop endpoint; retain the
        # exact request-site budget and all existing endpoint checks.
        self.assertEqual(self.js.count("fetch("), 11)
        self.assertEqual(self.js.count('fetch("/api/dialogs/turn/stop"'), 1)
        self.assertIn('fetch("/api/settings/journal/clear"',self.js)
        self.assertIn('id="journal-clear"',self.html)
        self.assertIn('fetch("/api/dialogs/tts"',self.js)
        self.assertEqual(self.js.count("createObjectURL("),1)
        self.assertIn("revokeObjectURL(",self.js)
        self.assertIn('id="speech-play"',self.html)
        self.assertIn('id="speech-stop"',self.html)
        self.assertIn('fetch("/api/dialogs/stt?"+params.toString()',self.js)
        self.assertIn("window.navigator.mediaDevices.getUserMedia({audio:true,video:false})",self.js)
        self.assertIn("new window.MediaRecorder",self.js)
        self.assertIn("track.stop()",self.js)
        self.assertIn('"pagehide"',self.js)
        self.assertIn('aria-pressed="false"',self.html)
        self.assertIn('id="voice-status"',self.html)
        self.assertIn('fetch("/api/settings/journal?"+params.toString()',self.js)
        self.assertIn('href="/api/settings/journal/export"',self.html)
        for ident in ("journal-prev","journal-next","journal-page","journal-go","journal-last","journal-export"):
            self.assertIn('id="'+ident+'"',self.html)
        self.assertIn('fetch("/api/dialogs/turn"',self.js)
        self.assertIn("fetch(dialogPaths[action],options)",self.js)
        self.assertIn('fetch("/api/settings/llm-probe"',self.js)
        self.assertIn("fetch(settingsPaths[action],options)", self.js)
        self.assertIn('const settingsPaths={read:"/api/settings",key:"/api/settings/key",models:"/api/settings/models",check:"/api/settings/check"}', self.js)
        self.assertIn('fetch("/api/schedule?"', self.js)
        for x in ("XMLHttpRequest", "WebSocket", "localStorage", "sessionStorage", "indexedDB"):
            self.assertNotIn(x, self.js)
        for x in ("--accent:", "--text:", "--control:", "var(--accent)", "grid-template-columns", ":focus-visible", "prefers-reduced-motion"):
            self.assertIn(x, self.css)
        for x in ("Отключить озвучивание агента", "GigaAM-v3", "DeepSeek Flash", "Microsoft MAI-Voice-2-Flash"):
            self.assertIn(x, self.html)
        self.assertNotIn("Gemini Flash", self.html)
    def test_settings_navigation_scope(self):
        self.assertIn('id="app-shell" data-view="chat"',self.html)
        self.assertIn('const navigationButtons=document.querySelectorAll(".pages button[data-view]")',self.js)
        self.assertNotIn('querySelectorAll("[data-view]")',self.js)
        self.assertIn('navigationButtons.forEach(b=>b.addEventListener("click"',self.js)
        self.assertIn('if(entering||!settingsData)loadSettings()',self.js)
        self.assertIn('if(action==="read"||action==="models")',self.js)

    def test_settings_status_near_actions_and_cost_labels(self):
        connection=self.html[self.html.index("<h2>Подключение</h2>"):self.html.index("<h2>Назначения моделей</h2>")]
        models=self.html[self.html.index("<h2>Назначения моделей</h2>"):self.html.index("<h2>Расходы</h2>")]
        for id in ("settings-status","connection-status"):
            self.assertIn('id="'+id+'"',connection)
        self.assertIn('id="models-status"',models)
        self.assertIn('aria-describedby="connection-status"',connection)
        self.assertIn('aria-describedby="models-status"',models)
        self.assertIn("Накопленные расходы по ключу · Polza",self.html)
        self.assertIn("Общий расход по ключу может включать другие приложения",self.js)
        self.assertIn('data-state="success"',self.css)
        self.assertIn('var(--success)',self.css)

    def test_offline_ui_fixture_contract(self):
        from build_settings_ui_fixture import build_document, build_tree
        doc=build_document()
        self.assertIn("connect-src 'none'",doc)
        self.assertIn(self.js,doc)
        self.assertIn(self.css,doc)
        self.assertNotIn('<script src="app.js"',doc)
        self.assertNotIn('<link rel="stylesheet" href="styles.css">',doc)
        self.assertIn("window.runSettingsUIRegression();",doc)
        tree=json.loads(build_tree())
        self.assertEqual(tree["tag"],"document")
        self.assertTrue((ROOT/"tests/run_settings_ui_node.js").is_file())
        previous=json.loads((ROOT/".bridge/tasks/task-13/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-14/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":14,"branch":"bridge/task-14","worktree":"task-14"})
        previous=json.loads((ROOT/".bridge/tasks/task-20/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-21/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":21,"branch":"bridge/task-21","worktree":"task-21"})

        previous=json.loads((ROOT/".bridge/tasks/task-21/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-22/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":22,"branch":"bridge/task-22","worktree":"task-22"})

        previous=json.loads((ROOT/".bridge/tasks/task-22/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-23/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":23,"branch":"bridge/task-23","worktree":"task-23"})

        previous=json.loads((ROOT/".bridge/tasks/task-24/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-25/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":25,"branch":"bridge/task-25","worktree":"task-25"})

        previous=json.loads((ROOT/".bridge/tasks/task-26/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-27/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":27,"branch":"bridge/task-27","worktree":"task-27"})

        previous=json.loads((ROOT/".bridge/tasks/task-27/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-28/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":28,"branch":"bridge/task-28","worktree":"task-28"})

        previous=json.loads((ROOT/".bridge/tasks/task-28/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-29/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":29,"branch":"bridge/task-29","worktree":"task-29"})

        previous=json.loads((ROOT/".bridge/tasks/task-29/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-30/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":30,"branch":"bridge/task-30","worktree":"task-30"})

        previous=json.loads((ROOT/".bridge/tasks/task-30/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-31/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":31,"branch":"bridge/task-31","worktree":"task-31"})

        previous=json.loads((ROOT/".bridge/tasks/task-31/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-32/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":32,"branch":"bridge/task-32","worktree":"task-32"})

        previous=json.loads((ROOT/".bridge/tasks/task-32/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-33/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":33,"branch":"bridge/task-33","worktree":"task-33"})

        previous=json.loads((ROOT/".bridge/tasks/task-33/run.json").read_text(encoding="utf-8"))
        current=json.loads((ROOT/".bridge/tasks/task-34/run.json").read_text(encoding="utf-8"))
        self.assertEqual(current,{**previous,"task":34,"branch":"bridge/task-34","worktree":"task-34"})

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
