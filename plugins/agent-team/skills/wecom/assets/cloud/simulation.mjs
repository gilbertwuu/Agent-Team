const endpoint='https://mock/';
const reply=(body,status=200)=>Response.json(body,{status,headers:{'Cache-Control':'no-store'}});
const query=(db,sql,...args)=>db.prepare(sql).bind(...args);
const trace=(db,event,detail='')=>query(db,'INSERT INTO wc_events(at,event,detail) VALUES(?,?,?)',Date.now(),event,String(detail)).run();
async function upgrade(){
 const response=await fetch(endpoint,{headers:{Upgrade:'websocket'},redirect:'manual'});
 if(!response.webSocket||response.status!==101) throw Error('http_'+response.status);
 response.webSocket.accept();
 return response.webSocket;
}
async function probe(db){
 const start=Date.now();
 try{
  const ws=await upgrade();
  ws.close(1000,'done');
  await trace(db,'probe_ok','101');
  return reply({status:101,ms:Date.now()-start,authenticated:false});
 }catch(err){
  const code=/^http_\d+$/.test(err.message)?err.message:'upgrade_failed';
  await trace(db,'probe_failed',code);
  return reply({error:code},502);
 }
}
const wait=ms=>new Promise(r=>setTimeout(r,ms));
const now=()=>Date.now();
const get=(db,k)=>query(db,'SELECT v FROM wc_trial WHERE k=?',k).first('v');
const erase=(db,k)=>query(db,'DELETE FROM wc_trial WHERE k=?',k).run();
const save=(db,k,v)=>query(db,'INSERT INTO wc_trial(k,v,at) VALUES (?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v,at=excluded.at',k,v,now()).run();
const unique=async(db,k,v)=>(await query(db,'INSERT OR IGNORE INTO wc_trial(k,v,at) VALUES (?,?,?)',k,v,now()).run()).meta.changes===1;
const hash=async t=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t)))).map(b=>b.toString(16).padStart(2,'0')).join('');
const rsa={name:'RSA-OAEP',hash:'SHA-256'};
const trialEnd=Date.now()+21*60000;
async function socket(db,account,log,receive){
 const ws=await upgrade(),pending=new Map();
 let connected=true,lastPong=0;
 function close(){
  connected=false;
  try{ws.close(1000,'end')}catch{}
  for(const p of pending.values())p(false);
  pending.clear();
 }
 ws.addEventListener('close',close);
 ws.addEventListener('error',close);
 ws.addEventListener('message',e=>{
  let f;
  try{f=JSON.parse(e.data)}catch{return}
  if(f.cmd==='aibot_msg_callback'&&lastPong&&connected){receive(f.body);return}
  if(f.cmd==='aibot_event_callback'&&f.body?.event?.eventtype==='disconnected_event'){close();return}
  const ack=pending.get(f.headers?.req_id);
  if(ack)ack(f.errcode===0?true:Number(f.errcode)||false);
 });
 async function request(cmd,body){
  if(!connected)return false;
  const req_id=cmd+'_'+crypto.randomUUID();
  return new Promise(resolve=>{
   const timer=setTimeout(()=>done(false),6500);
   function done(v){clearTimeout(timer);pending.delete(req_id);resolve(v)}
   pending.set(req_id,done);
   try{ws.send(JSON.stringify({cmd,headers:{req_id},body}))}catch{done(false)}
  });
 }
 const auth=await request('aibot_subscribe',{bot_id:account.b,secret:account.s});
 if(auth!==true){close();await log('auth_rejected',String(auth));throw Error('auth')}
 lastPong=now();await log('authenticated');
 return {close,ok:()=>connected&&now()-lastPong<45000,
  async ping(){const ok=await request('ping');if(ok===true){lastPong=now();await log('pong')}else close()},
  async push(chatid,content){return request('aibot_send_msg',{chatid,msgtype:'markdown',markdown:{content}})}
 };
}
const texts={
 bind:'云端已配对。仅本人私聊，限时测试。可发送「云端检查」「补收测试」「关机验证」或「结束测试」。',
 live:'云端检查通过。此条由企微云端连接直接回复。',
 queue:'延迟补答完成。消息在云端登记后等待了至少 25 秒。若你正在做关机验证，请发「结束测试」，收到结束回信后就可以开机。',
 off:'云端已收到「关机验证」。请继续发「补收测试」，等约 30 秒收到补答，再发「结束测试」。收到结束回信后即可开机。如果等了一分钟仍没有回复，可以先开机核对。',
 help:'收到消息。当前只做连接测试，暂时不能回答自由提问。可发「云端检查」「关机验证」「补收测试」或「结束测试」。如需开机，可发「结束测试」，收到结束回信后即可开机。',
 notice:'云端主动送达测试。请在手机上回复「关机验证」。',
 stop:'本轮云端试验已结束。现在可以开机了。'
};
const commands=new Map([['云端检查','live'],['补收测试','queue'],['关机验证','off'],['结束测试','stop']]);
async function run(db,id,emit,aborted,dry){
 const log=async(e,d='')=>{await trace(db,e,d);emit(e)};
 const own=async()=>await get(db,'owner')===id;
 const start=now(),deadline=Math.min(start+21*60000,trialEnd);
 let account,connection,user,atBind,stopped=false,num=0,pipeline=Promise.resolve(),lastPing=0;
 const prefix=id+'-';
 async function clean(){
  stopped=true;connection?.close();
  await query(db,'DELETE FROM wc_trial WHERE k LIKE ?',prefix+'%').run();
  await query(db,"DELETE FROM wc_trial WHERE k='owner' AND v=?",id).run();
 }
 async function ingest(b){
  if(stopped||now()>=deadline||!b||b.aibotid!==account.b||b.chattype!=='single'||b.chatid||b.msgtype!=='text'||!b.msgid||!b.from?.userid||b.from.userid===account.b||typeof b.text?.content!=='string')return;
  const t=b.text.content.trim();
  let kind=commands.get(t);
  if(!user){
   if(t!==account.pin||now()>account.expires)return;
   user=b.from.userid;atBind=now();kind='bind';
  }else{
   if(user!==b.from.userid||!t||t===account.pin)return;
   kind??='help';
  }
  if((num>=14&&kind!=='stop')||!await own())return;
  const key=prefix+'q'+await hash(b.msgid);
  if(!await unique(db,key,kind))return;
  num++;
  await log('queued',kind);
 }
 async function deliver(k,kind){
  if(!user||stopped||!connection?.ok()||now()>=deadline||!await own())return;
  const claimed=await query(db,"UPDATE wc_trial SET v='sending' WHERE k=? AND v=?",k,kind).run();
  if(!claimed.meta.changes)return;
  const result=await connection.push(user,texts[kind]);
  await log(result===true?'delivered':'send_unknown',kind+(result===true?'':' '+result));
  await save(db,k,result===true?'done':'unknown');
  if(kind==='stop'||result!==true)stopped=true;
 }
 try{
  const keys=await crypto.subtle.generateKey({...rsa,modulusLength:2048,publicExponent:new Uint8Array([1,0,1])},false,['encrypt','decrypt']);
  const pub=await crypto.subtle.exportKey('jwk',keys.publicKey);
  await save(db,prefix+'pub',JSON.stringify(pub));
  await log(dry?'dry_start':'waiting');
  if(dry){await wait(1200);await log('dry_ok');return}
  let lastBeat=0,tries=0;
  while(!stopped&&!aborted()&&now()<deadline){
   const rows=(await query(db,"SELECT k,v,at FROM wc_trial WHERE k='owner' OR k LIKE ?",prefix+'%').all()).results;
   if(!rows.some(x=>x.k==='owner'&&x.v===id)||rows.some(x=>x.k===prefix+'stop'))break;
   if(now()-lastBeat>12000){await save(db,prefix+'alive','1');lastBeat=now();emit('alive')}
   if(!account){
    if(now()-start>360000)break;
    const box=rows.find(x=>x.k===prefix+'sealed')?.v;
    if(!box){await wait(2100);continue}
    await erase(db,prefix+'sealed');await erase(db,prefix+'pub');
    account=JSON.parse(new TextDecoder().decode(await crypto.subtle.decrypt(rsa,keys.privateKey,Uint8Array.from(atob(box),c=>c.charCodeAt(0)))));
    if(!/^aib[\w-]{10,70}$/.test(account.b)||!account.s||!/^配对[a-f0-9]{12}$/.test(account.pin))throw Error('config');
    account.expires=now()+300000;
    await log('config_consumed');
   }
   if(!user&&now()>account.expires)break;
   if(!connection?.ok()){
    connection?.close();
    if(++tries>4)break;
    if(tries>1){await log('reconnect');await wait(1000)}
    connection=await socket(db,account,log,b=>{pipeline=pipeline.then(()=>ingest(b)).catch(()=>{stopped=true})});
    lastPing=now();
   }
   if(now()-lastPing>20000){await connection.ping();lastPing=now()}
   if(user){
    if(now()-atBind>240000&&!rows.some(x=>x.k===prefix+'qnotice'))await unique(db,prefix+'qnotice','notice');
    const pending=rows.filter(x=>x.k.startsWith(prefix+'q')&&Object.hasOwn(texts,x.v)).sort((a,b)=>a.at-b.at);
    for(const row of pending){
     if(row.v==='queue'&&now()-row.at<25000)continue;
     if(Object.hasOwn(texts,row.v))await deliver(row.k,row.v);
    }
   }
   await wait(2200);
  }
 }catch(e){await log('fault',['auth','config'].includes(e.message)?e.message:e.name)}
 finally{stopped=true;connection?.close();await pipeline;await clean();await log('cleared')}
}
async function route(req,env){
 if(env?.OFFLINE!==true||new URL(req.url).hostname!=='mock')return reply({closed:true},403);
 const path=new URL(req.url).pathname,db=env.DB;
 if(path==='/'&&req.method==='GET')return reply({name:'企业微信云端连接试验',records:'/status',deadline:trialEnd});
 const id=await get(db,'owner');
 if(path==='/status'&&req.method==='GET')return reply({at:now(),active:!!id,held:await db.prepare('SELECT count(*) AS n FROM wc_trial').first('n'),events:(await db.prepare('SELECT at,event,detail FROM wc_events ORDER BY id DESC LIMIT 120').all()).results});
 if(path==='/key'&&req.method==='GET'&&id)return reply({pub:JSON.parse(await get(db,id+'-pub')||'null')});
 if(req.method!=='POST'||req.headers.get('X-Trial')!==path.slice(1))return reply({error:'closed'},404);
 if(path==='/stop'&&id){await save(db,id+'-stop','1');return reply({stopping:true})}
 if(path==='/purge'){
  await db.prepare('DELETE FROM wc_trial').run();await trace(db,'purged');return reply({cleared:true});
 }
 if(now()>=trialEnd)return reply({expired:true},410);
 if(path==='/probe'&&!id)return probe(db);
 if(path==='/supply'&&id&&await get(db,id+'-pub')){
  const {sealed}=await req.json();
  if(!/^[a-zA-Z0-9+/]{342}==$/.test(sealed))return reply({bad:true},400);
  return reply({accepted:await unique(db,id+'-sealed',sealed)});
 }
 if(path==='/run'||path==='/dry'){
  const runid=crypto.randomUUID();
  if(!await unique(db,'owner',runid))return reply({busy:true},409);
  let cancelled=false;
  const stream=new ReadableStream({
   start(c){
    const emit=e=>{try{c.enqueue(new TextEncoder().encode(e+'\n'))}catch{cancelled=true}};
    emit('starting');
    run(db,runid,emit,()=>cancelled,path==='/dry').catch(()=>emit('failed')).finally(()=>{try{c.close()}catch{}});
   },cancel(){cancelled=true}
  });
  return new Response(stream,{headers:{'Content-Type':'text/plain','Cache-Control':'no-store'}});
 }
 return reply({error:'closed'},404);
}
export default {async fetch(req,env){try{return await route(req,env)}catch{return reply({error:'trial_error'},500)}}};
