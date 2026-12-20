"""Trusted local batch upgrade. No remote calls, credentials, or service changes."""
import base64, contextlib, shutil, sqlite3, subprocess, uuid
from registry import *
import assess

POLICY = pool.HOME+'/policy.json'
ENTRY = '协作入口.md'
PREFIX = pool.HOME+'/engines/'+VERSION
HEADER = '# 多轮协作 · new-agent:collaborate\n'

def safe(root, rel):
    require(not Path(rel).is_absolute() and Path(rel).parts,'路径不符')
    for part in Path(rel).parts:
        root=child(root,part)
    return root

def snapshot(p):
    if not p.exists():
        return None
    require(p.is_file() and p.stat().st_nlink==1,'不接受链接或目录')
    return base64.b64encode(p.read_bytes()).decode()

def atomic(p, encoded):
    if encoded is None:
        p.unlink(missing_ok=True)
        return
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as out:
        out.write(base64.b64decode(encoded,validate=True))
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name,p)

def channel_state(root,old):
    ref=safe(root,pool.HOME+'/group-host/status.json')
    if not old or not ref.is_file():return '未登记'
    data=read(ref)
    if old.get('engine_version')!=VERSION or data.get('version')!=VERSION:return '待切换'
    if data.get('source')!=kit.digest(CODE/'network.py'):return '待验版本'
    return data.get('roles',{}).get(old['id'],'未核实')

def inventory(root):
    policy=safe(root,POLICY)
    rows=read(policy)['members'] if policy.exists() else []
    working=pool.working(policy.parent) if policy.exists() else {}
    result=[]
    for dept,name in pool.roster(root):
        path=kit.actor(root/'departments'/dept,name)
        old=next((x for x in rows if role_path(root,x)==path),{})
        result.append(dict(department=dept,role=name,id=old.get('id'),version=old.get('engine_version'),
            qualified=bool(old and old['id'] in working),available=old.get('available'),
            group=channel_state(root,old),basics=bool(old.get('basics_digest') and old.get('id') in working),card=child(path,CARD).exists(),evidence=old.get('proof',{}).get('evidence')))
    return result

def prepare(root, items, stage):
    require(isinstance(items,list) and items,'缺少明确名单')
    before,after,proofs={},{},{}
    def add(rel, data):
        p=safe(root,rel)
        old=snapshot(p)
        value=base64.b64encode(data).decode()
        if old!=value:
            if old is not None and rel!=POLICY:
                require(p.name==ENTRY and p.read_text().startswith(HEADER),'不覆盖已有文件 '+rel)
            before[rel],after[rel]=old,value
    policy=safe(root,POLICY)
    start=snapshot(policy)
    cfg=read(policy) if start is not None else {'members':[]}
    live=pool.working(policy.parent) if start is not None else {}
    prior={x['id']:x for x in cfg['members']}
    selected={}
    basic=handbook.draft(root).encode()
    (stage/handbook.NAME).write_bytes(basic)
    add(handbook.NAME,basic)
    for item in items:
        card=item['card']
        uid,dept,name=card['id'],card['department'],card['role']
        require(uid not in selected and item.get('reviewed') is True,'身份重复或缺少复核')
        path=kit.actor(child(child(root,'departments'),dept),name)
        require(child(path,'运行记录').is_dir(),'缺少运行记录目录')
        require(not any(role_path(root,x)==path or x['address']=='local:'+uid
                        for k,x in prior.items() if k!=uid),'原岗位或地址已被使用')
        evidence=item['evidence']
        require(evidence.startswith('考核/') and not Path(evidence).name.startswith('协作-'),'需独立岗位凭证')
        proof=kit.existing_proof(path.parent,name,evidence)
        proofs[uid]=proof
        old=prior.get(uid)
        if old:
            require(live.get(uid)==old and old['available'] and old['address']=='local:'+uid
                    and old['proof']==proof and old.get('runtime') in (None,ENGINE)
                    and card['until']<=old['until'],'原登记失效、地址冲突或延长授权')
            require(not old['request'] or card['request'],'不得关闭原发起权')
            require(set(old['skills'])<=set(card['skills']),'不得删减原能力')
        rel=str(path.relative_to(root))
        target=stage/rel
        target.mkdir(parents=True)
        (target/'运行记录').mkdir()
        (target/'协作资料').mkdir()
        shutil.copyfile(path.parent/'部门名册.json',target.parent/'部门名册.json')
        for f,digest in proof['files'].items():
            (target/f).parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(path/f,target/f)
            require(kit.digest(target/f)==digest,'凭证已变更')
        cp=child(path,CARD)
        if cp.exists():
            require(read(cp)==card,'已有配置不同，需单独核实')
            shutil.copyfile(cp,target/CARD)
        else:
            save(target/CARD,card)
        validate(target)
        documents(path,card)
        for f in card['materials']:
            shutil.copy2(path/'协作资料'/f,target/'协作资料'/f)
        add(rel+'/'+CARD,(target/CARD).read_bytes())
        selected[uid]=(dept,name,evidence)
    # Run the common suite once, then bind each assessment to its own proof and receiver probe.
    subprocess.run([sys.executable,'-B',str(SKILL/'tests/collaboration.py')],check=True,timeout=120)
    subprocess.run([sys.executable,'-B',str(SKILL/'tests/network_test.py')],check=True,timeout=120)
    subprocess.run([sys.executable,'-B',str(SKILL/'tests/employee_rules_test.py')],check=True,timeout=120)
    for uid,args in selected.items():
        target,data=assess.report(stage,*args)
        activate(stage,*args)
        name='协作-'+hashlib.sha256(dump(data).encode()).hexdigest()[:24]+'.json'
        marker=target/'考核'/name
        kit.put(marker,data)
        assess.verified(stage,*args)
        add(str(marker.relative_to(stage)),marker.read_bytes())
        text=HEADER+f'\n版本 {VERSION}。先读 [员工基础工作规范](../../../基础工作规范.md) 和本岗工作规范。仅可信宿主可使用，先核对授权。只做内部咨询，不替代原服务或审批。\n\n'
        text+=f'由公司根目录运行 {PREFIX}/skills/collaborate/scripts/runtime.py，参数 --root . --owner {dump(uid)} --issue 唯一事件编号，原话从标准输入读取。\n'
        text+='团队接单后可以继续委托，按需查目录，每岗最多三轮，任务最多八次委托。群内使用同一程序和已验身份逐条公开交接。仅原负责人最终交付。无资料时注明缺口。\n'
        add(str(target.relative_to(stage)/ENTRY),text.encode())
    proposed=pool.working(stage/pool.HOME)
    require(proposed.keys()==selected.keys(),'不完整')
    merged=dict(prior)
    for uid,row in proposed.items():
        old=prior.get(uid,{})
        require(set(old.get('from',[]))<=set(row['from']),'不能丢失原接单关系，需覆盖原协作组')
        require(not old.get('runtime') or row['scopes'][0]==old['scopes'][0],'原用途已变化')
        require(all(x in selected and x in row['from'] for x in row['accept'] if x!='@scope'),'接单对象未授权或不在同一批次')
        row['scopes']=list(dict.fromkeys(row['scopes']+old.get('scopes',[])))
        if old and not old.get('runtime'):
            row['legacy_grants']={k:old[k] for k in ('scopes','request','skills','from')}
        merged[uid]={**old,**row}
    for uid,row in merged.items():
        if uid not in selected:
            require(not set(row['from']).intersection(selected),'有未纳入的关联岗位')
    require(snapshot(policy)==start,'策略已变化')
    new=dict(cfg,members=list(merged.values()))
    if new!=cfg:
        add(POLICY,dump(new).encode())
    source=SKILL.parents[1]
    files=[source/'plugin.json',source/'skills/new-agent/references/workflow.md',source/'skills/new-agent/scripts/layout.py',source/'skills/new-agent/scripts/employee_rules.py',source/'skills/new-agent/references/employee-basics.md',source/'skills/feishu/scripts/public_group.py',source/'skills/feishu/public.md']
    files.extend(f for f in SKILL.rglob('*') if f.is_file() and f.suffix in ('.md','.py','.json'))
    for f in files:
        require(f.resolve()==f,'不复制链接')
        add(PREFIX+'/'+str(f.relative_to(source)),f.read_bytes())
    return dict(version=VERSION,proofs=proofs,before=before,after=after,root=str(root),
                policy=start,expected=new,selected=list(selected))

@contextlib.contextmanager
def locked(root):
    home=child(root,pool.HOME)
    home.mkdir(exist_ok=True)
    lock=child(home,'register.lock')
    lock.mkdir()
    try:
        import fcntl
        with child(home,'consult.lock').open('a') as guard, contextlib.closing(sqlite3.connect(child(home,'leases.db'),timeout=3)) as db:
            fcntl.flock(guard,fcntl.LOCK_EX | fcntl.LOCK_NB)
            db.execute('CREATE TABLE IF NOT EXISTS leases(issue TEXT PRIMARY KEY, entry TEXT)')
            db.execute('BEGIN IMMEDIATE')
            require(not any(x['state']=='reserved' and x['until']>time.time()
                            for x in pool.records(home,db).values()),'尚有在途任务')
            yield
    finally:
        lock.rmdir()

def check_live(root,tx):
    home=root/pool.HOME
    require(read(home/'policy.json')==tx['expected'],'策略不符')
    live=pool.working(home)
    for uid,proof in tx['proofs'].items():
        row=live[uid]
        require(row['proof']==proof and row['engine_version']==VERSION,'资格不符')
        assess.verified(root,proof['department'],proof['name'],proof['evidence'])
        if row['request']:
            team=Team(root,uid)
            team.rules(row)
            team.members()

def commit(root,tx):
    with locked(root):
        require(snapshot(safe(root,POLICY))==tx['policy'],'策略发生变化')
        for rel,data in tx['before'].items():
            require(snapshot(safe(root,rel))==data,'文件已变化')
        if not tx['after']:
            check_live(root,tx)
            return 'unchanged'
        key=uuid.uuid4().hex
        backup=safe(root,pool.HOME+'/migrations')
        backup.mkdir(exist_ok=True)
        save(backup/(key+'.json'),tx)
        changed=[]
        try:
            for rel in sorted(tx['after'],key=lambda f:f==POLICY):
                atomic(safe(root,rel),tx['after'][rel])
                changed.append(rel)
            check_live(root,tx)
        except BaseException:
            for rel in reversed(changed):
                atomic(safe(root,rel),tx['before'][rel])
            raise
        return key

def switch_group(root,ids,adapter):
    '''Trusted host implements prepare, switch, verify and restore. Never load commands from the plan.'''
    require(ids and len(ids)==len(set(ids)),'群入口名单异常')
    state=safe(root,pool.HOME+'/group-host/status.json')
    with locked(root):
        live=pool.working(root/pool.HOME)
        pins={k:live[k] for k in ids}
        require(all(x.get('engine_version')==VERSION and x['available'] for x in pins.values()),'存在未升级或停用岗位')
        for x in pins.values():
            p=x['proof']
            assess.verified(root,p['department'],p['name'],p['evidence'])
        plan=adapter.prepare(pins)
        require(set(plan)==set(ids) and len(set(plan.values()))==len(ids),'群身份缺失或复用')
        old=snapshot(state)
        try:
            adapter.switch()
            roles=adapter.verify()
            require(set(roles)==set(ids) and all(roles.values()),'未核实全部入口')
            require(all(pool.working(root/pool.HOME).get(k)==v for k,v in pins.items()),'切换期间资格变化')
            data=dict(version=VERSION,source=kit.digest(CODE/'network.py'),roles=roles)
            atomic(state,base64.b64encode(dump(data).encode()).decode())
            return data
        except BaseException:
            adapter.restore()
            atomic(state,old)
            raise

def rollback(root,key):
    require(re.fullmatch('[0-9a-f]{32}',key),'批次编号错误')
    tx=read(safe(root,pool.HOME+'/migrations/'+key+'.json'))
    require(tx['root']==str(root) and tx['version']==VERSION,'批次不匹配')
    with locked(root):
        for rel,data in tx['after'].items():
            require(snapshot(safe(root,rel)) in (data,tx['before'][rel]),'发现后续修改，终止回退')
        require(snapshot(safe(root,POLICY)) in (tx['policy'],tx['after'].get(POLICY,tx['policy'])),'策略已有变化')
        for rel in sorted(tx['before'],key=lambda f:f!=POLICY):
            atomic(safe(root,rel),tx['before'][rel])
        return 'restored'

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',type=Path,required=True)
    ap.add_argument('action',choices=['scan','preview','apply','rollback'])
    ap.add_argument('--plan',type=Path)
    ap.add_argument('--batch')
    ap.add_argument('--confirm')
    a=ap.parse_args()
    root=a.root.resolve(strict=True)
    if a.action=='scan':
        print(dump(inventory(root)))
    elif a.action=='rollback':
        print(rollback(root,a.batch))
    else:
        with tempfile.TemporaryDirectory() as tmp:
            tx=prepare(root,read(a.plan),Path(tmp).resolve())
        token=hashlib.sha256(dump(tx).encode()).hexdigest()
        print(dump(dict(version=VERSION,employees=tx['selected'],files=len(tx['after']),confirm=token)))
        if a.action=='apply':
            require(a.confirm==token,'预演与执行不一致')
            print(commit(root,tx))
