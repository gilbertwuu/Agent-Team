"""Local onboarding and one-time collaboration for trusted peers. No network or permanent service."""
import hashlib
import json
import os
import re
import secrets
import sys
from pathlib import Path
import box

def check(ok, message):
    if not ok:
        raise ValueError(message)

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def put(p,data):
    body=(json.dumps(data,ensure_ascii=False,indent=2)+'\n').encode()
    if p.exists():
        check(p.read_bytes()==body,'existing record differs: '+str(p))
        return
    with p.open('xb') as f:
        f.write(body)

def child(root,name):
    check(isinstance(name,str) and name not in ('','.','..') and Path(name).name==name,'invalid name')
    p=root/name
    check(p.resolve()==p,'symlink forbidden')
    return p

def actor(dept,name):
    path=child(dept,name)
    roster=read(child(dept,'部门名册.json'))['岗位']
    names=roster.values() if isinstance(roster,dict) else roster
    check(name in names and path.is_dir(),'not in roster')
    return path

def grade(exam):
    test,keys,ans=[read(child(exam,n+'.json')) for n in ('题面','答案','答卷')]
    check(len(test)==len(ans)==len(keys)==10 and all(type(v)==int for v in keys)
          and sorted(keys)==[0]*5+[1]*5,'invalid exam')
    check(all(type(a)==list and len(a)==2 and type(a[0])==int and a[0] in (0,1)
              and isinstance(a[1],str) and a[1].strip() for a in ans),'incomplete answer')
    bank=read(child(exam,'试题库.json'))
    check(len(set(test))==10 and sorted(zip(test,keys))==sorted(map(tuple,bank))
          and test!=[v[0] for v in bank] and len(set(keys[:5]))==2,'check exam order and bank')
    ok=[v[0]==k for v,k in zip(ans,keys)]
    evidence={n:digest(child(exam,n+'.json')) for n in ['题面','答案','答卷']}
    result=dict(score=sum(ok),correct=ok,evidence=evidence)
    put(child(exam,'成绩.json'),result)
    check(sum(ok)>=9,'score below 9')
    return result

def qualify(role):
    exam=child(role,'考核')
    check(child(exam,'成绩.json').is_file(),'grade first')
    grade(exam)
    proof={}
    for p in [child(role,'工作规范.md'),child(role,'交接卡.md')]+[child(exam,f+'.md') for f in ['样稿','正反例','新稿']]:
        check(p.is_file() and p.read_text().strip(),'missing evidence '+str(p))
        if p.name!='交接卡.md':
            proof[p.name]=digest(p)
    check(proof['样稿.md']!=proof['新稿.md'],'repeat of training sample')
    proof['成绩']=digest(exam/'成绩.json')
    return proof

def existing_proof(dept,name,evidence):
    # Host verifies the meaning and scope before connecting. Pin its local evidence.
    role=actor(dept,name)
    proof={}
    for label in ('工作规范.md',evidence):
        p=role
        check(isinstance(label,str) and label.strip() and not Path(label).is_absolute(),'relative evidence required')
        for part in Path(label).parts:
            p=child(p,part)
        check(p.is_file() and p.stat().st_size>0,'missing qualification evidence')
        proof[label]=digest(p)
    check(len(proof)==2 and p!=role/'工作规范.md','separate qualification evidence required')
    return dict(department=dept.name,name=name,evidence=evidence,files=proof)

def run(op,department,*args):
    dept=child(child(Path.cwd(),'departments'),department)
    if op in ('paper','grade'):
        name,=args
        exam=child(actor(dept,name),'考核')
        if op=='grade':
            return grade(exam)
        bank=read(child(exam,'试题库.json'))
        check(len(bank)==10 and all(isinstance(row,list) and len(row)==2 and
            isinstance(row[0],str) and row[0].strip() and type(row[1])==int for row in bank)
            and len({row[0] for row in bank})==10 and sorted(row[1] for row in bank)==[0]*5+[1]*5,'need ten distinct cases, five of each')
        if not child(exam,'题面.json').exists():
            original=bank[:]
            for _ in range(100):
                secrets.SystemRandom().shuffle(bank)
                if bank!=original and len({v for _,v in bank[:5]})==2:
                    break
            else:
                raise ValueError('unable to shuffle exam')
            put(child(exam,'题面.json'),[x[0] for x in bank])
            put(child(exam,'答案.json'),[x[1] for x in bank])
        paper=read(child(exam,'题面.json'))
        check(sorted(zip(paper,read(child(exam,'答案.json'))))==sorted(map(tuple,bank)),'bank changed')
        return paper
    issue=args[0]
    check(re.fullmatch('[A-Za-z0-9_-]{1,48}',issue),'invalid issue')
    qa=child(dept,'汇总与质检')
    lab=child(qa,'协作-'+issue)
    marker=child(lab,'.agent-team-session')
    if op in ('open','connect'):
        if op=='open':
            _,owner,peer,cap,addr=args
            check(owner!=peer,'distinct roles required')
            proofs={n:qualify(actor(dept,n)) for n in (owner,peer)}
        else:
            _,owner,first,other,peer,second,cap,addr=args
            target=child(dept.parent,other)
            check((department,owner)!=(other,peer),'distinct roles required')
            proofs=dict(owner=existing_proof(dept,owner,first),peer=existing_proof(target,peer,second))
        check(cap.strip() and addr.strip(),'missing capability or address')
        qa.mkdir(exist_ok=True)
        lab.mkdir(exist_ok=True)
        cfg=dict(mode='local-read-only',enabled=True,issue=issue,proofs=proofs,origin=op,
          roles={'owner':dict(name=owner,qualified=True,address='host',capabilities=['验收交付']),
                 'peer':dict(name=peer,qualified=True,address=addr,capabilities=[cap])},
          verified_links=[['owner','peer',cap]])
        put(marker,cfg)
        if not child(lab,'inbox.db').exists():
            box.init(lab)
        return dict(inbox=str(lab),directory=box.execute(lab,'owner','directory'))
    check(op=='deliver','unknown operation')
    _,=args
    cfg=read(marker)
    check(cfg['issue']==issue,'wrong issue')

    record=child(lab,'回执.json')
    out=child(Path.cwd(),'收件箱')
    dest=child(out,issue+'.md')
    if not cfg['enabled']:
        check(record.is_file() and dest.is_file() and digest(dest)==read(record)['sha256'],'closed or changed')
        return dict(duplicate=True,receipt=read(record))
    for n,proof in cfg['proofs'].items():
        if cfg['origin']=='connect':
            actual=existing_proof(child(dept.parent,proof['department']),proof['name'],proof['evidence'])
        else:
            actual=qualify(actor(dept,n))
        check(actual==proof,'qualification changed')
    for key in (issue+'-ping',issue):
        item=box.execute(lab,'owner','get',key)
        check(item['state']=='done' and not item['expired'] and item['request']['source']=='owner'
              and item['request']['to']=='peer' and item['response'] and item['final'],'pending or expired')
    copy=item['final']['decision']
    check(len(copy.strip())>=60,'missing final report')
    out.mkdir(exist_ok=True)
    if not dest.exists():
        tmp=child(lab,'成品-'+secrets.token_hex(8))
        try:
            with tmp.open('xb') as f:
                f.write(copy.encode())
            os.link(tmp,dest)
        finally:
            tmp.unlink(missing_ok=True)
    check(dest.read_bytes()==copy.encode(),'different content at destination')
    receipt=dict(issue=issue,channel='local',file=str(dest.relative_to(Path.cwd())),sha256=digest(dest))
    put(record,receipt)
    cfg['enabled']=False
    tmp=child(lab,'.close-'+secrets.token_hex(8))
    put(tmp,cfg)
    tmp.replace(marker)
    return receipt

if __name__=='__main__':
    try:
        os.umask(0o077)
        print(json.dumps(run(*sys.argv[1:]),ensure_ascii=False))
    except (OSError,IndexError,KeyError,TypeError,ValueError) as exc:
        sys.exit(str(exc))
