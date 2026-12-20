"""Agent Team 1.4.0 · 指定公司工作区建岗、同步与只读核对。仅用标准库。"""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unicodedata
from urllib.parse import quote, unquote

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'new-agent/scripts'))
import employee_rules as handbook
sys.path.pop(0)

INDEX, LIST = '00 组织结构.md', '部门名册.json'
SHARED = ['公共能力', '汇总与质检']
DOCS = {'工作规范.md': '职责与交付标准', '交接卡.md': '当前阶段与证据'}
BEGIN, END = '<!-- agent-team:begin -->', '<!-- agent-team:end -->'
FORMAT = 'agent-team/1'
IGNORE = {'.git', '.venv', '__pycache__', 'node_modules'}
RESERVED = set(SHARED) | {'协作资料','协作配置.json', INDEX, LIST, '部门工作规范.md', 'company', 'departments', 'employees', '多平台试跑', '考核','运行记录','config','scripts','output','memory'}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def key(s):
    return unicodedata.normalize('NFKC', s).casefold()

def name(s):
    require(isinstance(s, str) and s and s == s.strip() and not s.startswith(('.', '-'))
            and not s.endswith('.') and not re.search(r'[\x00-\x1f<>:"/\\|?*\[\]\x60]', s)
            and key(s) not in {key(t) for t in RESERVED | IGNORE}, f'名称无效或保留 {s!r}')
    return s

def unique(items):
    seen = set()
    for n in items:
        require(key(name(n)) not in seen, '重名岗位或部门 '+n)
        seen.add(key(n))

def real(p, directory=False):
    require(not p.is_symlink() and (p.is_dir() if directory else p.is_file()), f'缺失、类型错误或使用了链接 {p}')
    return p

def load(p):
    def object_map(pairs):
        require(len(dict(pairs)) == len(pairs), f'名册有重复字段 {p}')
        return dict(pairs)
    data = json.loads(real(p).read_text(encoding='utf-8'), object_pairs_hook=object_map)
    require(isinstance(data, dict), f'名册格式错误 {p}')
    return data

def encoded(data):
    return (json.dumps(data, ensure_ascii=False, indent=2)+'\n').encode()

def link(label, relative):
    return '['+label+']('+quote(relative, safe='/')+')'

def state(roles):
    return '单人岗位' if len(roles) == 1 else '已成立'

def read_tree(root):
    depts = {}
    dep = root/'departments'
    require(not os.path.lexists(root/'employees'), '发现旧 employees 目录，请先核对原岗位及服务依赖')
    for p in root.iterdir():
        if p.name.startswith('.'):
            continue
        if p.name in ('company','departments',INDEX):
            require(not p.is_symlink(), f'工作区入口不可为链接 {p}')
        elif p.name.endswith('员工') or (p.is_dir() and not p.is_symlink() and
                any((p/n).exists() for n in ('交接卡.md','岗位入口.py', LIST))):
            raise ValueError(f'根目录存在未归档的岗位或部门 {p}')
    if dep.exists():
        for d in sorted(real(dep, True).iterdir()):
            if d.name.startswith('.'):
                continue
            real(d, True)
            m = load(d/LIST)
            require(m.get('布局') == FORMAT and m.get('部门') == name(d.name),
                    f'未接管的旧版名册或部门名不符 {d}，先只读核对，不自动迁移')
            roles = m.get('岗位')
            require(isinstance(roles, list) and roles, f'岗位清单错误 {d}')
            unique(roles)
            expected = SHARED if len(roles)>1 else []
            require(m.get('公共目录') == expected and m.get('组织状态') == state(roles), f'部门状态不符 {d}')
            require({p.name for p in d.iterdir() if not p.name.startswith('.') and (p.is_dir() or p.is_symlink()) and p.name not in IGNORE} ==
                    set(roles+expected), f'实有岗位、公共目录与名册不符 {d}')
            if expected:
                real(d/'部门工作规范.md')
            for item in roles+expected:
                folder = real(d/item, True)
                if item in roles:
                    for f in DOCS:
                        real(folder/f)
                    for f in ['运行记录','考核']:
                        real(folder/f, True)
            depts[d.name] = m
    require(depts or not (root/INDEX).exists(), '部门目录已空，先核实历史名册和导航')
    return depts

def raise_io(error):
    raise error

def inspect(root, depts):
    unique(depts)
    roles = [r for m in depts.values() for r in m['岗位']]
    unique(roles)
    for r in roles:
        require(not os.path.lexists(root/r), f'根目录有重复岗位 {r}')
    known = {key(r) for r in roles}
    for dept in depts:
        d = root/'departments'/dept
        if not d.exists():
            continue
        for base, dirs, files in os.walk(d, followlinks=False, onerror=raise_io):
            here = Path(base)
            dirs[:] = [s for s in dirs if s not in IGNORE or (here/s).is_symlink()]
            for child in dirs+files:
                p = here/child
                if p.is_symlink():
                    require(p.exists() and d in p.resolve().parents, f'链接失效或越出部门 {p}')
                if child in dirs and here != d:
                    require(key(child) not in known and child not in SHARED and not child.endswith('员工')
                            and not (p/'岗位入口.py').is_file() and not (p/'交接卡.md').is_file()
                            and not (p/LIST).exists(), f'重复或嵌套岗位、公共目录 {p}')
                    if child=='多平台试跑':
                        require(here == d/'汇总与质检', f'公共试跑位置错误 {p}')
                if child in (*DOCS, '使用说明.md', '部门工作规范.md') and p.is_file():
                    for ref in re.findall(r'\]\((<[^>]+>|[^)\s]+)\)', p.read_text(encoding='utf-8')):
                        target = unquote(ref.strip('<>').split('#')[0].split('?')[0])
                        if target and not re.match(r'^\w+:|^//',target):
                            addr = (here/target).resolve()
                            require((addr == root or root in addr.parents) and addr.exists(), f'文件引用失效或越界 {p} → {target}')

def validate_evidence(root, depts, evidence):
    require(len(evidence)>=2, '第 5 步至少需要两个独立部门的验收记录')
    for n, path in evidence.items():
        require(n in depts and len(depts[n]['岗位'])>=2, f'部门未成立 {n}')
        require(isinstance(path, str) and path and not Path(path).is_absolute() and '..' not in Path(path).parts, f'验收文件路径无效 {n}')
        d = root/'departments'/n
        p = real(d/path)
        require(d in p.resolve().parents and p.stat().st_size>0, f'验收记录为空或越界 {n}')

def managed(p, heading, body):
    block = BEGIN+'\n'+'\n'.join(body)+'\n'+END
    if not p.exists():
        return ('# '+heading+'\n\n'+block+'\n').encode()
    old = real(p).read_bytes().decode()
    require(old.count(BEGIN)==old.count(END)==1 and old.index(BEGIN)<old.index(END),
            f'已有手写文件或自动段标记异常，保留原文 {p}')
    return (old.split(BEGIN)[0]+block+old.split(END)[1]).encode()

def navigation(depts, enrolled):
    lines = ['仅表示组织归属。交付验收和正式启用请查交接卡。','']
    for n,m in sorted(depts.items()):
        prefix = 'departments/'+n+'/'
        lines += ['## '+link(n,prefix)+' · '+m['组织状态'],'']
        for r in m['岗位']:
            lines.append('- '+link(r,prefix+r+'/')+' · '+link('交接卡',prefix+r+'/交接卡.md'))
        if m['公共目录']:
            lines.append('- '+' · '.join(link(x,prefix+x) for x in ['部门工作规范.md']+SHARED))
        lines.append('')
    if enrolled:
        lines.append(link('公司管理范围','company/部门花名册.md'))
    return lines

def plan(root, args):
    depts = read_tree(root)
    files, folders = {}, set()
    def fresh(p, text):
        require(not os.path.lexists(p), f'已有文件，保留原件 {p}')
        files[p] = text.encode()
    if args.action == 'add':
        n = name(args.department)
        unique(args.role)
        d = root/'departments'/n
        if n not in depts:
            require(not os.path.lexists(d), f'存在同名目录 {d}')
            folders.update([d.parent, d])
            depts[n] = {'布局':FORMAT,'部门':n,'岗位':[]}
        m = depts[n]
        previous = len(m['岗位'])
        for r in args.role:
            if r in m['岗位']:
                continue
            files[root/handbook.NAME] = handbook.draft(root).encode()
            p = d/r
            require(not os.path.lexists(p), f'同名入口已存在 {p}')
            folders.update([p,p/'考核',p/'运行记录'])
            for doc, title in DOCS.items():
                fresh(p/doc, f'# {r} · {title}\n\n待按实际情况填写。尚无验收结论。\n')
            # Only fresh roles receive a template. No live grants or inherited sources.
            path = Path(__file__).resolve().parents[2]/'collaborate/templates/employee.json'
            card = load(path)
            require(card.get('format')=='collaborate/1' and not card['accept']
                    and not card['materials'] and card['until']==0, '协作模板缺失或已授权')
            card.update(department=n, role=r, id=n+'/'+r)
            fresh(p/'协作配置.json', encoded(card).decode())
            folders.add(p/'协作资料')
            fresh(p/'协作入口.md','# 多轮协作 · new-agent:collaborate\n\n先读 [员工基础工作规范](../../../基础工作规范.md) 和本岗工作规范。本岗已配备团队协作模板。待考核、授权和身份绑定。由宿主选择同一版本的团队程序，禁止直接复制他岗渠道。\n')
            files[p/'交接卡.md'] += ('\n遵循 [员工基础工作规范](../../../基础工作规范.md)，按需使用 new-agent:collaborate。群聊先核实身份、群、权限和收发回执。'
                '见 [协作配置](协作配置.json)。授权、考核、接单与恢复待验，尚未入池。\n').encode()
            m['岗位'].append(r)
        if previous<2<=len(m['岗位']):
            folders.update(d/t for t in SHARED)
            fresh(d/'部门工作规范.md', f'# {n}\n\n待填写共同目标、职责、交付入口、验收和回退记录。\n')
        if previous != len(m['岗位']):
            m['组织状态'] = state(m['岗位'])
            m['公共目录'] = SHARED if len(m['岗位'])>=2 else []
            files[d/LIST] = encoded(m)
    if os.path.lexists(root/handbook.NAME):
        handbook.read_checked(root/handbook.NAME)
    inspect(root, depts)
    org = root/'company'
    scope = org/'管理范围.json'
    evidence = {}
    if org.exists():
        real(org, True)
        evidence = load(scope)
        validate_evidence(root, depts, evidence)
        for f in ('scripts','daily-ceo-brief'):
            real(org/f, True)
        real(org/'老板当前目标.md')
    if args.action == 'org':
        unique(n for n,_ in args.evidence)
        for n,path in args.evidence:
            evidence[n] = path
        validate_evidence(root, depts, evidence)
        if not org.exists():
            folders.update([org,org/'scripts',org/'daily-ceo-brief'])
            fresh(org/'老板当前目标.md', '# 老板当前目标\n\n待用户确认。\n')
        files[scope] = encoded(evidence)
    if evidence:
        roster = org/'部门花名册.md'
        lines = ['已纳入管理的部门与验收依据','']
        for n, path in sorted(evidence.items()):
            base = '../departments/'+n+'/'
            lines.append('- '+link(n,base)+' · '+link('验收记录',base+path))
        files[roster] = managed(roster, '部门花名册',lines)
    require(depts, '尚无登记岗位。首次试跑请用 add 建岗。')
    files[root/INDEX] = managed(root/INDEX, '组织结构',navigation(depts, evidence))
    changes = {}
    for p, data in files.items():
        old = real(p).read_bytes() if os.path.lexists(p) else None
        if old != data:
            changes[p] = (old, data)
    return sorted(folders, key=lambda p: (len(p.parts),str(p))), changes, depts

def write(p, data):
    with tempfile.NamedTemporaryFile(dir=str(p.parent),delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.close()
            tmp.replace(p)
        finally:
            if tmp.exists():
                tmp.unlink()

def audit(root):
    _, diff, tree = plan(root, argparse.Namespace(action='check'))
    require(not diff, '导航或花名册失配，请核对后用 sync 同步 '+', '.join(p.name for p in diff))
    print('PASS 结构检查通过。', '，'.join(f'{n}（{m["组织状态"]}，{len(m["岗位"])} 人）' for n,m in sorted(tree.items())))
    for n,m in sorted(tree.items()):
        for role in m['岗位']:
            print(root/'departments'/n/role)

def apply(root, args):
    dirs, changes, _ = plan(root, args)
    created, written = [], []
    try:
        for d in dirs:
            if not d.exists():
                d.mkdir()
                created.append(d)
            real(d,True)
        for p, (old, data) in changes.items():
            if old is None:
                require(not os.path.lexists(p), f'出现并发写入 {p}')
            else:
                require(real(p).read_bytes()==old, f'文件已经变化 {p}')
            write(p,data)
            written.append(p)
        audit(root)
    except BaseException:
        for p in reversed(written):
            old, data = changes[p]
            if not p.is_symlink() and p.is_file() and p.read_bytes()==data:
                if old is None:
                    p.unlink()
                else:
                    write(p,old)
        for d in reversed(created):
            if not d.is_symlink() and not any(d.iterdir()):
                d.rmdir()
        raise
    print(f'新增目录 {len(created)}，写入文件 {len(written)}。未操作运行服务。')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',required=True,type=Path,help='已获准的公司工作区')
    cmds = parser.add_subparsers(dest='action',required=True)
    add = cmds.add_parser('add',help='登记同一业务的一名或多名员工')
    add.add_argument('--department', required=True)
    add.add_argument('--role',action='append',required=True)
    cmds.add_parser('check',help='只读检查')
    cmds.add_parser('sync',help='按已验证的名册重建导航自动段')
    org = cmds.add_parser('org',help='第 5 步验收后登记公司管理范围')
    org.add_argument('--evidence',nargs=2,action='append',required=True,metavar=('部门','部门内验收文件'))
    args = parser.parse_args()
    root = real(args.root.expanduser(), True).resolve()
    require(root.parent!=root and root!=Path.home().resolve(), '请指定独立公司文件夹')
    require(not (root/'交接卡.md').exists() and not (root/LIST).exists()
            and not (root/'岗位入口.py').exists(), '请指定公司根目录，不能在已有岗位或部门内部建公司')
    for parent in root.parents:
        require(not (parent/LIST).is_file() and not (parent/'交接卡.md').is_file()
                and not ((parent/INDEX).is_file() and (parent/'departments').is_dir()),
                '检测到上层公司或岗位，请使用原公司根目录')
    here = Path(__file__).resolve()
    for p in (root,*root.parents):
        require(not (p/'AGENT_TEAM.md').is_file() and not ((p/'plugin.json').is_file() and (p/'skills').is_dir()),
                '请将公司工作区放在规则库外')
    for p in here.parents:
        if (p/'AGENT_TEAM.md').exists() or ((p/'plugin.json').exists() and (p/'skills').is_dir()):
            require(root != p and p not in root.parents, '不能向规则库内写入业务')
            break
    require(not (root/'AGENT_TEAM.md').exists() and not (root/'plugin.json').exists(), '请指定公司而非规则库')
    lock = root/'.agent-team-layout.lock'
    require(not os.path.lexists(lock), '正在维护或上次中断，请先核对锁和实际状态')
    if args.action=='check':
        audit(root)
        return
    lock.mkdir()
    try:
        apply(root,args)
    finally:
        lock.rmdir()

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError) as e:
        sys.exit('STOP '+str(e))
