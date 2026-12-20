"""Trusted workspace only. Match qualified colleagues, lease capacity, bind local inboxes."""
import hashlib
import json
import re
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

import box
from kit import actor, check, child, existing_proof, put, read

HOME = '.agent-team-pool'


def roster(root):
    base = child(root, 'departments')
    result = []
    for path in sorted(base.glob('*/部门名册.json')):
        dept = child(base, path.parent.name)
        data = read(child(dept, path.name))
        names = data['岗位']
        if isinstance(names, dict):
            names = list(names.values())
        check(isinstance(names, list), 'invalid roster')
        for name in sorted(set(names)):
            actor(dept, name)
            result.append([dept.name, name])
    return result


def label(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 256 and value == value.strip()


def working(directory):
    # The host verifies identity, proof content, purpose and availability before writing policy.
    base = child(directory.parent, 'departments')
    members = {}
    seats, people = set(), set()
    for row in read(child(directory, 'policy.json'))['members']:
        uid, seat = row['id'], row['address']
        proof = row['proof']
        person = (proof['department'], proof['name'])
        check(label(uid) and label(seat) and uid not in members and seat not in seats
              and person not in people, 'duplicate or invalid identity')
        people.add(person)
        seats.add(seat)
        members[uid] = None
        if row.get('enabled') is not True or row.get('verified') is not True:
            continue
        if type(row['until']) is not int or row['until'] <= time.time():
            continue
        for field in ('skills', 'scopes', 'from'):
            check(isinstance(row[field], list) and all(map(label, row[field])), 'bad grant')
        try:
            if row.get('runtime')=='new-agent:collaborate':
                if 'basics_digest' in row:
                    basic=child(directory.parent,'基础工作规范.md')
                    if basic.stat().st_nlink!=1 or hashlib.sha256(basic.read_bytes()).hexdigest()!=row['basics_digest']:
                        continue
                profile=child(actor(child(base,person[0]),person[1]),'协作配置.json')
                if hashlib.sha256(profile.read_bytes()).hexdigest()!=row['profile_digest']:
                    continue
            if existing_proof(child(base, person[0]), person[1], proof['evidence']) != proof:
                continue
        except (ValueError, KeyError, OSError):
            continue
        members[uid] = row
    return {uid: row for uid, row in members.items() if row}


def normalize(req):
    check(set(req) == {'issue','owner','scope','goal','needs','review','ttl'}, 'wrong fields')
    check(all(label(req[k]) for k in ('issue','owner','scope','goal')) and
          re.fullmatch('[A-Za-z0-9_-]{1,48}', req['issue']), 'invalid request')
    check(type(req['ttl']) is int and 1 <= req['ttl'] <= 3600, 'invalid ttl')
    check(isinstance(req['needs'], list) and all(map(label, req['needs'])), 'invalid needs')
    check(req['review'] is None or label(req['review']), 'invalid review')
    return dict(req, needs=sorted(set(req['needs'])))


def match(req, members, occupied):
    """Minimum distinct helpers. A dedicated reviewer cannot also produce evidence."""
    owner, scope, review = req['owner'], req['scope'], req['review']
    # Additional consultation rights must not extend a pre-existing business workflow.
    members = {k: ({**v, **v['legacy_grants']} if scope in v.get('legacy_grants',{}).get('scopes',[]) else v)
               for k,v in members.items()}
    if owner not in members or scope not in members[owner]['scopes'] or members[owner].get('request') is not True:
        return dict(state='blocked', reason='owner or scope not authorized')
    if not req['needs'] and review is None:
        return dict(state='solo')
    peers = {uid: set(row['skills']) for uid, row in members.items()
             if uid != owner and owner in row['from'] and scope in row['scopes']}
    needs = frozenset(req['needs'])

    def select(choices):
        best = None
        for reviewer in ([None] if not review else sorted(k for k in choices if review in peers[k])):
            # Keep one shortest path per distinct subset of capabilities.
            helpers = sorted(choices - {reviewer})
            if not needs:
                return (), reviewer
            solo = next((uid for uid in helpers if needs <= peers[uid]), None)
            if solo:
                return (solo,), reviewer
            if not needs <= set().union(*(peers[uid] for uid in helpers)):
                continue
            # Mandatory specialists are fixed before searching optional combinations.
            required = set()
            for cap in needs:
                qualified = [uid for uid in helpers if cap in peers[uid]]
                if len(qualified) == 1:
                    required.add(qualified[0])
            covered = needs & set().union(*(peers[uid] for uid in required))
            paths = {covered: tuple(sorted(required))}
            for uid in helpers:
                if uid in required:
                    continue
                for mask, path in list(paths.items()):
                    key, candidate = mask | (needs & peers[uid]), path + (uid,)
                    if key not in paths or len(candidate) < len(paths[key]):
                        paths[key] = candidate
            if needs in paths and (best is None or len(paths[needs]) < len(best[0])):
                best = (paths[needs], reviewer)
        return best

    choices = set(peers)
    ready = {k for k, v in members.items() if v.get('available') is True} - occupied
    chosen = select(choices & ready) if owner in ready else None
    if chosen is None:
        if select(choices) is not None:
            return dict(state='wait', reason='busy or unavailable')
        missing = (needs | ({review} if review else set())) - set().union(*peers.values())
        return dict(state='blocked', missing=sorted(missing), reason='qualification, grant or separation gap')
    path, reviewer = chosen
    jobs = {k: [] for k in path}
    for cap in req['needs']:
        jobs[next(k for k in path if cap in peers[k])].append(cap)
    if reviewer:
        jobs[reviewer] = [review]
    return dict(state='ready', jobs=jobs, reviewer=reviewer)


def pinned(members, ids):
    return {k: hashlib.sha256(box.dump(members[k]).encode()).hexdigest() for k in ids}


def valid(record, members):
    ids = record['pins'].keys()
    return (record['state'] == 'reserved' and time.time() < record['until']
            and ids <= members.keys() and record['pins'] == pinned(members, ids))


def branches(record):
    for uid in sorted(record['jobs'], key=lambda k: (k == record['reviewer'], k)):
        caps = record['jobs'][uid]
        for cap in caps:
            key = hashlib.sha256(box.dump([record['request']['issue'], uid, cap]).encode()).hexdigest()[:40]
            yield key, uid, cap


def config(record, members, key, uid, cap):
    owner, peer = members[record['request']['owner']], members[uid]
    def role(row, skills):
        return dict(name=row['proof']['name'], address=row['address'], qualified=True, capabilities=skills)
    return dict(issue=key, pool=record['request']['issue'], enabled=True, mode='local-read-only',
                roles=dict(owner=role(owner, []), peer=role(peer, [cap])),
                verified_links=[['owner','peer',cap]])


def authorize(base, cfg):
    directory = base.parent
    check(directory.name == HOME and base.name == cfg['issue'], 'invalid inbox')
    record = records(directory).get(cfg['pool'])
    members = working(directory)
    check(record and valid(record, members), 'lease closed, stale or revoked')
    check(any(key == base.name and config(record, members, key, uid, cap) == cfg
              for key, uid, cap in branches(record)), 'wrong assignment')
    return record


def records(directory, db=None):
    if db is None:
        path = child(directory, 'leases.db')
        if not path.exists():
            return {}
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)) as conn:
            return records(directory, conn)
    return {key: json.loads(value) for key, value in db.execute('SELECT issue, entry FROM leases')}


def ready_for_review(base, record):
    assignments = list(branches(record))
    if not any(k == base.name and uid == record['reviewer'] for k,uid,_ in assignments):
        return
    for key, uid, _ in assignments:
        if uid != record['reviewer']:
            item = box.execute(child(base.parent,key), 'owner', 'get', key)
            check(item['state']=='done' and not item['expired'], 'evidence not ready')


def run(op, arg, root=None):
    root = Path.cwd() if root is None else root.resolve()
    if op == 'list':
        return roster(root)
    directory = child(root, HOME)
    if op == 'finish':
        check(set(arg)=={'issue','decision'} and label(arg['issue']) and isinstance(arg['decision'], str)
              and 60 <= len(arg['decision'].strip()) <= 16000, 'need issue and complete decision')
    elif op == 'release':
        check(set(arg) == {'issue'} and label(arg['issue']), 'issue required')
    else:
        check(op in ('plan','reserve','open'), 'unknown operation')
        arg = normalize(arg)
    if op not in ('finish','release') and not child(directory, 'policy.json').is_file():
        return dict(state='blocked', reason='no host policy')
    if op == 'plan':
        return decide(arg, records(directory), working(directory))
    path = child(directory, 'leases.db')
    check(path.exists() or op == 'reserve', 'unknown issue')
    with closing(sqlite3.connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS leases(issue TEXT PRIMARY KEY, entry TEXT)')
        index = records(directory, db)
        key = arg['issue']
        if op == 'release':
            check(key in index, 'unknown issue')
            if index[key]['state'] in ('released', 'done'):
                return dict(state=index[key]['state'], duplicate=True)
            entry = dict(index[key], state='released')
        elif op == 'finish':
            entry = index[key]
            if entry['state']=='done':
                check(entry['decision']==arg['decision'], 'conflicting decision')
                return dict(state='done', duplicate=True)
            check(valid(entry, working(directory)), 'not active')
            for branch, peer, cap in branches(entry):
                base = child(directory, branch)
                item = box.execute(base, 'owner', 'get', branch)
                check(item['state']=='done' and not item['expired'] and item['response']
                      and item['final'], 'incomplete evidence')
                if peer == entry['reviewer']:
                    import wake
                    events = wake.audit(base)
                    check(events and events[-1]['stage']=='draft' and events[-1]['finished']
                          and item['final']['decision']==arg['decision'], 'exact draft review required')
            check(valid(entry, working(directory)), 'authorization changed')
            entry = dict(entry, state='done', decision=arg['decision'])
        else:
            members = working(directory)
            entry = decide(arg, index, members)
            if op == 'open':
                check(entry['state'] == 'reserved', 'no live reservation')
                return open_inboxes(directory, entry, members)
            if entry['state'] != 'ready':
                return entry
            ids = [arg['owner'], *entry['jobs']]
            limit = min([time.time()+arg['ttl']] + [members[i]['until'] for i in ids])
            entry.update(request=arg, state='reserved', pins=pinned(members, ids), until=limit)
        db.execute('INSERT OR REPLACE INTO leases VALUES (?,?)', (key, box.dump(entry)))
        return entry


def decide(req, index, members):
    existing = index.get(req['issue'])
    if existing:
        check(existing['request'] == req, 'issue conflict')
        if existing['state'] in ('released','done'):
            return dict(state=existing['state'], duplicate=True)
        if valid(existing, members):
            return dict(existing, duplicate=True)
        return dict(state='blocked', reason='expired or changed')
    # Keep capacity quarantined on early revocation until release or original expiry.
    busy = {k for r in index.values() if r['state']=='reserved' and r['until']>time.time()
            for k in r['pins']}
    return match(req, members, busy)


def open_inboxes(directory, record, members):
    links = []
    for key, uid, cap in branches(record):
        base = child(directory, key)
        base.mkdir(mode=0o700, exist_ok=True)
        put(child(base, '.agent-team-session'), config(record, members, key, uid, cap))
        if not child(base, 'inbox.db').exists():
            box.init(base)
        links.append(dict(peer=uid, cap=cap, issue=key, inbox=str(base)))
    return dict(state='open', links=links)


if __name__ == '__main__':
    try:
        action = sys.argv[1]
        print(box.dump(run(action, {} if action=='list' else json.load(sys.stdin))))
    except (ValueError, IndexError, KeyError, TypeError, OSError, sqlite3.Error) as error:
        sys.exit('pool stopped: '+str(error))
