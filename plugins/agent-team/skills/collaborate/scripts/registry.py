"""Trusted host only. Register assessed roles, independently from transport."""
import argparse, hashlib, json, os, re, sys, tempfile, time
from datetime import datetime
from pathlib import Path
import box, kit, pool
from kit import child, check as require, read
from box import dump

CODE = Path(__file__).resolve().parent
SKILL = CODE.parent
sys.path.insert(0,str(SKILL.parent/'new-agent/scripts'))
import employee_rules as handbook
sys.path.pop(0)
CARD = '协作配置.json'
ENGINE = 'new-agent:collaborate'
VERSION=read(SKILL.parents[1]/'plugin.json')['version']
require(re.fullmatch(r'[0-9]+[.][0-9]+[.][0-9]+(?:[-+][A-Za-z0-9.-]+)?',VERSION),'版本号无效')
os.umask(0o077)

def save(p, value):
    with p.open('x', encoding='utf8') as out:
        out.write(dump(value))
        out.flush()
        os.fsync(out.fileno())

def role_path(root, row):
    proof = row['proof']
    return kit.actor(child(child(root,'departments'),proof['department']),proof['name'])

def documents(path, card):
    result = []
    total = 0
    for name in card['materials']:
        p = child(child(path,'协作资料'),name)
        require(p.suffix.lower() in ('.txt','.md','.json') and p.is_file(), '只支持指定正文')
        stamp = p.stat()
        total += stamp.st_size
        require(0 < stamp.st_size and total <= 125000 and stamp.st_nlink == 1, '材料为空、链接或超限')
        require(0 <= time.time()-stamp.st_mtime <= 3600*card['max_age_hours'], '材料超时')
        data = p.read_bytes()
        require(len(data)==stamp.st_size and p.stat().st_mtime_ns==stamp.st_mtime_ns,'读取期间资料已变更')
        result.append(dict(file=name, updated=datetime.fromtimestamp(stamp.st_mtime).astimezone().isoformat(),
                           digest=hashlib.sha256(data).hexdigest(), text=data.decode('utf8')))
    return result

def validate(path):
    c = read(child(path,CARD))
    require(set(c)==set(read(SKILL/'templates/employee.json')) and c['format']=='collaborate/1'
            and c['runtime']==ENGINE and c['department']==path.parent.name and c['role']==path.name,
            '配置身份不符')
    require(all(pool.label(c[k]) for k in ['scope','id']) and len(c['scope'])<=220 and
            not c['id'].startswith('@') and type(c['request']) is bool,'配置范围或标识有误')
    for k in ['skills','accept','materials']:
        v=c[k]
        require(isinstance(v,list) and all(map(pool.label,v)) and len(v)==len(set(v)), '清单有误')
    require(all(x=='@scope' or not x.startswith('@') for x in c['accept']),'接单名单异常')
    require(c['request'] or c['skills'],'未指定收发能力')
    require(bool(c['skills'])==bool(c['accept']), '接单能力与许可须同时登记')
    for k,limit in [('rounds',3),('per_skill',2),('minutes',30),('max_age_hours',8760)]:
        require(type(c[k]) is int and 1<=c[k]<=limit,'上限有误')
    require(type(c['until']) is int and c['until']>time.time(),'未授权或已过期')
    return c

class Team:
    def __init__(self,root,owner):
        self.root=Path(root).resolve()
        self.owner=owner
        self.home=child(self.root,pool.HOME)
        row=self.live().get(owner)
        require(row and row['request'] and row.get('available') is True,'发起人暂不可用')
        self.pin=row
        self.scope=row['scopes'][0]
        self.card=validate(role_path(self.root,row))

    def live(self):
        rows=pool.working(self.home)
        return {k:v for k,v in rows.items() if v.get('runtime')==ENGINE}

    def members(self):
        rows=self.live()
        require(rows.get(self.owner)==self.pin, '授权已变化')
        return {k:v for k,v in rows.items() if self.owner in v['from'] and self.scope in v['scopes']
                and k!=self.owner and v['address']=='local:'+k}

    def rules(self, row):
        return handbook.instructions(self.root,child(role_path(self.root,row),'工作规范.md'),row.get('basics_digest'))

def activate(root,department,name,evidence):
    path=kit.actor(child(child(root,'departments'),department),name)
    config=validate(path)
    require(evidence.startswith('考核/') and '待按实际情况填写' not in child(path,'工作规范.md').read_text(),'未完成岗位培训')
    proof=kit.existing_proof(path.parent,name,evidence)
    uid=config['id']
    require(pool.label('local:'+uid),'岗位标识过长')
    row=dict(id=uid,basics_digest=handbook.digest(root),address='local:'+uid,proof=proof,profile_digest=kit.digest(path/CARD),
             runtime=ENGINE,engine_version=VERSION,enabled=True,verified=True,available=True,request=config['request'],
             skills=config['skills'],scopes=['collaborate/1/'+config['scope']],until=config['until'],
             accept=config['accept'],**{'from':[]})
    # This probes a fresh recipient process without passing business data.
    import subprocess
    r=subprocess.run([sys.executable,'-B',str(CODE/'receiver.py'),'probe',str(root),department,name],
                     capture_output=True,text=True,timeout=20,check=True)
    require(json.loads(r.stdout)==[row['address'], row['profile_digest']],'地址未验证')
    home=child(root,pool.HOME)
    home.mkdir(mode=0o700,exist_ok=True)
    lock=home/'register.lock'
    lock.mkdir()
    try:
        p=child(home,'policy.json')
        cfg=read(p) if p.exists() else {'members':[]}
        rows=cfg['members']
        keys=set()
        for old in rows:
            require(old['id'] not in keys,'标识重复')
            keys.add(old['id'])
            if uid==old['id']:
                require(old.get('runtime')==ENGINE and role_path(root,old)==path,'不能接管已有地址')
                require(len(old['scopes'])==1 and not old.get('adapter'),'兼容旧入口的员工须通过批量迁移更新')
            else:
                require(old['address']!=row['address'] and role_path(root,old)!=path,'地址或岗位已占用')
        updated=[x for x in rows if x['id']!=uid]+[row]
        group=[x for x in updated if x.get('runtime')==ENGINE and row['scopes'][0] in x['scopes']]
        requesters={x['id'] for x in group if x['request']}
        for x in group:
            allowed=x['accept']
            x['from']=sorted((requesters if '@scope' in allowed else requesters.intersection(allowed))-{x['id']})
        occupied=[r for r in pool.records(home).values() if r['state']=='reserved' and r['until']>time.time()]
        require(not any(set(r['pins']).intersection(x['id'] for x in group) for r in occupied),'请等本范围委托结束')
        with tempfile.NamedTemporaryFile('w',dir=home,delete=False,encoding='utf8') as f:
            f.write(dump(dict(cfg,members=updated)))
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name,p)
        require(pool.working(home).get(uid)==row,'入池校验失败')
        return dict(registered=uid,scope=config['scope'])
    finally:
        lock.rmdir()

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('--department',required=True)
    ap.add_argument('--role',required=True)
    ap.add_argument('--evidence',required=True)
    ap.add_argument('--activate',action='store_true',required=True,help='仅宿主在复核考核、授权和工具后执行')
    a=ap.parse_args()
    from assess import verified
    verified(a.root.resolve(),a.department,a.role,a.evidence)
    print(dump(activate(a.root.resolve(),a.department,a.role,a.evidence)))
