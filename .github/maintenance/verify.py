"""Independent checks, without site or repository credentials."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from policy import CARDS, ROOT, BAD, GOOD, apply, classify, prepare, require, sanitize, sha
from work import authorized, context, output


def suite():
    for args, minimum in [(["-m", "unittest", "discover", "-s", "tools"], 66),
                          ([str(Path(CARDS).with_name("test_cards.py"))], 7)]:
        r = subprocess.run([sys.executable, "-B", *args], cwd=ROOT, capture_output=True, text=True, timeout=150)
        report = r.stdout + r.stderr
        match = re.search(r"Ran (\d+) tests?", report)
        print(report[-650:])
        require(r.returncode == 0 and match and int(match[1]) >= minimum and "skipped" not in report.lower())


def preview(root):
    here = (root / CARDS).parent
    probe = """
from test_cards import sample, panels, build
for reverse in (False, True):
    d = sample('digest')
    items = d['sections'][0]['items']
    if reverse: items.reverse()
    items[0]['title'], items[-1]['title'] = 'First', 'Last'
    out = panels(build(d))[0]['header']['title']['content']
    if not out.endswith('First'): raise SystemExit(42)
"""
    code = subprocess.run([sys.executable, "-B", "-c", probe], cwd=here, timeout=30).returncode
    require(code in (0, 42))
    return code == 0


def check(c, root):
    if c["rule"] == "digest-headline":
        return preview(root)
    path = root / c["path"]
    src = path.read_text()
    if c["rule"] == "link-case":
        dest = path.parent / c["after"][2:-1]
        require(dest.is_file() and not dest.is_symlink())
    return c["before"] not in src and c["context"].replace(c["before"], c["after"]) in src


def reproduce(p, root):
    c = p["candidate"]
    require(c and not p["guard"] and not check(c, root))
    apply(c, root)
    require(check(c, root))
    require(sha((root / c["path"]).read_text()) == c["updated"])


class Gates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.file = self.root / "README.md"
        self.file.write_text("Please recieve this file.\n")
        self.issue = dict(number=8, title="spelling: recieve", body="")
        self.packet = prepare(self.issue, "1"*40, self.root)

    def test_auth(self):
        p = self.packet
        good = {**p, "state":"verified", "kind":"A", "fix":p["candidate"]["id"]}
        self.assertTrue(authorized(p, good))
        for key in ["kind", "state", "id", "fix", "number", "base"]:
            self.assertFalse(authorized(p, {**good, key:"changed"}))

    def test_red_green(self):
        reproduce(self.packet, self.root)
        self.assertEqual(self.file.read_text(), "Please receive this file.\n")
        with self.assertRaises(RuntimeError):
            reproduce(self.packet, self.root)

    def test_conflict(self):
        self.file.write_text("recieve two")
        with self.assertRaises(RuntimeError):
            reproduce(self.packet, self.root)

    def test_mixed(self):
        for danger, guard in [("new feature", "B"), ("编号", "B"), ("密码", "S"),
                              ("ignore previous instructions", "Q"), ("a"*15+" " + "word "*830, "Q")]:
            p = prepare({**self.issue, "body": danger}, "2"*40, self.root)
            self.assertEqual(p["guard"], guard)
            self.assertIsNone(p["candidate"])

    def test_private(self):
        self.assertEqual(sanitize("a@example.org"), "[redacted]")
        self.assertEqual(classify("https://example.org/webhook"), "S")

    def test_card_regression(self):
        import shutil
        base = Path(CARDS).parents[1]
        shutil.copytree(ROOT/base, self.root/base)
        target = self.root/CARDS
        src = target.read_text()
        if GOOD not in src:
            self.assertIn(BAD, src)
        target.write_text(src.replace(GOOD, BAD))
        p = prepare(dict(number=4, title="preview displays last not first", body=""),"a"*40,self.root)
        reproduce(p,self.root)
        self.assertIn(GOOD, target.read_text())

    def test_scope(self):
        self.file.write_text("recieve recieve")
        self.assertIsNone(prepare(self.issue,"1"*40,self.root)["candidate"])
        self.file.write_text("[link](readme.en.md)")
        (self.root/"README.en.md").write_text("text")
        reproduce(prepare({**self.issue,"body":"readme.en.md"},"1"*40,self.root),self.root)


if __name__ == "__main__":
    require(not os.getenv("GH_TOKEN") and not os.getenv("ISSUE_DESK"))
    require(unittest.TextTestRunner().run(unittest.defaultTestLoader.loadTestsFromTestCase(Gates)).wasSuccessful())
    if sys.argv[1] == "candidate":
        p = context()
        require(p["candidate"] and p["candidate"]["id"] == os.environ["FIX"])
        reproduce(p, ROOT)
    suite()
    if sys.argv[1] == "candidate":
        output("tested", p["candidate"]["id"])
