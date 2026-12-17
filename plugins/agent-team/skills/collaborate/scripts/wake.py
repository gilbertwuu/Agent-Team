"""Opt-in event adapter for a trusted host. The host authenticates identities.
Only opaque tickets cross the notification channel. Never execute payload text.
"""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import secrets
import sqlite3
import time

import box
from box import dump, require

ROLES = {'request':'peer', 'response':'owner', 'draft':'peer'}
NEXT = {'request':'response', 'response':'draft'}
FIELDS = {'request':{'evidence','limits'}, 'response':{'decision','reason'},
          'draft':{'pass','reason'}}


def fingerprint(cfg):
    return hashlib.sha256(dump(cfg).encode()).hexdigest()


def queue(db, cfg, key, stage, now):
    # Called inside the state transition. A crash cannot lose the pending event.
    db.execute("""CREATE TABLE IF NOT EXISTS wake(
        issue TEXT, stage TEXT, ticket TEXT UNIQUE, config TEXT, created REAL,
        dispatched REAL, accepted REAL, opened REAL, finished REAL, result TEXT,
        PRIMARY KEY(issue,stage))""")
    db.execute('INSERT INTO wake(issue,stage,ticket,config,created) VALUES(?,?,?,?,?)',
               (key,stage,secrets.token_urlsafe(32),fingerprint(cfg),now))


@contextmanager
def transaction(root):
    root = Path(root).resolve()
    path = root/'inbox.db'
    require(path.is_file() and not path.is_symlink(), 'missing inbox')
    db = sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            cfg = box.config(root)
            key = cfg.get('issue')
            task = db.execute('SELECT * FROM tasks WHERE id=?',(key,)).fetchone()
            require(task and task['state'].startswith('event_'), 'no active event')
            body = json.loads(task['payload'])
            require(box.allowed(cfg,'owner','peer',body['cap']), 'revoked')
            stage = task['state'][6:]
            row = db.execute('SELECT * FROM wake WHERE issue=? AND stage=?',(key,stage)).fetchone()
            require(row and row['config']==fingerprint(cfg), 'configuration changed')
            require(time.time()<task['due'], 'expired')
            yield db,task,row
    finally:
        db.close()


def begin(root, request, emit):
    """Owner entry point, after the kit handshake. Never start a second issue."""
    issue = box.config(Path(root))['issue']
    receipt = box.execute(root,'owner','ask_event',issue,request)
    if not receipt['duplicate']:
        receipt['notification'] = dispatch(root,emit)
    return receipt


def dispatch(root, emit):
    """emit(role, envelope) returns True only for a host acceptance receipt."""
    with transaction(root) as (db,task,row):
        if row['dispatched'] is not None:
            return 'accepted' if row['accepted'] else 'unknown'
        stage,ticket = row['stage'],row['ticket']
        db.execute('UPDATE wake SET dispatched=? WHERE ticket=?',(time.time(),ticket))
    # No locks across network calls. An uncertain receipt never launches a retry.
    try:
        ok = emit(ROLES[stage], {'stage':stage,'ticket':ticket}) is True
    except Exception:
        return 'unknown'
    if not ok:
        return 'unknown'
    path = Path(root).resolve()/'inbox.db'
    require(path.is_file() and not path.is_symlink(), 'missing inbox')
    db = sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)
    try:
        with db:
            db.execute('UPDATE wake SET accepted=? WHERE ticket=?',(time.time(),ticket))
    finally:
        db.close()
    return 'accepted'


def authorize(row, actor, event):
    require(row['dispatched'] is not None and actor==ROLES[row['stage']]
            and event=={'stage':row['stage'],'ticket':row['ticket']}, 'wrong event or role')


def take(root, actor, event):
    """Each stage has one reader. Duplicates do no work."""
    with transaction(root) as (db,task,row):
        authorize(row,actor,event)
        require(row['opened'] is None,'already claimed')
        db.execute('UPDATE wake SET opened=? WHERE ticket=?',(time.time(),row['ticket']))
        data = dict(issue=task['id'],due=task['due'],request=json.loads(task['payload']))
        if task['response']:
            data['response'] = json.loads(task['response'])
        if row['stage']=='draft':
            data['draft'] = json.loads(db.execute(
                "SELECT result FROM wake WHERE issue=? AND stage='response'",(task['id'],)
            ).fetchone()[0])
        return data


def submit(root, actor, event, result, emit):
    """Save the result and next notice atomically. No user delivery here."""
    with transaction(root) as (db,task,row):
        authorize(row,actor,event)
        require(row['opened'] is not None,'read first')
        stage,key = row['stage'],task['id']
        require(isinstance(result,dict),'object required')
        stop = set(result)=={'block'}
        require(stop or set(result)==FIELDS[stage],'missing fields')
        for k,v in result.items():
            require(type(v) is bool if k=='pass' else
                    isinstance(v,str) and 0<len(v.strip())<=16000,'invalid result')
        if stage=='response' and not stop:
            require(len(result['decision'].strip())>=60,'short draft')
        now = time.time()
        db.execute('UPDATE wake SET finished=?,result=? WHERE ticket=?',
                   (now,dump(result),row['ticket']))
        response,final = task['response'],None
        if stop or result.get('pass') is False:
            state = 'blocked'
            response = dump({'reason':result.get('block') or result['reason']})
        elif stage=='draft':
            state = 'done'
            final = db.execute("SELECT result FROM wake WHERE issue=? AND stage='response'",
                               (key,)).fetchone()[0]
        else:
            if stage=='request':
                response = dump(result)
            state = 'event_'+NEXT[stage]
            queue(db,box.config(Path(root)),key,NEXT[stage],now)
        db.execute('UPDATE tasks SET state=?,response=?,final=? WHERE id=?',
                   (state,response,final,key))
        db.execute('INSERT INTO events VALUES(NULL,?,?,?,?,0)',(now,actor,key,stage))
    info = {'state':state}
    if state.startswith('event_'):
        info['notification'] = dispatch(root,emit)
    return info


def audit(root):
    """Host-only timing trace without task content or credentials."""
    root = Path(root).resolve()
    path = root/'inbox.db'
    require(path.is_file() and not path.is_symlink(),'missing inbox')
    db = sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db.execute(
            'SELECT stage,created,dispatched,accepted,opened,finished FROM wake ORDER BY rowid')]
    finally:
        db.close()


def deliver_once(root, target, send, lookup, *, authorized=False, preview=True):
    """After kit delivery, a trusted host may forward the exact local artifact.
    Both callbacks receive a stable key, target alias and SHA-256. Send also
    receives the verified bytes. A timeout is reconciled, never auto-replayed.
    """
    import kit
    root = Path(root).resolve()
    cfg = kit.read(kit.child(root,'.agent-team-session'))
    issue = cfg['issue']
    require(cfg['enabled'] is False and root.name=='协作-'+issue, 'close with kit first')
    receipt = kit.read(kit.child(root,'回执.json'))
    require(receipt['issue']==issue and receipt['channel']=='local', 'wrong receipt')
    workspace = root.parents[3]
    artifact = kit.child(kit.child(workspace,'收件箱'),issue+'.md')
    body = artifact.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    require(digest==receipt['sha256'], 'content changed')
    if preview is True:
        return {'state':'preview','sha256':digest}
    require(preview is False and authorized is True and isinstance(target,str)
            and target.strip(), 'delivery not authorized')
    path = kit.child(root,'inbox.db')
    db = sqlite3.connect(path.as_uri()+'?mode=rw',uri=True)
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            state,due = db.execute('SELECT state,due FROM tasks WHERE id=?',(issue,)).fetchone()
            require(state=='done' and time.time()<due,'not approved or expired')
            require(db.execute("SELECT finished FROM wake WHERE issue=? AND stage='draft'",
                               (issue,)).fetchone()[0], 'no review')
            db.execute('CREATE TABLE IF NOT EXISTS delivery(id TEXT PRIMARY KEY, target TEXT, digest TEXT, verified INTEGER)')
            row = db.execute('SELECT target,digest,verified FROM delivery WHERE id=?',(issue,)).fetchone()
            if row:
                require(row[:2]==(target,digest),'destination or content changed')
                if row[2]:
                    return {'state':'verified','duplicate':True}
            else:
                db.execute('INSERT INTO delivery VALUES(?,?,?,0)',(issue,target,digest))
        key = hashlib.sha256(dump([cfg['proofs'],issue,target,digest]).encode()).hexdigest()
        if not row:
            try:
                send(key,target,digest,body)
            except Exception:
                pass
        try:
            ok = lookup(key,target,digest) is True
        except Exception:
            ok = False
        if ok:
            with db:
                db.execute('UPDATE delivery SET verified=1 WHERE id=?',(issue,))
        return {'state':'verified' if ok else 'unknown','duplicate':bool(row)}
    finally:
        db.close()
