"""Offline routing and bundle regression checks. No login or network."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

P = Path(__file__).resolve().parents[1]
if not (P / "skills").is_dir(): P = P / "plugins" / "agent-team"
S = P / "skills"
spec = importlib.util.spec_from_file_location("route", S / "new-agent/scripts/route.py")
route = importlib.util.module_from_spec(spec)
spec.loader.exec_module(route)
A = route.advise
CORE = ("sharpen", "equip", "guard", "schedule")
STAGES = CORE + ("clone", "org", "chief")
ALL = STAGES + ("new-agent", "boss", "feishu", "wecom", "collaborate")


class TestPackage(unittest.TestCase):
    def test_skills(self):
        self.assertEqual({p.parent.name for p in S.glob("*/SKILL.md")}, set(ALL))
        for name in ALL:
            text = (S / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertTrue(text.startswith("---\nname: " + name + "\n"))
            self.assertIn("references/workflow.md)", text)
            if name in STAGES or name == "collaborate":
                settings = (S / name / "agents/openai.yaml").read_text(encoding="utf-8")
                self.assertIn("allow_implicit_invocation: false", settings)

    def test_links_and_redirects(self):
        for path in S.rglob("*.md"):
            for link in re.findall(r'\]\(([^)]+)\)', path.read_text(encoding="utf-8")):
                if link.startswith(("https://", "http://", "#")):
                    continue
                target = (path.parent / link.split("#")[0]).resolve()
                self.assertTrue(target.is_relative_to(P.resolve()) and target.exists(), (path, link))
        for name in STAGES:
            for owner in ("boss", "feishu", "new-agent"):
                old = S / owner / "references" / (name + ".md")
                self.assertIn("../../" + name + "/SKILL.md", old.read_text(encoding="utf-8"))

    def test_entry(self):
        for path in (P / "plugin.json", P / ".codex-plugin/plugin.json"):
            doc = json.loads(path.read_text(encoding="utf-8"))
            ui = doc.get("interface") or doc["extensions"]["com.openai"]["interface"]
            self.assertEqual(ui["defaultPrompt"][0], "new agent")
        entry = (S / "new-agent/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("new agent", entry)
        self.assertIn("未完搭建任务", entry)
        self.assertIn("最早尚未通过", entry)
        for name in ("equip", "guard"):
            module = (S / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("../clone/SKILL.md", module)
        self.assertIn("不为新岗单独推送", (S / "guard/SKILL.md").read_text(encoding="utf-8"))
        for name in STAGES:
            self.assertIn("../" + name + "/SKILL.md", entry)

    def test_new_and_resume(self):
        self.assertEqual(A("new", passed=CORE), dict(action="open", skill="sharpen"))
        for i, target in enumerate(CORE):
            evidence = CORE[:i]
            result = A("resume", evidence)
            self.assertEqual(result, dict(action="confirm" if i else "open", skill=target))
            self.assertEqual(A("resume", evidence, confirmed=True), dict(action="open", skill=target))
            self.assertEqual(A(target, evidence), dict(action="open", skill=target))
        self.assertEqual(A("resume", CORE), dict(action="complete", skill=None))

    def test_blocked(self):
        self.assertEqual(A("schedule", CORE[:2]), dict(action="blocked", skill="guard"))
        self.assertEqual(A("guard", ["sharpen"]), dict(action="blocked", skill="equip"))
        self.assertEqual(A("resume", ["guard"], confirmed=True), dict(action="blocked", skill="sharpen"))
        self.assertEqual(A("resume", CORE[:2], confirmed=True, paused=True)["action"], "paused")
        with self.assertRaises(ValueError):
            A("resume", ["typo"])

    def test_detours(self):
        for channel in ("feishu", "wecom"):
            self.assertEqual(A(channel, CORE[:2])["skill"], channel)
            self.assertEqual(A("resume", CORE[:2], return_to="guard"), dict(action="open", skill="guard"))
        self.assertEqual(A("clone", CORE[:2])["action"], "blocked")
        self.assertEqual(A("resume", CORE[:3], return_to="clone"), dict(action="open", skill="clone"))
        self.assertEqual(A("resume", CORE[:2], return_to="schedule")["action"], "blocked")

    def test_organization(self):
        self.assertEqual(A("org", teams=1)["action"], "blocked")
        self.assertEqual(A("org", teams=2)["action"], "open")
        self.assertEqual(A("boss", teams=2)["action"], "status")
        self.assertEqual(A("chief", teams=2)["action"], "blocked")
        self.assertEqual(A("chief", ["org"], teams=1)["action"], "blocked")
        self.assertEqual(A("boss", ["org"], teams=2), dict(action="open", skill="chief"))


if __name__ == "__main__":
    unittest.main()
