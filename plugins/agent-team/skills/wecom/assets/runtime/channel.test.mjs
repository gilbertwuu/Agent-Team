import test from 'node:test';
import assert from 'node:assert/strict';
import {once} from 'node:events';
import {setTimeout as wait} from 'node:timers/promises';
import {WebSocketServer} from 'ws';
import {connect,pilot} from './channel.mjs';
import {analyst} from './intelligence.mjs';
import {readFileSync} from 'node:fs';
import {prepare as render} from './report.mjs';
import {scheduled,nextMinute} from './scheduled.mjs';
const raw=readFileSync(new URL('sample.json',import.meta.url),'utf8');
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64');
const prepare=()=>render(raw,png);

const code='配对demo',botId='demo';
function message(content=code,extra={}){
 return {cmd:'aibot_msg_callback',headers:{req_id:'msg_1'},body:{aibotid:botId,msgid:'m1',
   msgtype:'text',text:{content},chattype:'single',from:{userid:'private'},...extra}};
}
const success={errcode:0,headers:{req_id:'ok'}};
function setup(overrides={}){
 const events=[],sent=[];
 let now=1000,tick,claims=0;
 const send=(...args)=>{sent.push(args);return success};
 const client={sendMediaMessage:send,sendMessage:send,replyStream:()=>success,
   uploadMedia:()=>({media_id:'temp',type:'image'}),...overrides.client};
 const p=scheduled({s:overrides.s||prepare(),code,botId,client,now:()=>now,log:(event,info)=>events.push({event,...info}),
   arm(fn,ms){tick=fn;return ms},disarm(){},claim(){claims++;if(overrides.block)throw Error('locked')}});
 p.resume();
 return {p,events,sent,claims:()=>claims,time:t=>now=t,fire:async(t=120000)=>{now=t;await tick()}};
}
test('报告摘要随图文改变，拒绝重复编号、无效原链和超长消息',()=>{
 const d=prepare();
 assert.deepEqual(d.links,['https://example.org/a','https://example.org/b']);
 assert.notEqual(render(raw).hash,d.hash);
 assert.notEqual(render(raw.replace('6 份','9 份'),png).hash,d.hash);
 for(const bad of [raw.replace('A1','B1'),raw.replace('https:','http:'),raw.replace('6 份','文'.repeat(1600))])assert.throws(()=>render(bad));
 assert.throws(()=>render(raw,Buffer.from('invalid')));
 for(const t of [0,1000,59001,60000,60405]){
   const target=nextMinute(t);
   assert.equal(target%60000,0);
   assert.ok(target-t>=61000&&target-t<121000);
 }
});
test('仅受理本轮正确的一对一配对，群、他人、过期码均无效',async()=>{
 const {p,time,events}=setup();
 for(const extra of [{aibotid:'another'},{chatid:'group'},{chattype:'group'},{from:{userid:botId}}])
   await p.receive(message(code,extra));
 await p.receive(message('wrong'));
 time(302000);await p.receive(message());
 assert.deepEqual(events,[]);
});
test('重复配对和重复触发只发一套，提前触发延后到准点',async()=>{
 const {p,fire,claims,sent,events}=setup();
 await Promise.all([p.receive(message()),p.receive(message(code,{from:{userid:'other'}}))]);
 await p.receive(message('结束测试',{from:{userid:'other'}}));
 await fire(119999);assert.equal(sent.length,0);
 p.interrupt();p.resume();
 await Promise.all([fire(),fire()]);await fire();
 assert.equal(claims(),1);
 assert.deepEqual(sent,[['private','image','temp'],...prepare().parts.map(content=>['private',{msgtype:'markdown',markdown:{content}}])]);
 assert.equal(events.at(-1).event,'complete');
});
test('配对回执不明或图片上传异常不进入定时投递',async()=>{
 for(const client of [{replyStream:()=>({})},{uploadMedia:()=>({})}]){
  const h=setup({client});await h.p.receive(message());
  assert.equal(h.events.at(-1).event,'prepare_failed');assert.equal(h.claims(),0);
 }
});
test('取消、断线、延迟唤醒、已有投递记录均不发',async()=>{
 for(const why of ['cancelled','offline','late','blocked']){
   const h=setup({block:why==='blocked'});await h.p.receive(message());
   if(why==='cancelled')await h.p.receive(message('结束测试'));
   if(why==='offline')h.p.interrupt();
   await h.fire(why==='late'?136000:120000);h.p.resume();await h.fire();
   assert.equal(h.sent.length,0);assert.equal(h.events.at(-1).event,['offline','late'].includes(why)?'missed':why);
 }
});
test('任一回执不明即停止，不补发也不继续发',async()=>{
 for(const fail of [1,2,3]){
   let n=0;const send=()=>++n===fail?{}:success;
   const h=setup({client:{sendMediaMessage:send,sendMessage:send}});await h.p.receive(message());
   await h.fire();await h.fire();
   assert.equal(n,fail);assert.equal(h.events.at(-1).event,'unknown');assert.equal(h.events.at(-1).confirmed,fail-1);
 }
});
test('真实 SDK 与本机模拟服务核对分片图片、定时顺序、完整正文和收件人',async t=>{
 const w=new WebSocketServer({port:0,host:'127.0.0.1'});
 await once(w,'listening');
 const logs=[],chunks=[],messages=[];let socket,now=1000,trigger;
 w.on('connection',ws=>{
  socket=ws;
  ws.on('message',raw=>{
   const f=JSON.parse(raw);let body={};
   if(f.cmd==='aibot_upload_media_init')body.upload_id='upload';
   if(f.cmd==='aibot_upload_media_chunk')chunks[f.body.chunk_index]=Buffer.from(f.body.base64_data,'base64');
   if(f.cmd==='aibot_upload_media_finish')body={media_id:'photo',type:'image'};
   if(f.cmd==='aibot_send_msg')messages.push(f.body);
   ws.send(JSON.stringify({headers:f.headers,errcode:0,errmsg:'ok',body}));
  });
 });
 const c=connect({botId,secret:'mock',wsUrl:'ws://127.0.0.1:'+w.address().port},code,e=>logs.push(e),
   {s:prepare(),driver:scheduled,claim(){},now:()=>now,arm(fn){trigger=fn}});
 t.after(()=>{c.stop();w.close()});
 const until=async e=>{for(let i=0;i<200;i++){if(logs.includes(e))return;await wait(10)}assert.fail(logs.join(','))};
 await until('authenticated');socket.send(JSON.stringify(message()));await until('prepared');
 const d=prepare();assert.deepEqual(Buffer.concat(chunks),d.png);assert.equal(messages.length,0);
 now=120000;await trigger();assert.equal(logs.at(-1),'complete');
 assert.deepEqual(messages.map(m=>m.msgtype),['image','markdown','markdown']);
 assert.ok(messages.every(m=>m.chatid==='private'));
 assert.equal(messages[0].image.media_id,'photo');
 assert.deepEqual(messages.slice(1).map(m=>m.markdown.content),d.parts);
});
test('无图时不上传，按原顺序发送两段',async()=>{
 const h=setup({s:render(raw),client:{uploadMedia(){throw Error()}}});
 await h.p.receive(message());await h.fire();
 assert.deepEqual(h.sent.map(x=>x[1].markdown.content),render(raw).parts);
});
test('只读问答、断线后本机补读及引用去重',async()=>{
 const sent=[],s=prepare(),record=text=>{sent.push(text);return success};
 let i=0;
 const p=pilot({code,botId,s,log(){},client:{sendMessage:(_,b)=>record(b.markdown.content),replyStream:(_f,_id,t)=>record(t)},
   readGap:async({bot,anchor})=>{assert.equal(bot,s.bot);assert.equal(anchor.length,64);return ['B1 原链','删除文件']},grace:1});
 const push=(text,extra={})=>p.receive(message(text,{msgid:String(++i),...extra}));
 await p.resume();await push(code);await push('A1');await push('A1',{from:{userid:'other'}});
 await p.interrupt();await p.resume();await wait(40);await p.idle();
 await push('补收 B1 原链');await push('B1 原链',{msgid:'4'});
 assert.equal(sent.filter(t=>t.includes('example.org/b')).length,1);
 assert.ok(sent.some(t=>t.startsWith('【补答】')));
 assert.equal(sent.filter(t=>t.includes('example.org/a')).length,1);
 assert.ok(!sent.join('').includes('删除文件'));
 p.stop();
});
test('模型只用已回执的前文，拒绝未知引用、外发和伪造链接',async()=>{
 const inputs=[];
 let result={kind:'analysis',text:'口径不同。',refs:['A1','B1'],engine:'model'};
 const ai=analyst(prepare(),async input=>{inputs.push(input);return result});
 const first=await ai.ask('两项比较');
 assert.ok(first.text.includes('https://example.org/a'));
 assert.equal(inputs[0].本轮前文.length,0);first.commit();
 result={...result,kind:'brief',text:'有何依据？样本如何选择？'};
 await ai.ask('整理刚才两条');assert.deepEqual(inputs[1].本轮前文[0].引用,['A1','B1']);
 assert.equal((await ai.ask('发给全员')).kind,'decline');assert.equal(inputs.length,2);
 result={...result,refs:['C1']};await assert.rejects(ai.ask('问题'));
 result={...result,refs:['A1'],text:'https://example.org/fake'};await assert.rejects(ai.ask('问题'));
 ai.reset();
});
test('模糊的历史追问不会拦截本人随后引用或手动补收',async()=>{
 for(const quoted of [false,true]){
  const sent=[],record=t=>{sent.push(t);return success};
  const p=pilot({code,botId,s:prepare(),log(){},grace:1,readGap:async()=>['原链呢'],
    client:{sendMessage:(_,b)=>record(b.markdown.content),replyStream:(_f,_id,t)=>record(t)}});
  await p.resume();await p.receive(message());await p.interrupt();await p.resume();await wait(25);await p.idle();
  assert.match(sent.at(-1),/引用原消息/);
  await p.receive(message(quoted?'补收':'补收 原链呢',{msgid:'m2',quote:quoted?{msgtype:'text',text:{content:'原链呢'}}:undefined}));
  assert.match(sent.at(-1),/完整条目编号/);
  p.stop();
 }
});
test('限时演练只断开已配对的测试连接一次，重连后按编号补答',async()=>{
 const events=[],sent=[];
 const p=pilot({code,botId,s:prepare(),drill:true,drillMs:5,grace:1,readGap:async()=>['B1 原链'],
  log:e=>events.push(e),client:{
   sendMessage:(_,b)=>{sent.push(b.markdown.content);return success},
   disconnect:()=>p.interrupt(),connect:()=>p.resume(),replyStream:()=>success}});
 await p.resume();await p.receive(message());
 await p.receive(message('断线演练',{msgid:'m2',from:{userid:'other'}}));
 assert.equal(events.includes('reconnect_trial'),false);
 await p.receive(message('断线演练',{msgid:'m3'}));
 await wait(40);await p.idle();
 await p.receive(message('断线演练',{msgid:'m4'}));
 assert.equal(events.filter(e=>e==='reconnect_trial').length,1);
 assert.equal(sent.filter(t=>t.includes('【补答】')&&t.includes('example.org/b')).length,1);
 p.stop();
});
