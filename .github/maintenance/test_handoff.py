"""Fake the hosted service and GitHub. No access token or network needed."""
import base64
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import work
from policy import prepare


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root/"README.md").write_text("recieve")
        self.issue = dict(number=14, state="open", locked=False, title="recieve spelling", body="")
        self.p = prepare(self.issue, "f"*40, self.root)
        c = self.p["candidate"]
        self.ticket = dict(id=self.p["id"], base=self.p["base"], number=14, state="verified", kind="A", fix=c["id"])
        self.actions = []
        self.applied = False
        self.head = "1"*40
        self.changed = False
        self.marker = ""
        for mock in [patch.object(work, "ROOT", self.root), patch.object(work, "github", self.endpoint),
                     patch.object(work, "bridge", self.service), patch.dict(os.environ, VERIFIED_FIX=c["id"])]:
            mock.start()
            self.addCleanup(mock.stop)

    def service(self, obj):
        if obj["op"] == "final":
            self.actions.append(obj["state"])
        return self.ticket

    def endpoint(self, path, data=None, verb="GET"):
        if verb != "GET":
            self.actions.append(path)
        if path == "/branches/main":
            return {"commit":{"sha":self.p["base"]}}
        if path == "/issues/14":
            if data:
                self.issue.update(data)
            return self.issue
        if path.startswith("/contents/"):
            if data:
                self.assertEqual(base64.b64decode(data["content"]), b"receive")
                return {"commit":{"sha":"1"*40}}
            return {"content":base64.b64encode(b"receive" if self.applied else b"recieve").decode(),"sha":"3"*40}
        if path == "/pulls":
            return {"number":15}
        if path == "/pulls/15":
            return dict(state="open",draft=False,mergeable=True,mergeable_state="clean",merged=self.applied,
                        base={"sha":self.p["base"],"ref":"main"},head={"sha":self.head},changed_files=1,commits=1)
        if path == "/pulls/15/files":
            if self.changed:
                self.issue["body"]="edited"
            return [dict(filename="README.md",status="modified",additions=1,deletions=1)]
        if path == "/pulls/15/merge":
            self.applied=True
            return {"merged":True,"sha":"4"*40}
        if path == "/issues/14/comments":
            self.marker=data["body"]
            return {"id":16}
        if path == "/issues/comments/16":
            return {"body":self.marker}
        self.assertEqual(path,"/git/refs")

    def test_ok(self):
        with patch("builtins.print"):
            work.publish(self.p)
        self.assertEqual(self.actions, ["/git/refs","/contents/README.md","/pulls","/pulls/15/merge",
                                        "/issues/14/comments","/issues/14","merged"])

    def test_changed(self):
        self.changed = True
        with self.assertRaises(RuntimeError):
            work.publish(self.p)
        self.assertFalse(self.applied)

    def test_other_head(self):
        self.head="5"*40
        with self.assertRaises(RuntimeError):
            work.publish(self.p)
        self.assertFalse(self.applied)

    def test_refuse_mechanism(self):
        self.ticket["kind"] = "B"
        with self.assertRaises(RuntimeError):
            work.publish(self.p)
        self.assertFalse(self.actions)


if __name__ == "__main__":
    unittest.main()
