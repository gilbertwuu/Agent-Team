"""Client for the private issue desk. Runs only on the repository's default branch."""
import base64
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

from policy import REPO, ROOT, identity, prepare, require, sha


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(url, headers, payload=None, method="GET"):
    req = Request(url, data=json.dumps(payload).encode() if payload is not None else None,
                  method=method, headers={**headers, "Content-Type": "application/json"})
    with build_opener(NoRedirect).open(req, timeout=30) as res:
        return json.load(res)


def github(path, data=None, verb="GET"):
    return call("https://api.github.com/repos/" + REPO + path, {
        "Authorization": "Bearer " + os.environ["GH_TOKEN"],
        "Accept": "application/vnd.github+json"}, data, verb)


def bridge(data):
    host, access, key = json.loads(os.environ["ISSUE_DESK"])
    require(re.fullmatch(r"https://[a-z0-9-]+\.[a-z0-9-]+\.chatgpt\.site", host))
    return call(host + "/issue", {"OAI-Sites-Authorization": "Bearer " + access,
                                   "X-Channel": key}, data, "POST")


def output(name, value):
    require(re.fullmatch(r"[a-f0-9]{64}|yes|no", value))
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        print(name + "=" + value, file=f)


def context():
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_REF"] == "refs/heads/main")
    base = env["GITHUB_SHA"]
    require(re.fullmatch("[0-9a-f]{40}", base))
    e = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text())
    require(e["repository"]["id"] == 1494728827 and e["repository"]["default_branch"] == "main")
    require(env["GITHUB_EVENT_NAME"] == "issues" and e["action"] in ("opened", "edited", "reopened"))
    i = e["issue"]
    require(type(i["number"]) is int and i["number"] > 0 and "pull_request" not in i)
    return prepare(i, base)


def fresh(p):
    require(github("/branches/main")["commit"]["sha"] == p["base"], "main changed")
    i = github("/issues/" + str(p["number"]))
    require("pull_request" not in i and i["state"] == "open" and not i["locked"]
            and identity(i, p["base"]) == p["id"], "issue changed")


def authorized(p, state):
    c = p["candidate"]
    return bool(c and not p["guard"] and state.get("state") == "verified" and state.get("kind") == "A"
                and state.get("fix") == c["id"] and all(state.get(k) == p[k] for k in ("id","number","base")))


def receive(p):
    fresh(p)
    response = bridge(p)
    print("Initial class:", p["guard"] or ("bounded candidate" if p["candidate"] else "requires triage"))
    for _ in range(70):
        require(response["id"] == p["id"])
        if response["state"] not in ("triage", "develop", "test", "review"):
            break
        time.sleep(15)
        response = bridge({"op":"status", "id":p["id"]})
    if authorized(p, response):
        output("fix", p["candidate"]["id"])
        print("Independent review complete. Regression must pass before write access.")
    else:
        print("No repository write authorized.")
        if response["state"] not in ("approval", "S", "N", "Q", "rejected", "superseded", "owner-review", "merged"):
            raise RuntimeError("Issue remains open. Review the private queue.")


def publish(p):
    edit = p["candidate"]
    require(edit and edit["id"] == os.environ["VERIFIED_FIX"])
    require(authorized(p, bridge({"op":"status","id":p["id"]})))
    fresh(p)
    number, base = p["number"], p["base"]
    branch = "maintenance/issue-%d-%s" % (number, p["id"][:12])
    path = edit["path"]
    raw = (ROOT / path).read_bytes().decode()
    require(sha(raw) == edit["original"] and raw.count(edit["before"]) == 1)
    src = raw.replace(edit["before"], edit["after"], 1)
    require(sha(src) == edit["updated"])
    title = f"Fix {edit['rule']} reported in #{number}"
    # No force updates or blind retries. A pre-existing branch forces inspection.
    github("/git/refs", {"ref":"refs/heads/" + branch, "sha":base}, "POST")
    blob = github("/contents/" + path + "?ref=" + base)
    require(sha(base64.b64decode(blob["content"]).decode()) == edit["original"])
    commit = github("/contents/" + path, dict(branch=branch, message=title, sha=blob["sha"],
                    content=base64.b64encode(src.encode()).decode()), "PUT")["commit"]["sha"]
    require(re.fullmatch("[a-f0-9]{40}", commit))
    pr = github("/pulls", dict(base="main", head=branch, title=title,
                  body=f"Refs #{number}. Bounded {edit['rule']} repair. Independent review, targeted check and repository regression passed. No release."), "POST")
    link = "/pulls/" + str(int(pr["number"]))
    for _ in range(8):
        state = github(link)
        if state["mergeable"] is not None and state["mergeable_state"] != "unknown":
            break
        time.sleep(4)
    require(state["state"] == "open" and not state["draft"] and state["mergeable"] is True
            and state["mergeable_state"] == "clean" and state["base"]["sha"] == base
            and state["head"]["sha"] == commit and state["base"]["ref"] == "main"
            and state["changed_files"] == 1 and state["commits"] == 1)
    files = github(link + "/files")
    require(len(files) == 1 and files[0]["filename"] == path and files[0]["status"] == "modified"
            and files[0]["additions"] == files[0]["deletions"] == 1)
    require(authorized(p, bridge({"op":"status","id":p["id"]})))
    fresh(p)
    merged = github(link + "/merge", {"sha":commit, "merge_method":"squash","commit_title":title}, "PUT")
    require(merged.get("merged") and github(link)["merged"] is True)
    target = github("/contents/" + path + "?ref=" + merged["sha"])
    require(sha(base64.b64decode(target["content"]).decode()) == edit["updated"])
    issue = "/issues/" + str(number)
    def unchanged():
        i = github(issue)
        require(i["state"] == "open" and identity(i, base) == p["id"])
    unchanged()
    marker = "<!-- repair-" + p["id"] + " -->"
    comment = ("已通过独立复核和回归测试，修复已合入主分支，尚未发布新版。"
               f"\n\nFixed in #{pr['number']} on main after independent review and regression checks. "
               f"No release was published.\n\n{marker}")
    posted = github(issue + "/comments", {"body":comment}, "POST")
    require(marker in github("/issues/comments/" + str(posted["id"]))["body"])
    unchanged()
    require(github(issue, {"state":"closed","state_reason":"completed"}, "PATCH")["state"] == "closed")
    require(github(issue)["state"] == "closed")
    bridge({"op":"final","id":p["id"],"state":"merged"})
    print("Verified merge, reply and closure.")


if __name__ == "__main__":
    try:
        if sys.argv[1] == "probe":
            seats = bridge({"op":"health"})["seats"]
            print("Connected role count:", sum(seats.values()))
            require(all(seats.get(k) for k in ["maint","dev","qa"]), "Incomplete connections")
        elif sys.argv[1] == "receive":
            receive(context())
        elif sys.argv[1] == "publish":
            publish(context())
        else:
            raise ValueError()
    except Exception as e:
        print("Stopped without retry. Check issue, branch, PR and receipts before recovery.",
              type(e).__name__, e.code if isinstance(e, HTTPError) else "")
        sys.exit(1)
