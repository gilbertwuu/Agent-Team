"""Company employee handbook, loaded before optional tool use. Standard library only."""
from pathlib import Path
import hashlib
import os

NAME = "基础工作规范.md"
TEMPLATE = Path(__file__).resolve().parents[1] / "references/employee-basics.md"

def read_checked(path):
    if path.is_symlink() or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError("基础工作规范缺失或文件类型异常")
    data = path.read_bytes()
    if not data.strip() or len(data) > 24000:
        raise ValueError("基础工作规范为空或超长")
    return data.decode("utf-8")

def draft(root):
    """Never replace a company's different handbook or import it without review."""
    text = read_checked(TEMPLATE)
    file = root / NAME
    if os.path.lexists(file) and read_checked(file) != text:
        raise ValueError("已有不同版本的基础工作规范，保留原件，请先核对差异")
    return text

def digest(root):
    return hashlib.sha256(read_checked(root / NAME).encode()).hexdigest()

def instructions(root, role_file, expected):
    basic = read_checked(root / NAME)
    if not expected or hashlib.sha256(basic.encode()).hexdigest() != expected:
        raise ValueError("基础工作规范与考核记录不符")
    return basic + "\n# 本岗工作规范\n" + role_file.read_text(encoding="utf-8")[:12000]
