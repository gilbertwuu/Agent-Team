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
                expected = "true" if name == "collaborate" else "false"
                self.assertIn(f"allow_implicit_invocation: {expected}", settings)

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

    def test_stage_and_native_prompt_contract(self):
        common = (S / "new-agent/references/workflow.md").read_text(encoding="utf-8")
        entry = (S / "new-agent/SKILL.md").read_text(encoding="utf-8")
        sharpen = (S / "sharpen/SKILL.md").read_text(encoding="utf-8")
        for i in range(6):
            self.assertIn(f"第 {i} 步 ·", common)
        self.assertIn("新建员工无论是否已描述具体工作，都必须先进入第 0 步", entry)
        self.assertIn("ChatGPT 首选 `ask_user_input` 原生组件", common)
        self.assertIn("原生组件或弹窗呈现后不在正文重复题目或选项", common)
        self.assertIn("没有适合且能持久等待的控件", common)
        self.assertIn("只有用户明确同意该次转换才推进", common)
        self.assertIn("不运行脚本或业务、外部工具；原生提问控件可以调用", common)
        self.assertIn("第 0 步 · 明确需求与验收标准", sharpen)
        self.assertIn("成功呈现后不再在正文重复", sharpen)
        self.assertIn("关闭、取消或超时都不表示同意", sharpen)

    def test_persistent_chatgpt_controls(self):
        common = (S / "new-agent/references/workflow.md").read_text(encoding="utf-8")
        entry = (S / "new-agent/SKILL.md").read_text(encoding="utf-8")
        sharpen = (S / "sharpen/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("组件必须是最终答复的最后一项，渲染后立即结束本轮", common)
        self.assertIn("不使用会在当前轮结束时消失的临时异步弹窗", common)
        self.assertIn("用户提交会在后续对话返回明确回答", common)
        self.assertIn("真正的开放填空题直接在正文问一道题，不硬凑选项", common)
        self.assertIn("阻塞式 `request_user_input`", common)
        self.assertIn("首选最终答复中的 `ask_user_input`", entry)
        self.assertIn("组件渲染后立即结束本轮", sharpen)
        sample = common.split("\ue202", 1)[1].split("\ue201", 1)[0]
        question = json.loads(sample)["ask_user_input"]["questions"][0]
        self.assertEqual(question["type"], "single_select")
        self.assertGreaterEqual(len(question["options"]), 2)
        self.assertTrue(question["free_text_placeholder"])

    def test_choice_modes(self):
        common = (S / "new-agent/references/workflow.md").read_text(encoding="utf-8")
        for path in ("new-agent/SKILL.md", "new-agent/references/workflow.md", "sharpen/SKILL.md"):
            with self.subTest(path=path):
                text = (S / path).read_text(encoding="utf-8")
                self.assertIn("默认用 `single_select`", text)
                self.assertIn("`multi_select`", text)
        self.assertIn("不再要求点击“提交”或重复确认", common)
        self.assertIn("选一种来源策略用单选", common)
        self.assertIn("勾选要同时跟踪的多个账号用多选", common)
        sharpen = (S / "sharpen/SKILL.md").read_text(encoding="utf-8")
        self.assertIn("主要面向哪一类人群", sharpen)
        self.assertNotIn("用一道多选题确认同类候选来源", sharpen)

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
