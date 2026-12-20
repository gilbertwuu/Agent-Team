"""One bounded team conversation. Only authenticated host callbacks can publish events."""
import contextlib, fcntl, threading, sqlite3, difflib
from concurrent.futures import ThreadPoolExecutor
from registry import *
import decide
from dispatch import norm

class Cancelled(Exception): pass
class Changed(Exception): pass
class DeliveryError(Exception): pass

def choose(team, query, limit, active):
    schema=decide.schema
    shape=schema(理由=str,答复=str,委托=dict(type='array',items=schema(同事=str,能力=str,问题=str)))
    rules=decide.BOUNDARY+'你是'+team.owner+'。\n'+team.rules(team.pin)+"""
本次仅限获准的内部协作。工具仅在允许委托时可用。严格遵守本岗职责、数据范围和本轮允许委托标记，只使用获准资料。每项委托必须逐字采用本轮工具返回的同事名和能力。只提交一两句可公开的问题及必要背景，不写@和内部标识。渠道由宿主控制，只有初始负责人最终交付。
理由仅写一句公开依据。委托时答复留空。禁止把计划当成果。交付时委托为空。只用简体中文，引用只用所给原链。不附协作签名。给同事的答复限240字，给用户的最终答复限900字。"""
    return decide.model(rules,query,shape,min(200,limit),team if query['允许委托'] else None,active)

class Conversation:
    def __init__(self,team,issue,task,publish,source=None,control=None,planner=choose,eligible=None):
        require(re.fullmatch('[A-Za-z0-9_-]{1,40}',issue) and isinstance(task,str) and 0<len(task.strip())<=16000,'任务不符')
        self.team,self.issue,self.task=team,issue,task
        self.publish,self.source,self.control,self.planner=publish,source,control,planner
        self.eligible=eligible
        self.key='net-'+hashlib.sha256(dump([team.owner,issue]).encode()).hexdigest()[:36]
        self.folder=child(child(role_path(team.root,team.pin),'运行记录'),'collab-'+issue)
        self.end=time.time()+team.card['minutes']*60
        self.pins={team.owner:team.pin}
        self.guard=threading.RLock()
        self.events=[];self.used=[];self.steps=0;self.revision=0;self.stopped=False
        self.cache={}
    def claim(self,uid,row):
        with self.guard:
            path=child(self.team.home,'leases.db')
            with contextlib.closing(sqlite3.connect(path,timeout=6)) as db,db:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE IF NOT EXISTS leases(issue TEXT PRIMARY KEY, entry TEXT)')
                records=pool.records(self.team.home,db)
                current=records.get(self.key)
                if current:
                    require(current['state']=='reserved' and current['until']>time.time() and current['pins']==pool.pinned(self.pins,self.pins),'占用已变化')
                else: require(not self.events and uid==self.team.owner,'占用缺失')
                require(not any(k!=self.key and r['state']=='reserved' and r['until']>time.time()
                                and uid in r['pins'] for k,r in records.items()),'同事正忙')
                require(self.team.live().get(uid)==row and row['available'] and row.get('engine_version')==VERSION,'岗位不可用')
                self.pins[uid]=row
                rec=dict(state='reserved',until=self.end,pins=pool.pinned(self.pins,self.pins),jobs={},
                         reviewer=None,request=dict(owner=self.team.owner,issue=self.key,scope=self.team.scope))
                db.execute('INSERT OR REPLACE INTO leases VALUES (?,?)',(self.key,dump(rec)))
    def verify(self,rev):
        if self.stopped:raise Cancelled()
        if self.control:
            action,extra=self.control()
            if action=='stop':
                self.stopped=True
                raise Cancelled()
            if action=='update':
                require(0<len(extra)<=6000 and self.revision<4,'补充超限')
                self.task+='\n本人补充（优先于旧要求）：'+extra
                self.revision+=1
                save(self.folder/f'update-{self.revision}.json',dict(text=extra))
        if rev!=self.revision:raise Changed()
        rows=self.team.live()
        require(time.time()<self.end and all(rows.get(k)==v for k,v in self.pins.items()),'已超时或资格发生变化')
    def send(self,kind,who,to,body,rev):
        with self.guard:
            self.verify(rev)
            require(isinstance(body,str) and body.strip() and len(body)<=16000,'缺少有效内容')
            ev=dict(step=len(self.events)+1,kind=kind,actor=who,to=to,text=body.strip())
            save(self.folder/('out-%02d.json'%ev['step']),ev)
            try:
                receipt=self.publish(dict(ev))
                require(receipt.get('verified') is True,'未确认送达')
                save(self.folder/('ack-%02d.json'%ev['step']),receipt)
            except Exception as exc:
                self.stopped=True
                raise DeliveryError('未确认交接，禁止重发') from exc
            self.events.append(ev)
    def work(self,team,question,chain,rev):
        uid=team.owner
        depth=len(chain)
        with self.guard:
            self.verify(rev)
        if uid not in self.cache:
            p=role_path(team.root,team.pin)
            material=documents(p,team.card)
            if self.source:
                material+=self.source(uid,team.pin,question)
            require(len(dump(material).encode())<=140000,'资料超限')
            self.cache[uid]=material
        replies=[]
        reason=''
        for turn in range(team.card['rounds']+1):
            with self.guard:
                self.verify(rev)
                peers={k:v for k,v in team.members().items() if v['available'] and v.get('engine_version')==VERSION
                       and (self.eligible is None or k in self.eligible)}
                can=bool(peers and not reason and depth<4 and turn<team.card['rounds'] and
                         len(self.used)<8 and uid not in chain and self.end-time.time()>90)
                data=dict(本人任务=self.task if not depth else '只处理转交子问题。原始目标和来源限制（不得扩大范围）：'+self.task[:1600],
                          当前委托=question,职责='负责最终交付' if not depth else '反馈给'+chain[-1],
                          上游=list(chain),本人补充=self.task.split('本人补充（优先于旧要求）：')[1:],
                          已有答复=replies,已发问题=[(a,b,q) for a,b,q in self.used],
                          本岗资料=self.cache[uid],允许委托=can,停止原因=reason,时间=datetime.now().astimezone().isoformat())
                self.steps+=1
                step=self.steps
            answer,trace=self.planner(team,data,int(self.end-time.time()),self.key)
            jobs=answer['委托']
            with self.guard:
                self.verify(rev)
                save(self.folder/f'plan-{step:02d}.json',dict(actor=uid,depth=depth,basics_digest=team.pin['basics_digest'],plan=answer,calls=trace))
                if not jobs:
                    result=answer['答复'].strip()
                    require(result,'无答复')
                    return result
                require(can and isinstance(jobs,list) and any(c.get('ok') and c.get('tool')=='collaborate' for c in trace),'缺少有效委托授权')
                batch=[]
                for j in jobs:
                    dest,skill,q=j['同事'],j['能力'],j['问题'].strip()
                    if dest not in peers or skill not in peers[dest]['skills'] or not norm(q) or len(q)>600:
                        reason='同事超出授权、能力有误或问题过长'
                        continue
                    prior=[old for a,b,old in self.used if b==dest]
                    if (len(self.used)>=8 or len(prior)>=team.card['per_skill'] or
                        any(difflib.SequenceMatcher(None,norm(q),norm(old),autojunk=False).ratio()>=.90 for old in prior)
                        or any(d==dest for d,_ in batch)):
                        reason='重复咨询或已达预算'
                        continue
                    try:self.claim(dest,peers[dest])
                    except ValueError:
                        reason='同事忙碌或资格变化'
                        continue
                    self.send('ask',uid,dest,q,rev)
                    self.used.append((uid,dest,q))
                    batch.append((dest,q))
            def branch(pair):
                dest,q=pair
                with self.guard:self.verify(rev)
                if peers[dest]['request']:
                    childteam=Team(team.root,dest)
                    require(childteam.scope==self.team.scope,'用途不一致')
                    text=self.work(childteam,q,chain+(uid,),rev)
                else:
                    text=decide.reply(team,dest,dict(input=q),int(self.end-time.time()))['evidence']
                self.send('reply',dest,uid,text,rev)
                return dict(员工=dest,问题=q,反馈=text)
            if batch:
                with ThreadPoolExecutor(max_workers=4) as exe:
                    replies.extend(exe.map(branch,batch))
        raise ValueError('未完成验收')
    def run(self):
        with child(self.team.home,'consult.lock').open('a') as guard:
            fcntl.flock(guard,fcntl.LOCK_SH|fcntl.LOCK_NB)
            self.folder.mkdir(mode=0o700)
            save(self.folder/'task.json',dict(task=self.task,owner=self.team.owner))
            self.claim(self.team.owner,self.team.pin)
            try:
                while True:
                    rev=self.revision
                    try:
                        answer=self.work(self.team,self.task,(),rev)
                        self.send('final',self.team.owner,None,answer,rev)
                        break
                    except Changed:continue
                out=dict(issue=self.issue,owner=self.team.owner,answer=answer,rounds=[[v['to']] for v in self.events if v['kind']=='ask'])
                save(self.folder/'final.json',out)
                return out
            finally:
                pool.run('release',{'issue':self.key},self.team.root)
