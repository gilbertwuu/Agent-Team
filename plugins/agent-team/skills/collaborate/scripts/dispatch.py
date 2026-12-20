"""Bounded owner-led consultation. Transport and delivery stay with the host."""
from concurrent.futures import ThreadPoolExecutor
import difflib, subprocess, unicodedata
from registry import *
import decide

def norm(value):
    return re.sub(r'[\W_]+','',unicodedata.normalize('NFKC',value).casefold())

def limit(card,requests,history):
    if len(history)>=card['rounds']:
        return '达到本次协作轮数上限'
    seen=set()
    for job in requests:
        cap=job['能力']
        require(cap not in seen and all(isinstance(job[k],str) and 0<len(job[k].strip())<=3400
                    for k in ('问题','验收要求')),'委托重复或不完整')
        seen.add(cap)
        old=[j for h in history for j in h['委托'] if j['能力']==cap]
        if len(old)>=card['per_skill']:
            return '该能力已达到咨询次数上限'
        for j in old:
            a,b=norm(j['问题']),norm(job['问题'])
            if a==b or difflib.SequenceMatcher(None,a,b,autojunk=False).ratio()>=0.965:
                return '重复问题，已停止追加'
    return ''

def deliver_to_inbox(team,branch,job,deadline,transport=None):
    inbox,key,who=branch['inbox'],branch['issue'],branch['peer']
    def owner(op,num,data=None):
        return box.execute(inbox,'owner',op,num,data)
    def exchange(num,payload):
        seconds=min(int(deadline-time.monotonic())-30,280)
        require(seconds>1,'超时')
        require(not owner('ask',num,payload)['duplicate'],'重复任务')
        if transport:
            transport(team,who,num,seconds)
        else:
            subprocess.run([sys.executable,'-B',str(CODE/'receiver.py'),'receive',
                           str(team.root),team.owner,who,num,str(seconds)],
                           check=True,stdin=subprocess.DEVNULL,timeout=seconds)
        result=owner('get',num)
        require(result['state']=='returned' and not result['expired'] and
                result['request']['input']==payload['input'],'回信受阻或过期')
        return result['response']
    ping=key+'-ping'
    base=dict(to='peer',cap=branch['cap'],ttl=1800)
    ack=exchange(ping,dict(base,goal='无数据握手',input=ping,expect='ack'))
    require(ack['evidence']=='ack:'+ping,'握手失败')
    owner('finish',ping,dict(decision='ack',reason='地址与回执一致'))
    data=exchange(key,dict(base,goal='核对本项委托的必要证据',input=team.scope+'\n'+job['问题'],expect=job['验收要求']))
    return dict(员工=who,能力=branch['cap'],证据=data['evidence'],局限=data['limits'])

def run(team,issue,task,planner=decide.choose,transport=None):
    import fcntl
    with child(team.home,'consult.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_SH | fcntl.LOCK_NB)
        return _run(team,issue,task,planner,transport)

def _run(team,issue,task,planner,transport):
    """Caller authenticates owner and stable event ID, then handles one final result."""
    require(re.fullmatch('[A-Za-z0-9_-]{1,40}',issue) and isinstance(task,str) and
            0<len(task.strip())<=16000,'任务或编号异常')
    parent=child(role_path(team.root,team.pin),'运行记录')
    folder=child(parent,'collab-'+issue)
    folder.mkdir(mode=0o700,exist_ok=False)
    save(folder/'task.json',dict(owner=team.owner,task=task))
    deadline=time.monotonic()+team.card['minutes']*60
    pins={team.owner:team.pin}
    history=[]
    def verify():
        rows=team.live()
        require(time.monotonic()<deadline and all(rows.get(k)==row for k,row in pins.items()),
                '超时、资格或授权已有变化')
    def assess(active='',stop=''):
        verify()
        left=int(deadline-time.monotonic())
        require(left>1,'超时')
        plan,trace=planner(team,task,history,active,left,stop)
        verify()
        jobs=plan['委托']
        require(isinstance(jobs,list) and isinstance(plan['理由'],str) and plan['理由'].strip(),'判断字段不全')
        if jobs:
            require(not stop and any(c.get('tool')=='collaborate' and c.get('ok') for c in trace),'未加载规则或已停止')
            caps={s for row in team.members().values() for s in row['skills']}
            require(all(j['能力'] in caps for j in jobs),'越权能力')
        else:
            require(isinstance(plan['答复'],str) and 0<len(plan['答复'].strip())<=15000,'缺少成品或超长')
        label=str(len(history))+('-stop' if stop else '')
        save(folder/('decision-'+label+'.json'),dict(plan=plan,calls=trace,stop=stop))
        return plan
    def finish(plan):
        verify()
        out=dict(issue=issue,owner=team.owner,answer=plan['答复'],rounds=[
            [r['员工'] for r in h['回信']] for h in history])
        save(folder/'final.json',out)
        return out
    plan=assess()
    while plan['委托']:
        why=limit(team.card,plan['委托'],history)
        if why:
            return finish(assess(stop=why))
        requests={j['能力']:j for j in plan['委托']}
        num=len(history)+1
        key=hashlib.sha256(dump([team.owner,issue,num]).encode()).hexdigest()[:40]
        req=dict(owner=team.owner,issue=key,scope=team.scope,goal='核对本项委托的必要证据',
                 needs=list(requests),review=None,ttl=1800)
        preview=pool.run('plan',req,team.root)
        save(folder/f'match-{num}.json',dict(key=key,state=preview['state'],jobs=preview.get('jobs',{})))
        if preview['state'] in ('blocked','wait'):
            return finish(assess(stop='本轮岗位忙碌或授权不足，仅按已有证据作答'))
        require(preview['state']=='ready' and set(preview['jobs'])<=team.members().keys(),'不可重复发单或人员不可用')
        lease=pool.run('reserve',req,team.root)
        require(lease['state']=='reserved' and not lease.get('duplicate'),'占用失败')
        try:
            links=pool.run('open',req,team.root)['links']
            eligible=team.members()
            for branch in links:
                uid=branch['peer']
                require(branch['cap'] in eligible[uid]['skills'],'岗位能力不符')
                pins.setdefault(uid,eligible[uid])
            verify()
            with ThreadPoolExecutor(max_workers=4) as executor:
                replies=list(executor.map(lambda x: deliver_to_inbox(team,x,requests[x['cap']],deadline,transport),links))
            entry=dict(委托=plan['委托'],回信=replies)
            save(folder/f'evidence-{num}.json',entry)
            history.append(entry)
            stop=limit(team.card,[],history)
            if deadline-time.monotonic()<75:
                stop='本轮剩余时间不足以再次委托'
            plan=assess(key,stop)
            if plan['委托']:
                why=limit(team.card,plan['委托'],history)
                if why:
                    plan=assess(key,why)
            verify()
            reason=plan['理由']
            decision=('内部阶段验收。本次委托已收齐回信，记录本轮证据与限制。由原发起人继续处理后续缺口。阶段结果不向外发送。\n'+
                dump(entry)[:11500]+'\n下一轮依据：'+reason[:1200]) if plan['委托'] else plan['答复']
            if len(decision.strip())<60:
                decision+='\n内部验收记录。原发起人已核对本轮委托范围、回信、证据及其局限。以上文本为最终答复。以下验收理由只供内部留存，不经渠道重复交付。\n'+reason[:500]
            for link in links:
                box.execute(link['inbox'],'owner','finish',link['issue'],dict(decision=decision,reason=reason))
            require(pool.run('finish',dict(issue=key,decision=decision),team.root)['state']=='done','关单失败')
        finally:
            pool.run('release',dict(issue=key),team.root)
    return finish(plan)
