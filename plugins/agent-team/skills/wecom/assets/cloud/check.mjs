import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import w from './simulation.mjs';
// Keep the simulated clock within the original test window. Never contact WeCom.
const epoch=Date.now(),start=performance.now();
let advance=0;
Date.now=()=>epoch+Math.floor(performance.now()-start)+advance;
globalThis.fetch=async()=>{throw Error('unexpected external request')};
const db=new DatabaseSync(':memory:');
db.exec(readFileSync(new URL('schema.sql',import.meta.url),'utf8'));
const env={OFFLINE:true,DB:{prepare(sql){let st=db.prepare(sql),args=[];return {bind(...a){args=a;return this},first(k){return st.get(...args)?.[k]??null},all(){return {results:st.all(...args)}},run(){return {meta:st.run(...args)}}}}}};
const api=(path,body)=>w.fetch(new Request('https://mock/'+path,body?{method:'POST',headers:{'X-Trial':path},body:JSON.stringify(body)}:{}),env);
let r=await api('dry',{});assert.equal((await api('run',{})).status,409);assert.match(await r.text(),/dry_ok\ncleared/);
assert.equal((await (await api('status')).json()).held,0);
console.log('mock db, key generation, lock, cleanup OK')
import {publicEncrypt,createPublicKey} from 'node:crypto';
const sent=[],replies=[];
let wire;
class Socket extends EventTarget {
 accept(){}
 close(){}
 frame(f){this.dispatchEvent(new MessageEvent('message',{data:JSON.stringify(f)}))}
 send(raw){const f=JSON.parse(raw);sent.push(f.cmd);if(f.cmd==='aibot_send_msg')replies.push(f.body.markdown.content);queueMicrotask(()=>this.frame({headers:f.headers,errcode:0}))}
}
globalThis.fetch=async()=>({status:101,webSocket:wire=new Socket()});
const until=async fn=>{for(let i=0;i<150;i++){if(await fn())return;await new Promise(r=>setTimeout(r,90))}throw Error('timeout')};
const stream=await api('run',{});
await until(async()=>!!(await (await api('key')).json()).pub);
const {pub}=await (await api('key')).json();
const payload={b:'aib000000000000',s:'dummy',pin:'配对000000000000'};
const sealed=publicEncrypt({key:createPublicKey({key:pub,format:'jwk'}),oaepHash:'sha256'},Buffer.from(JSON.stringify(payload))).toString('base64');
assert.equal((await (await api('supply',{sealed})).json()).accepted,true);
await until(()=>sent.length>0);
function question(msgid,t,id='u',type='single'){
 wire.frame({cmd:'aibot_msg_callback',body:{msgid,text:{content:t},from:{userid:id},msgtype:'text',aibotid:payload.b,chattype:type}});
}
question('1',payload.pin,'v','group'); question('0','hi','v');question('2',payload.pin);
await until(()=>sent.length===2);
const n=(event,detail)=>db.prepare('SELECT count(*) AS n FROM wc_events WHERE event=? AND detail=?').get(event,detail).n;
question('3','云端检查','v');question('4','云端检查');question('4','云端检查');
question('6','补收测试');
await until(()=>n('queued','queue')===1);
const first=wire;
first.dispatchEvent(new Event('close'));
await until(()=>n('authenticated','')===2);
assert.notEqual(wire,first);
assert.equal(n('delivered','queue'),0);
question('6','补收测试');
advance+=26000;
await until(()=>n('delivered','queue')===1);
assert.equal(n('queued','queue'),1);
assert.equal(n('delivered','live'),1);
assert.equal(n('reconnect',''),1);
console.log('模拟断开并重连，断开前已入队的消息恢复后只回复一次。未模拟平台补发未接收的消息。');
question('7','关机验证');
const unknown='测试问句：何时能重新启动电脑？';
question('8',unknown,'v');question('9',unknown,'u','group');
question('10',unknown);question('10',unknown);
await until(()=>n('delivered','help')===1&&n('delivered','off')===1);
assert.equal(n('queued','help'),1);
assert.ok(replies.some(t=>t.includes('收到「关机验证」')&&t.includes('补收测试')&&t.includes('开机')));
assert.ok(replies.some(t=>t.includes('暂时不能回答自由提问')&&t.includes('结束测试')));
assert.ok(!replies.join('').includes(unknown));
for(const table of ['wc_trial','wc_events'])assert.ok(!JSON.stringify(db.prepare('SELECT * FROM '+table).all()).includes(unknown));
console.log('模拟本人私聊未匹配问题仅提示一次，不回显或保存正文，群聊和其他用户均无提示。');
question('5','结束测试');
const events=(await stream.text()).trim().split('\n');
assert.equal(sent.filter(c=>c==='aibot_send_msg').length,6);
assert.match(replies.at(-1),/可以开机/);
assert.equal(events.at(-1),'cleared');assert.equal((await (await api('status')).json()).held,0);
console.log('mock worker: pairing, encrypted transfer, restriction, dedupe, ACK and purge OK');
