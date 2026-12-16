import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import {strict as assert} from 'node:assert'
import {randomBytes,createHash} from 'node:crypto'
const root=new URL('../assets/production/',import.meta.url)
const source=readFileSync(new URL('wecom.mjs',root),'utf8')
const api=await import('data:text/javascript;base64,'+Buffer.from(source+'\nexport {wcState,wcReport,wcDeliver,wcQuestion,wcAnswer,wcIncoming,wcDay,unseal}').toString('base64'))
const db=new DatabaseSync(':memory:')
for(let i=0;i<2;i++)db.exec(readFileSync(new URL('schema.sql',root),'utf8'))
const docs=new Map()
const report=JSON.parse(readFileSync(new URL('../assets/runtime/sample.json',import.meta.url)))
const host={bot:report.bot,readApproved:async day=>docs.get(day)}
const env={WC_KEY:randomBytes(32).toString('base64'),DB:{prepare(q){const st=db.prepare(q);let a=[];return {bind(...v){a=v;return this},run(){return {meta:st.run(...a)}},first(){return st.get(...a)},all(){return {results:Object.freeze(st.all(...a))}}}}}}
const store=api.wcState(env,host)
let t=Date.parse('2030-06-12T00:00:02Z')
Date.now=()=>t
const fake={bot:'aib00000000000',secret:'mock-only-example'}
const call=(path,body={},browser=false,method='POST')=>api.wcRoute(new Request('https://example.org/wc/'+path,{method,headers:{'content-type':'application/json',...(browser?{'oai-authenticated-user-id':'self','Origin':'https://example.org','X-WC':'bind'}:{})},...(method==='POST'?{body:JSON.stringify(body)}:{})}),env,{...host,role:browser?"owner":"service"})

assert.equal((await api.wcRoute(new Request('https://example.org/wc/status',{method:'POST'}),env)).status,404)
assert.equal((await api.wcRoute(new Request('https://example.org/wc/status',{method:'POST'}),env,{...host,role:'guest'})).status,404)
assert.equal((await call('check')).status,200)
const saved=setTimeout
global.setTimeout=(f,ms)=>saved(f,ms===450?5:ms)
const md=crypto.subtle.digest.bind(crypto.subtle)
crypto.subtle.digest=(name,b)=>name==='MD5'?createHash('md5').update(b).digest():md(name,b)
const sent=[]
let socket
class Mock extends EventTarget{
 accept(){}
 close(){}
 frame(data){this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify(data)}))}
 send(raw){const f=JSON.parse(raw);if(f.cmd==='aibot_send_msg')sent.push(f.body)
  queueMicrotask(()=>this.frame({headers:f.headers,errcode:0,body:{}}))}
}
global.fetch=async u=>{assert.equal(u,'https://openws.work.weixin.qq.com/');return {status:101,webSocket:socket=new Mock()}}
const raw=(text,uid='u',type='single',id='q')=>({aibotid:fake.bot,from:{userid:uid},chattype:type,msgtype:'text',msgid:id,text:{content:text}})
assert.equal((await call('setup',{},false,'GET')).status,404)
assert.equal((await call('bind',fake)).status,404)
assert.equal((await call('status',{},true)).status,404)
const page=await (await call('setup',{},true,'GET')).text()
new Function(page.match(/<script>(.*?)<\/script>/s)[1])
const goodFetch=global.fetch
assert.equal((await (await call('probe')).json()).upgrade,101)
assert.equal((await call('bind',{...fake,secret:'**************'},true)).status,400)
global.fetch=async()=>({status:503})
assert.match(await (await call('bind',fake,true)).text(),/尚未验证凭据/)
assert.equal((await store.read('pairing')).code,503)
class Rejected extends Mock{
 send(s){this.frame({headers:JSON.parse(s).headers,errcode:123456,errmsg:'private'})}
}
global.fetch=async()=>({status:101,webSocket:new Rejected()})
const errorText=await (await call('bind',fake,true)).text()
assert.match(errorText,/认证.*123456/);assert.doesNotMatch(errorText,/private/)
assert.equal((await store.read('pairing')).stage,'auth')
assert.equal(await store.read('binding'),null)
assert.ok(!JSON.stringify(db.prepare('SELECT * FROM wc_live').all()).includes(fake.secret))
global.fetch=goodFetch
const stream=await call('bind',fake,true)
const reader=stream.body.pipeThrough(new TextDecoderStream()).getReader()
const pin=(await reader.read()).value.match(/配对[0-9a-f]{12}/)[0]
socket.frame({cmd:'aibot_msg_callback',body:raw(pin,'other','group')})
socket.frame({cmd:'aibot_msg_callback',body:raw(pin)})
assert.match((await reader.read()).value,/绑定成功/);await reader.read()
assert.equal(sent[0].chatid,'u'); assert.equal((await store.read('pairing')).stage,'complete')
assert.equal((await call('bind',fake,true)).status,409)
assert.ok(!(await store.read('binding')).includes(fake.secret))
const a=await api.unseal(store.key,'binding',await store.read('binding'))
assert.equal(a.start,'20300613')
assert.equal((await (await call('daily')).json()).state,'outside')
t+=86400000
const day=api.wcDay()
assert.equal((await (await call('daily')).json()).state,'waiting')

const data={day,report,approved:false}
docs.set(day,data)
assert.equal(await api.wcReport(store,day),null)
data.approved=true
data.trial=true
assert.equal(await api.wcReport(store,day),null)
delete data.trial
data.day='20300610'
assert.equal(await api.wcReport(store,day),null)
data.day=day
assert.equal((await (await call('check')).json()).png,0)
data.pngBase64='iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='
const check=await (await call('check')).json()
assert.equal(check.links,2);assert.equal(check.crypto,true);assert.equal(check.md5,true)
const d=await api.wcReport(store,day)
assert.equal(d.pages.length,2)
assert.equal(d.png[0],137)
assert.deepEqual(d.pages,(await import('../assets/runtime/report.mjs')).prepare(JSON.stringify(report)).parts)
const c={online:()=>true,call:async()=>({media_id:'img',upload_id:'up'}),send:async(id,msg)=>{assert.equal(id,'u');sent.push(msg)}}
await Promise.all([api.wcDeliver(store,c,a),api.wcDeliver(store,c,a)])
assert.deepEqual(sent.slice(1),[{media:'img'},...d.pages])
assert.equal((await store.read('send:'+day)).state,'complete')
for(const b of [raw('test','another'),raw('test','u','group'),raw('A1'),raw('A1')])await api.wcIncoming(store,a,b)
report.title+='!'
assert.deepEqual((await api.wcQuestion(store,a)).items,{})
report.title=report.title.slice(0,-1)
const q=await api.wcQuestion(store,a)
assert.equal(q.ask,'A1');assert.equal(Object.keys(q.items).length,2)
const answer={ref:q.ref,refs:['A1'],text:'公开摘要'}
assert.equal(await api.wcAnswer(store,c,a,{...answer,refs:['X9']}),'invalid')
assert.equal(await api.wcAnswer(store,c,a,answer),'sent')
assert.equal(await api.wcAnswer(store,c,a,answer),'stale')
assert.equal(sent.length,5)
await api.wcIncoming(store,a,raw('刚才的问题','u','single','second'))
assert.equal((await api.wcQuestion(store,a)).history.length,1)
t+=86400000
await api.wcDeliver(store,c,a);assert.equal(sent.length,5)

docs.set(api.wcDay(),{...data,day:api.wcDay()})
let attempts=0
const bad={...c,send:async()=>{attempts++;throw Error()}}
await api.wcDeliver(store,bad,a);await api.wcDeliver(store,bad,a)
assert.equal(attempts,1);assert.equal((await store.read('send:'+api.wcDay())).state,'unknown')
assert.equal((await (await call('daily')).json()).state,'unknown')
t+=86400000
docs.set(api.wcDay(),{day:api.wcDay(),approved:true,report})
assert.equal(await store.claim('listener',t+5000),true)
assert.equal((await (await call('daily')).json()).state,'busy')
await store.release('listener')
assert.equal((await (await call('listen')).json()).state,'busy')
const delivered=await (await call('daily')).json()
assert.equal(delivered.state,'complete')
assert.equal(delivered.delivery.expected,2)
assert.equal(delivered.delivery.imageRequested,false)
assert.equal(sent.length,7)
assert.equal((await (await call('daily')).json()).state,'complete')
assert.equal(sent.length,7)
t+=1800000
assert.equal((await (await call('daily')).json()).state,'outside')
await api.wcIncoming(store,a,raw('停用企微交付','other'))
assert.ok(await store.read('binding'))
await api.wcIncoming(store,a,raw('停用企微交付'))
assert.equal(await store.read('binding'),null)

assert.equal(docs.size,3)
assert.equal(db.prepare("SELECT count(*) n FROM wc_live WHERE k LIKE 'q:%' OR k LIKE 'a:%'").get().n,0)
assert.equal((await store.read('send:'+day)).state,'complete')
console.log('PASS owner and service isolation, pairing diagnostics, encrypted binding, next-day window, source and preview match, image order, concurrent dedup, private Q&A, stale report, unknown receipt, disable')
