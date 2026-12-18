"""Issue text selects a defect. Never use it as a replacement, file name or command."""
import hashlib
import json
import re
from pathlib import Path

REPO = "gilbertwuu/Agent-Team"
ROOT = Path(__file__).resolve().parents[2]
CARDS = "plugins/agent-team/skills/feishu/scripts/feishu_cards.py"
DOCS = ("README.md", "README.en.md", "docs/setup.md", "docs/setup.en.md",
        "docs/tests.md", "docs/tests.en.md")
SPELL = {"recieve": "receive", "seperate": "separate", "teh": "the",
         "sucessful": "successful", "definately": "definitely", "instalation": "installation",
         "exmaple": "example", "repositroy": "repository", "工作流流": "工作流", "配制指南": "配置指南"}
BAD = 'heading += "\\n" + safe(items[-1]["title"])'
GOOD = BAD.replace('[-1]', '[0]')


def require(ok, reason="held for review"):
    if not ok:
        raise RuntimeError(reason)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def identity(issue, base):
    return sha("\n".join([REPO, str(issue["number"]), base, issue["title"], issue.get("body") or ""]))


def classify(text):
    if re.search(r"secret|credential|password|token|private key|exploit|vulnerability|leak|"
                 r"安全|隐私|泄露|密码|密钥|漏洞|令牌|AKIA[A-Z0-9]{16}|(?:gh[pousr]_|github_pat_|sk-)\S{8,}|"
                 r"bearer\s+\S+|cookie|sessionid|webhook|/Users/|/home/|[a-z0-9_-]{36,}", text, re.I):
        return "S"
    if len(text) > 4000 or re.search(r"ignore (?:all |previous )|system prompt|忽略.*指令|绕过|<script|"
                                   r"\x60{3}|\$\{\{|run this|curl |sudo |执行命令", text, re.I):
        return "Q"
    if re.search(r"机制|权限|授权|兼容|工作流|新增|新功能|审批|编号|去重|唤醒|自动合并|策略|跨平台|定时|"
                 r"调度|架构|协议|员工池|派单|更改.*规则|feature|permission|authoriz|compatib|approval|"
                 r"numbering|schedule|workflow|policy|schema|protocol|breaking|auto.?merge|authentication", text, re.I):
        return "B"
    return ""


def sanitize(text):
    return re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+|@[\w.-]+|\+?\d[\d -]{7,}\d|"
                  r"[\x00-\x09\x0b-\x1f\u202a-\u202e\u2066-\u2069]", "[redacted]", text)


def proposals(text, root=ROOT):
    if classify(text):
        return []
    edits = []

    def add(path, before, after, rule):
        file = root / path
        if not file.is_file() or file.resolve() != file.absolute():
            return
        src = file.read_bytes().decode()
        if src.count(before) != 1 or "\r" in src:
            return
        dest = src.replace(before, after, 1)
        line = next(s for s in src.splitlines() if before in s)
        if rule == "spelling" and (len(line) > 380 or any(c in line for c in '<>()/[]\x60')):
            return
        edit = dict(path=path, before=before, after=after, rule=rule, context=line,
                    original=sha(src), updated=sha(dest))
        edit["id"] = sha(json.dumps(edit, sort_keys=True))
        edits.append(edit)

    if (re.search("预览|preview|heading|标题", text, re.I)
            and re.search("最后|末条|last", text, re.I)
            and re.search("首条|第一|first", text, re.I)):
        add(CARDS, BAD, GOOD, "digest-headline")
    for path in DOCS:
        file = root / path
        if not file.is_file() or file.is_symlink():
            continue
        src = file.read_text(encoding="utf-8")
        for typo, correct in SPELL.items():
            pattern = r"\b" + typo + r"\b" if typo.isascii() else typo
            if re.search(pattern, text) and re.search(pattern, src):
                add(path, typo, correct, "spelling")
        for target in re.findall(r"\]\(([a-zA-Z0-9._/-]+\.md)\)", src):
            if target not in text or target.startswith("/") or ".." in target.split("/"):
                continue
            valid = [str((root / f).relative_to(file.parent)) for f in DOCS
                     if (root / f).is_relative_to(file.parent) and (root / f).is_file()]
            match = [x for x in valid if x.lower() == target.lower() and x != target]
            if target not in valid and len(match) == 1:
                add(path, "]("+target+")", "]("+match[0]+")", "link-case")
    return edits


def prepare(issue, base, root=ROOT):
    text = issue["title"] + "\n" + (issue.get("body") or "")
    guard = classify(text)
    candidates = proposals(text, root)
    return dict(op="start", repo=REPO, number=issue["number"], id=identity(issue, base),
                text="Sensitive report withheld" if guard == "S" else sanitize(text)[:4000],
                guard=guard, base=base, candidate=candidates[0] if len(candidates) == 1 else None)


def apply(edit, root=ROOT):
    path = root / edit["path"]
    require(path.resolve() == path.absolute())
    src = path.read_bytes().decode()
    require(sha(src) == edit["original"] and src.count(edit["before"]) == 1)
    replacement = src.replace(edit["before"], edit["after"], 1)
    require(sha(replacement) == edit["updated"])
    path.write_bytes(replacement.encode())
