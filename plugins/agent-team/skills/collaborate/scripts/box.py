"""Local single-hop mailbox for trusted workers in one workspace."""
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',',':'))

def same_work(left,right):
    # Deadlines are transport parameters, never a new authorization or period.
    return {k:v for k,v in left.items() if k!='ttl'} == {k:v for k,v in right.items() if k!='ttl'}

def config(base):
    marker = base / '.agent-team-session'
    require(not marker.is_symlink() and marker.is_file(), 'session is not configured')
    cfg = json.loads(marker.read_text(encoding='utf-8'))
    require(cfg.get('enabled') is True and cfg.get('mode') == 'local-read-only', 'disabled')
    if 'pool' in cfg or base.parent.name == '.agent-team-pool':
        import pool
        pool.authorize(base, cfg)
    return cfg

def allowed(cfg, src, dst, cap):
    people = cfg['roles']
    return (src != dst and [src,dst,cap] in cfg['verified_links']
            and all(people.get(a,{}).get('qualified') is True for a in (src,dst))
            and cap in people[dst]['capabilities'])

def init(base):
    config(base)
    path = base / 'inbox.db'
    with path.open('xb'):
        pass
    db = sqlite3.connect(path)
    try:
        db.executescript("""
        CREATE TABLE tasks(id TEXT PRIMARY KEY, payload TEXT UNIQUE, state TEXT, gen INTEGER,
                           due REAL, response TEXT, final TEXT);
        CREATE TABLE events(seq INTEGER PRIMARY KEY, at REAL, actor TEXT, id TEXT, op TEXT, gen INTEGER);
        """)
    finally:
        db.close()

def execute(root,actor,op,key='',arg=None):
    base=Path(root).resolve()
    cfg=config(base)
    require(cfg['roles'].get(actor,{}).get('qualified') is True,'unknown or unqualified')
    if cfg.get('issue') and op!='directory':
        require(key in (cfg['issue'],cfg['issue']+'-ping'), 'wrong issue')
    if op=='directory':
        return [{'role':b,'cap':c,'address':cfg['roles'][b]['address']}
                for a,b,c in cfg['verified_links'] if a==actor and allowed(cfg,a,b,c)]
    require(re.fullmatch('[A-Za-z0-9_-]{1,64}',key),'bad id')
    path=base/'inbox.db'
    require(path.is_file() and not path.is_symlink(),'missing local inbox')
    db=sqlite3.connect(path.as_uri()+('?mode=ro' if op=='get' else '?mode=rw'), uri=True,timeout=5)
    db.row_factory=sqlite3.Row
    try:
        with db:
            if op!='get':
                db.execute('BEGIN IMMEDIATE')
            cfg=config(base)
            now=time.time()
            row=db.execute('SELECT * FROM tasks WHERE id=?',(key,)).fetchone()
            if op in ('ask','ask_event'):
                if cfg.get('issue')==key:
                    ping=db.execute('SELECT state,due FROM tasks WHERE id=?',(key+'-ping',)).fetchone()
                    require(ping and ping['state']=='done' and now<=ping['due'],'verify the channel first')
                require(isinstance(arg,dict) and set(arg)=={'to','cap','goal','input','expect','ttl'},'invalid request')
                require(all(isinstance(v,str) and 0<len(v.strip())<=4000 for k,v in arg.items() if k!='ttl'),'invalid text')
                require(type(arg['ttl']) is int and 1<=arg['ttl']<=3600,'invalid deadline')
                if 'pool' in cfg and key==cfg['issue']:
                    import pool
                    record=pool.authorize(base,cfg)
                    pool.ready_for_review(base,record)
                    task=record['request']
                    require(arg['goal']==task['goal'] and arg['input'].startswith(task['scope']+'\n'),'outside pool brief')
                require(allowed(cfg,actor,arg['to'],arg['cap']),'not allowed')
                work=dict(arg,source=actor)
                payload=dump(work)
                require(not row or same_work(json.loads(row['payload']),work),'id conflict')
                if not row:
                    # Small local lab, keep compatibility with the existing SQLite schema.
                    for other in db.execute('SELECT id,state,payload FROM tasks'):
                        if same_work(json.loads(other['payload']),work):
                            return {'id':other['id'],'state':other['state'],'duplicate':True}
                    state='queued'
                    if op=='ask_event':
                        import wake
                        require(cfg.get('issue')==key and actor=='owner' and arg['to']=='peer','verified issue required')
                        wake.queue(db,cfg,key,'request',now)
                        state='event_request'
                    db.execute('INSERT INTO tasks VALUES(?,?,?,0,?,NULL,NULL)',(key,payload,state,now+arg['ttl']))
                    db.execute('INSERT INTO events VALUES(NULL,?,?,?,?,0)',(now,actor,key,'ask'))
                return {'id':key,'state':row['state'] if row else state,'duplicate':bool(row)}
            require(row,'unknown task')
            body=json.loads(row['payload'])
            src,dst=body['source'],body['to']
            require(actor in (src,dst) and allowed(cfg,src,dst,body['cap']),'not allowed')
            state,gen=row['state'],row['gen']
            response,final=row['response'],row['final']
            expired=now>=row['due']
            if op=='get':
                return dict(id=key,state=state,gen=gen,request=body,due=row['due'],expired=expired,
                            response=json.loads(response or 'null'),final=json.loads(final or 'null'))
            require(not expired,'expired')
            if op=='claim':
                require(actor==dst and state=='queued','not claimable')
                state,gen='running',gen+1
            elif op=='recover':
                require(actor==src and gen==1 and state=='running' and arg=={'confirmed_exit':True},'manual check required')
                state='queued'
            elif op in ('reply','block'):
                require(actor==dst and state=='running' and isinstance(arg,dict) and
                        type(arg.get('gen')) is int and gen==arg['gen'],'wrong worker or stale result')
                names={'gen','evidence','limits'} if op=='reply' else {'gen','reason'}
                require(set(arg)==names and all(isinstance(arg[k],str) and arg[k].strip() for k in names-{'gen'}),'incomplete response')
                response=dump(arg)
                state='returned' if op=='reply' else 'blocked'
            elif op=='finish':
                require(actor==src and state=='returned','not ready or not owner')
                require(isinstance(arg,dict) and set(arg)=={'decision','reason'} and
                        all(isinstance(x,str) and x.strip() for x in arg.values()),'missing acceptance')
                final=dump(arg)
                state='done'
            else:
                raise ValueError('unsupported')
            db.execute('UPDATE tasks SET state=?,gen=?,response=?,final=? WHERE id=?',(state,gen,response,final,key))
            db.execute('INSERT INTO events VALUES(NULL,?,?,?,?,?)',(now,actor,key,op,gen))
            return {'id':key,'gen':gen,'state':state}
    finally:
        db.close()

if __name__=='__main__':
    try:
        root,actor,op,*args=sys.argv[1:]
        require(len(args)<=2,'bad arguments')
        raw=args[1] if len(args)==2 else None
        if raw=='-':
            raw=sys.stdin.read()
        print(dump(execute(root,actor,op,args[0] if args else '',json.loads(raw) if raw is not None else None)))
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:
        sys.exit(str(exc))
