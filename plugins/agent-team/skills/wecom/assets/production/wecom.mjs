// Route only through an authenticated, single-owner host. No public fetch entry.
const json=(v,status=200)=>Response.json(v,{status,headers:{'Cache-Control':'no-store'}})
const wait=ms=>new Promise(r=>setTimeout(r,ms))
const utf=b=>new TextDecoder().decode(b)
const un64=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0))
const DAY=86400000
const dailyGoal=(t=Date.now())=>Math.floor((t+8*3600000)/DAY)*DAY
const dayTag=t=>new Date(t).toISOString().slice(0,10).replaceAll('-','')
const enc=s=>new TextEncoder().encode(s)
async function hash(s){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',enc(s))),b=>b.toString(16).padStart(2,'0')).join('')}
const boxKey=key=>crypto.subtle.importKey('raw',un64(key),'AES-GCM',false,['encrypt','decrypt'])
async function seal(key,ref,v){
 const iv=crypto.getRandomValues(new Uint8Array(12))
 const ct=await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:enc(ref)},await boxKey(key),enc(JSON.stringify(v)))
 return btoa(String.fromCharCode(...iv,...new Uint8Array(ct)))
}
async function unseal(key,ref,box){
 const bytes=un64(box)
 return JSON.parse(utf(new Uint8Array(await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(0,12),additionalData:enc(ref)},await boxKey(key),bytes.slice(12)))))
}
function wcState(env,host){
 const sql=(q,...a)=>env.DB.prepare(q).bind(...a);
 const read=async k=>JSON.parse((await sql('SELECT v FROM wc_live WHERE k=?',k).first())?.v??'null');
 const save=(k,x)=>sql('INSERT INTO wc_live(k,v,t) VALUES(?,?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v,t=excluded.t',k,JSON.stringify(x),Date.now()).run();
 const once=async(k,x)=>(await sql('INSERT OR IGNORE INTO wc_live(k,v,t) VALUES(?,?,?)',k,JSON.stringify(x),Date.now()).run()).meta.changes===1;
 const source=day=>host.readApproved(day);
 const claim=async (id,until)=>(await sql("INSERT INTO wc_live(k,v,t) VALUES('lease',?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v,t=excluded.t WHERE wc_live.t<?",JSON.stringify(id),until,Date.now()).run()).meta.changes===1;
 const release=id=>sql("DELETE FROM wc_live WHERE k='lease' AND v=?",JSON.stringify(id)).run();
 return {read,save,once,claim,release,source,bot:host.bot,sql,key:env.WC_KEY};
}
const invalid=()=>{throw Error('请核对期次、机器人名、标题、条目、原链和消息字节数')};
function plain(s,max){
 if(typeof s!=='string'||!s.trim()||s.length>max||/[\x00-\x09\x0b-\x1f<>[\]\x60]|https?:\/\//i.test(s))invalid();
 return s.trim();
}
function prepare(doc){
 const bot=plain(doc.bot,60),title=plain(doc.title,120),issue=doc.issue;
 if(!/^[a-z0-9][a-z0-9._-]{0,79}$/i.test(issue)||typeof issue!=='string'||/[\n\r]/.test(bot+title))invalid();
 if(!Array.isArray(doc.parts)||!doc.parts.length||doc.parts.length>6)invalid();

 const items=Object.create(null),links=[];
 const parts=doc.parts.map((group,n)=>{
   if(!Array.isArray(group)||!group.length)invalid();
   const lines=group.map(r=>{
     if(typeof r.id!=='string'||!/^[A-Za-z][A-Za-z0-9_-]{0,31}$/.test(r.id)||Object.hasOwn(items,r.id)||!Array.isArray(r.urls)||!r.urls.length)invalid();
     const urls=r.urls.map(url=>{
       if(typeof url!=='string'||!url.startsWith('https://')||/[()\s<>\\]/.test(url))invalid();
       const u=new URL(url);
       if(u.username||u.password||!u.hostname)invalid();
       links.push(url);return url;
     });
     const refs=urls.map((url,i)=>'[原文 '+(i+1)+']('+url+')').join(' ');
     const text='**'+r.id+' · '+plain(r.title,160)+'**\n'+plain(r.body,2000)+'\n'+refs;
     items[r.id]={title:r.title,body:[r.body],urls,text};
     return text;
   });
   const part=['**'+title+' · '+(n+1)+'/'+doc.parts.length+'**',...lines].join('\n\n');
   if(enc(part).length>4000)invalid();
   return part;
 });
 return {bot,issue,parts,items,links};
}
async function wcReport(db,day){
 const src=await db.source(day);
 if(!src||src.day!==day||src.approved!==true||src.trial||src.report?.bot!==db.bot)return null;
 const doc=prepare(src.report);
 const entries=Object.fromEntries(Object.entries(doc.items).map(([k,v])=>[k,{title:v.title,body:v.body[0],links:v.urls,labels:v.urls.map((_,i)=>'原文 '+(i+1))}]));
 let png=null;
 if(src.pngBase64!=null){
  if(typeof src.pngBase64!=='string'||src.pngBase64.length>699052)throw Error('image');
  png=un64(src.pngBase64);
  if(png.length<32||png.length>524288||png.slice(0,8).join()!=='137,80,78,71,13,10,26,10')throw Error('image');
 }
 const digest=await hash(JSON.stringify([day,doc.issue,doc.parts,src.pngBase64??null]));
 return {day,entries,pages:doc.parts,counts:src.report.parts.map(p=>p.length),links:doc.links.length,digest,png};
}
const wc64=b=>{let s='';for(let i=0;i<b.length;i+=16000)s+=String.fromCharCode(...b.subarray(i,i+16000));return btoa(s)};
function wcFault(stage,code){
 const err=Error(stage);
 err.wcStage=stage;
 if(Number.isSafeInteger(code))err.wcCode=code;
 return err;
}
async function wcOpen(){
 let r;
 try{r=await fetch('https://openws.work.weixin.qq.com/',{headers:{Upgrade:'websocket'},redirect:'manual'})}
 catch{throw wcFault('network')}
 if(!r.webSocket||r.status!==101)throw wcFault('upgrade',r.status);
 try{r.webSocket.accept();return r.webSocket}catch{throw wcFault('socket')}
}
async function wcConnect(a,receive){
 const ws=await wcOpen();
 let online=true,auth=false;const pending=new Map();
 const close=()=>{if(!online)return;online=false;try{ws.close(1000,'end')}catch{}for(const cb of [...pending.values()])cb(null)};
 ws.addEventListener('close',close);ws.addEventListener('error',close);
 ws.addEventListener('message',async e=>{
  let f;
  try{
   const data=e.data;
   f=JSON.parse(typeof data==='string'?data:typeof data?.text==='function'?await data.text():utf(data));
  }catch{return}
  if(!f||typeof f!=='object')return;
  if(!online)return;
  if(f.cmd==='aibot_msg_callback'){if(auth)receive(f.body);return}
  if(f.cmd==='aibot_event_callback'&&f.body?.event?.eventtype==='disconnected_event'){close();return}
  pending.get(f.headers?.req_id)?.(f);
 });
 const call=async(cmd,body)=>{
  if(!online)throw Error('offline');
  const req_id=cmd+'_'+crypto.randomUUID();
  return new Promise((resolve,reject)=>{
   function done(f,why='closed'){
    clearTimeout(timer);pending.delete(req_id);
    if(f?.errcode===0||f?.errcode==='0')return resolve(f.body||{});
    const code=typeof f?.errcode==='number'?f.errcode:typeof f?.errcode==='string'&&/^-?\d+$/.test(f.errcode)?Number(f.errcode):undefined;
    reject(wcFault(!f?why:cmd==='aibot_subscribe'?'auth':'ack',code));
   }
   const timer=setTimeout(()=>done(null,'timeout'),7000);pending.set(req_id,done);
   try{ws.send(JSON.stringify({cmd,headers:{req_id},body}))}catch{done(null,'write')}
  });
 };
 try{await call('aibot_subscribe',{bot_id:a.bot,secret:a.secret});auth=true}catch(e){close();throw e}
 return {call,online:()=>online,close,async send(id,content){
  if(typeof content==='string'&&enc(content).length>4000)throw Error('size');
  return call('aibot_send_msg',{chatid:id,...(typeof content==='string'?{msgtype:'markdown',markdown:{content}}:{msgtype:'image',image:{media_id:content.media}})});
 }};
}
async function wcMd5(bytes){
 return Array.from(new Uint8Array(await crypto.subtle.digest('MD5',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
}
async function wcUpload(c,png){
 if(!png.length||png.length>524288)throw Error('png');
 const {upload_id}=await c.call('aibot_upload_media_init',{type:'image',filename:'daily.png',total_size:png.length,total_chunks:1,md5:await wcMd5(png)});
 if(!upload_id)throw Error('upload');
 await c.call('aibot_upload_media_chunk',{upload_id,chunk_index:0,base64_data:wc64(png)});
 const {media_id,type}=await c.call('aibot_upload_media_finish',{upload_id});
 if(!media_id||(type&&type!=='image'))throw Error('upload');
 return {media:media_id};
}
const wcDay=()=>dayTag(dailyGoal());
const wcDue=()=>Date.now()>=dailyGoal()&&Date.now()<dailyGoal()+1800000;
function wcSender(a,b){
 const uid=b?.from?.userid;
 return b?.aibotid===a.bot&&b.chattype==='single'&&!b.chatid&&uid&&uid!==a.bot&&(!a.owner||a.owner===uid)&&b.msgid&&b.msgtype==='text'&&typeof b.text?.content==='string';
}
async function wcDeliver(db,c,a){
 const day=wcDay(),key='send:'+day;
 if(!wcDue()||day<a.start||await db.read(key))return;
 const d=await wcReport(db,day);
 if(!d)return;
 let media;
 if(d.png)try{media=await wcUpload(c,d.png)}catch{await db.save('picture-failed',Date.now())}
 const messages=media?[media,...d.pages]:d.pages;
 const info={day,imageRequested:!!d.png,pair:await hash(a.session),digest:d.digest,items:d.counts,links:d.links,expected:messages.length,image:!!media,acks:[],state:'sending',attempt:Date.now()};
 if(!wcDue()||!c.online()||!await db.read('binding')||!await db.once(key,info))return;
 for(const [index,m] of messages.entries()){
  if(!wcDue()||!await db.read('binding')){info.state='partial';break}
  info.index=index;
  try{await c.send(a.owner,m)}
  catch{info.state='unknown';break}
  info.acks.push(Date.now());
  if(index===messages.length-1)info.state='complete';
  await db.save(key,info);
 }
 if(info.state!=='complete')await db.save(key,info);
}
async function wcIncoming(db,a,b){
 if(!wcSender(a,b))return;
 const text=b.text.content.trim();
 if(!text||/^配对/.test(text)||!await db.read('binding'))return;
 if(text==='停用企微交付'){
  await db.sql("DELETE FROM wc_live WHERE k='binding' OR k LIKE 'q:%' OR k LIKE 'a:%'").run();
  await db.save('stopped',Date.now());return;
 }
 const ref='q:'+(await hash(a.session+':'+b.msgid)).slice(0,32);
 const q=await seal(db.key,ref,{text:text.length<=500&&!/密码|密钥|secret|api[ _-]?key|token|aib[\w-]{8,}/i.test(text)?text:'[内容已拦截]',session:a.session});
 await db.once(ref,{q,at:Date.now(),state:'pending'});
}
async function wcQuestion(db,a){
 const row=await db.sql("SELECT k,v FROM wc_live WHERE k LIKE 'q:%' AND json_extract(v,'$.state')='pending' AND t>? ORDER BY t LIMIT 1",Date.now()-DAY).first();
 if(!row)return null;
 const v=JSON.parse(row.v),q=await unseal(db.key,row.k,v.q);
 if(q.session!==a.session)return null;
 const day=dayTag(dailyGoal(v.at)),receipt=await db.read('send:'+day);
 const issue=receipt?.state==='complete'&&receipt.acks.at(-1)<=v.at?day:dayTag(dailyGoal(v.at)-DAY);
 const ack=await db.read('send:'+issue);
 const d=ack?.state==='complete'&&ack.pair===await hash(a.session)?await wcReport(db,issue):null;
 const history=[];
 if(d&&d.digest===ack.digest){
  const past=await db.sql("SELECT k,v FROM wc_live WHERE k LIKE 'a:%' AND json_extract(v,'$.day')=? AND t<=? ORDER BY t DESC LIMIT 3",issue,v.at).all();
  for(const x of past.results)history.unshift(await unseal(db.key,x.k,JSON.parse(x.v).box));
 }
 const items={};
 if(d&&d.digest===ack.digest)for(const [k,v] of Object.entries(d.entries))items[k]=[v.title,v.body,v.labels];
 return {ref:row.k,ask:q.text,issue,items,history};
}
async function wcAnswer(db,c,a,input){
 const q=await wcQuestion(db,a);
 if(!q||input?.ref!==q.ref)return 'stale';
 let {text,refs}=input;
 const d=await wcReport(db,q.issue);
 if(Object.keys(q.items).length&&(!d||d.digest!==(await db.read('send:'+q.issue))?.digest))return 'stale';
 if(!Object.keys(q.items).length){text='暂时没有本次绑定已完整送达的晨报，请在下一期送达后再问。';refs=[]}
 else if(q.ask==='[内容已拦截]'){text='请只发 500 字内的晨报问题，不要发送密码或凭据。';refs=[]}
 else if(!Array.isArray(refs)||refs.length>4||refs.some(k=>typeof k!=='string'||!Object.hasOwn(q.items,k))||typeof text!=='string'||!text.trim()||text.length>750||/https?:|www\.|@|[<>\[\]\x60]|\b[\w-]+\.(com|net|org|cn|io|ai)\b/i.test(text))return 'invalid';
 const links=[...new Set(refs)].flatMap(k=>d.entries[k].links.map((url,i)=>'['+k+' · '+(i+1)+']('+url+')'));
 const msg=text+(links.length?'\n\n原链　'+links.join('　'):'');
 if(enc(msg).length>3950)return 'invalid';
 const key='a:'+q.ref.slice(2),record={day:q.issue,box:await seal(db.key,key,{ask:q.ask,text,refs})};
 const current=await db.read('binding');
 if(!current||(await unseal(db.key,'binding',current)).session!==a.session)return 'stopped';
 const claim=await db.sql("UPDATE wc_live SET v=json_set(v,'$.state','sending') WHERE k=? AND json_extract(v,'$.state')='pending'",q.ref).run();
 if(!claim.meta.changes)return 'duplicate';
 try{await c.send(a.owner,msg)}catch{await db.save(q.ref,{state:'unknown'});return 'unknown'}
 await db.save(key,record);await db.save(q.ref,{state:'sent'});return 'sent';
}
async function wcPump(db,path,input){
 const box=await db.read('binding');
 if(!box)return {state:'unbound'};
 const a=await unseal(db.key,'binding',box);
 if(path==='daily'){
  if(!wcDue()||wcDay()<a.start)return {state:'outside'};
  const prior=await db.read('send:'+wcDay());
  if(prior)return {state:prior.state,delivery:prior};
  if(!await wcReport(db,wcDay()))return {state:'waiting',wait:10};
 }
 // Yield the listener lease only for a real daily task with a ready issue.
 const priority=async()=>wcDue()&&(await db.read('daily-request'))>Date.now()-15000;
 if(path==='daily')await db.save('daily-request',Date.now());
 else if(path==='listen'&&await priority())return {state:'busy',wait:3};
 const id=crypto.randomUUID(),start=Date.now();
 if(!await db.claim(id,start+105000))return {state:'busy',wait:3};
 let c,pipeline=Promise.resolve(),fail=false;
 try{
  c=await wcConnect(a,b=>{pipeline=pipeline.then(()=>wcIncoming(db,a,b)).catch(()=>{fail=true})});
  await db.save('authenticated',Date.now());
  if(path==='reply')return {state:await wcAnswer(db,c,a,input)};
  let ping=Date.now(),lastCheck=0;
  do{
   if(!c.online()||fail)throw Error('offline');
   if(Date.now()-ping>=18000){await c.call('ping');ping=Date.now();await db.save('pong',ping)}
   if(Date.now()-lastCheck>4500){
    lastCheck=Date.now();
    if(!await db.read('binding'))return {state:'unbound'};
    if(path==='daily'&&wcDue()&&wcDay()>=a.start){
     await wcDeliver(db,c,a);
     const delivery=await db.read('send:'+wcDay());
     if(delivery)return {state:delivery.state,delivery};
    }
    if(path==='daily'&&(!wcDue()||wcDay()<a.start))return {state:'outside'};
    if(path==='listen'){
     if(await priority())return {state:'busy',wait:3};
     const q=await wcQuestion(db,a);
     if(q)return {state:'pending',q};
    }
   }
   await wait(900);
  }while(Date.now()-start<46500);
  return {state:'resume',wait:0};
 }finally{
  c?.close();await pipeline;
  if(path==='daily')await db.save('daily-request',0);
  await db.release(id);
  await db.sql("DELETE FROM wc_live WHERE (k LIKE 'q:%' OR k LIKE 'a:%') AND t<?",Date.now()-DAY*2).run();
 }
}
function wcForm(){
 const el=id=>document.getElementById(id);
 const clean=v=>v.replace(/[\u200b-\u200d\ufeff]/g,'').trim();
 const show=t=>{el('note').textContent=t;el('note').setAttribute('role','status')};
 const button=el('go');
 button.disabled=false;
 el('f').onsubmit=async e=>{
  e.preventDefault();
  if(button.disabled)return;
  const bot=clean(el('bot').value),secret=clean(el('secret').value);
  if(!/^aib[\w-]{8,120}$/.test(bot))return show('请复制该机器人长连接设置里的 Bot ID，通常以 aib 开头。');
  if(secret.length<12||secret.length>300||/[\s*•●]/u.test(secret)||secret===bot)return show('请复制同一机器人对应的完整 Secret，避免复制掩码、Bot ID 或登录密码。');
  button.disabled=true;button.textContent='正在连接…';show('正在与企业微信建立连接。');
  el('f').reset();
  let bound=false;
  try{
   const r=await fetch('/wc/bind',{method:'POST',headers:{'Content-Type':'application/json','X-WC':'bind'},body:JSON.stringify({bot,secret}),redirect:'error',cache:'no-store'});
   if(!r.ok){
    const detail=await r.json().catch(()=>({}));
    if(detail.reason==='bound'){bound=true;return show('已经完成绑定。请刷新页面查看状态。')}
    if(detail.reason==='busy')return show('上一轮连接尚未释放。请在原页面完成配对，或等待约 5 分钟。');
    return show(detail.reason==='format'?'请核对 Bot ID 和完整 Secret 的格式。':'页面登录状态或请求异常，请刷新并重新登录本站。');
   }
   const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();
   let line='',complete=false;
   for(;;){
    const chunk=await reader.read();
    if(chunk.done)break;
    line+=chunk.value;
    while(line.includes('\n')){
     const i=line.indexOf('\n'),t=line.slice(0,i);
     line=line.slice(i+1);
     if(!t.trim())continue;
     bound=t.startsWith('绑定成功')||t.startsWith('已绑定');
     const pin=t.match(/\|\|(配对[0-9a-f]{12})\|\|/);
     complete=!pin;
     button.textContent=pin?'等待私聊配对…':bound?'已绑定':'重新连接';
     show(t.replaceAll('|','\n'));
    }
   }
   if(!complete)show('配对连接已中断。请刷新检查状态，再决定是否重试。');
  }catch{show('浏览器未能读取本站回复。请刷新页面检查是否已绑定。')}
  finally{button.disabled=bound;button.textContent=bound?'已绑定':'重新连接'}
 };
}
function wcPage(bound){
 return new Response('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>团队报告 · 企业微信</title>'+
 '<style>body{font:17px/1.65 system-ui;color:#14343b;background:#f4f6f3;margin:0}main{max-width:490px;margin:7vh auto;padding:32px}header{color:#097564;font-weight:600}h1{font-size:31px;line-height:1.25;margin:14px 0}input,button{display:block;padding:13px;width:100%;box-sizing:border-box;border-radius:10px;font:inherit;margin:4px 0 17px;border:1px solid #c3ceca}button{background:#006d60;color:white;font-weight:bold;cursor:pointer}small{color:#4b6265}output{display:block;white-space:pre-line;color:#006d60;font-weight:bold;user-select:text}</style><main><header>Agent Team　/　企业微信</header>'+
 (bound?'<h1>已绑定本人私聊</h1><p>请核对云端日程。默认投递窗口为北京时间 08:00 至 08:30。无需保持此页面打开。</p><p>可在企微私聊发送「停用企微交付」解除绑定。若连接中断，请在原 Codex 会话要求停用并核对。</p>':
 '<h1>启用每日晨报</h1><p>请从你指定的智能机器人的长连接配置复制同一组 Bot ID 和 Secret。这里不使用企业微信登录密码。</p><p>每天北京时间 08:00，从本期已验收成稿生成报告。只在你配对的机器人私聊里发送和答疑。</p><form id="f" autocomplete="off"><label>Bot ID<input type="password" spellcheck="false" autocapitalize="none" autocomplete="off" required id="bot"></label><label>Secret<input type="password" autocomplete="new-password" required id="secret"></label><button id="go" disabled>连接并获取配对码</button></form><output id="note"></output><small>请确认这是仅本人使用的你指定的机器人。绑定成功后，凭据与绑定信息加密保存在本人私有站点。问答加密暂存，运行时清理超过 48 小时的记录。发送「停用企微交付」可解除绑定。</small>'+
 '<script>('+wcForm.toString()+')();</script>')+
 '</main></html>',{headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'"}});
}
async function wcBind(db,req){
 const {bot,secret}=await req.json();
 if(typeof bot!=='string'||!/^aib[\w-]{8,120}$/.test(bot)||typeof secret!=='string'||secret.length<12||secret.length>300||/[\s*•●]/u.test(secret)||bot===secret)return json({reason:'format'},400);
 if(await db.read('binding'))return json({reason:'bound'},409);
 const id=crypto.randomUUID();
 if(!await db.claim(id,Date.now()+275000))return json({reason:'busy'},409);
 let cancelled=false;
 const stream=new ReadableStream({async start(out){
  const say=s=>{if(!cancelled)try{out.enqueue(enc(s+'\n'))}catch{cancelled=true}};
  let c,matched=false,phase='connect',since=Date.now();
  const mark=async (stage,code)=>{try{await db.save('pairing',{stage,code,at:Date.now(),elapsed:Date.now()-since})}catch{}};

  try{
   const pin='配对'+crypto.randomUUID().replaceAll('-','').slice(0,12);
   const a={bot,secret,session:crypto.randomUUID(),start:dayTag(dailyGoal()+DAY)};
   let owner;
   await mark('connecting');
   c=await wcConnect(a,b=>{if(!owner&&wcSender(a,b)&&b.text.content.trim()===pin)owner=b.from.userid});
   phase='waiting';await mark(phase);
   say('请在 4 分钟内将下面一整行发到你指定的机器人私聊，保持本页打开。||'+pin+'||收到确认后即可关闭本页。');
   const until=Date.now()+240000;
   let ping=Date.now();
   while(!owner&&!cancelled&&c.online()&&Date.now()<until){
    if(Date.now()-ping>18000){await c.call('ping');ping=Date.now();say(' ')}
    await wait(450);
   }
   if(cancelled||!c.online())throw wcFault('closed');
   if(!owner)throw wcFault('expired');
   phase='save';
   a.owner=owner;
   if((await db.read('stopped')||0)>=since)throw wcFault('closed');
   if(!await db.once('binding',await seal(db.key,'binding',a)))throw wcFault('busy');
   matched=true;phase='welcome';
   await db.save('boundAt',Date.now());
   await c.send(owner,'企业微信已绑定。首期计划 '+a.start.slice(4,6)+' 月 '+a.start.slice(6)+' 日，北京时间 08:00，窗口截止 08:30，请确认日程已启用。发送「停用企微交付」可解除绑定。');
   await db.save('welcome',Date.now());await mark('complete');say('绑定成功，企微已确认接收。可关闭本页。');
  }catch(e){
   const stage=matched?'welcome':e?.wcStage||phase;
   const code=e?.wcCode;
   await mark(stage,code);
   const label=Number.isSafeInteger(code)?'（返回码 '+code+'）':'';
   const message={
    network:'云端暂时无法连接企业微信。请稍后重试，无需重置 Secret。',
    upgrade:'企微未建立长连接'+label+'。尚未验证凭据。',
    socket:'云端无法打开消息通道。尚未验证凭据。',
    auth:'企业微信未通过机器人认证'+label+'。请核对同一机器人的 Bot ID 和当前 Secret。',
    timeout:'未在规定时间内收到企业微信回执。请稍后重试。',
    closed:'企微连接提前断开。请确认没有其他程序同时连接这个机器人。',
    write:'云端连接中断，请稍后重试。',
    ack:'企业微信的心跳回执异常'+label+'，请重连。',
    expired:'4 分钟内未收到本人私聊的完整配对码。请重新获取并单独发送整行。',
    save:'收到了配对码，但云端未能确认保存。请刷新检查状态。',
    busy:'已存在绑定，请刷新核对。',
    welcome:'已绑定，确认消息回执不明。请勿重复配对。'
   };
   say(message[stage]||'云端配对流程中断。请反馈页面提示，无需发送凭据。');
  }
  finally{c?.close();await db.release(id);try{out.close()}catch{}}
 },cancel(){cancelled=true}});
 return new Response(stream,{headers:{'Cache-Control':'no-store, no-transform','Content-Type':'text/plain;charset=utf-8','X-Content-Type-Options':'nosniff'}});
}
export async function wcRoute(req,env,host){
 // host is supplied by server code after checking access. Never bind it from request data.
 if(!host||!['owner','service'].includes(host.role)||!new URL(req.url).pathname.startsWith('/wc/'))return json({},404);
 if(typeof host.bot!=='string'||!host.bot.trim()||typeof host.readApproved!=='function')return json({state:'configuration'},503);
 try{if(un64(env.WC_KEY).length!==32)throw Error()}catch{return json({state:'disabled'},503)}
 const url=new URL(req.url),path=url.pathname.slice(4),user=host.role==='owner',db=wcState(env,host);
 if(!env.WC_KEY)return json({state:'disabled'},503);
 if(path==='setup'&&req.method==='GET'&&user)return wcPage(!!await db.read('binding'));
 if(path==='bind'&&user&&req.method==='POST'&&req.headers.get('X-WC')==='bind'&&req.headers.get('Origin')===url.origin&&req.headers.get('content-type')==='application/json')return wcBind(db,req);
 if(user||req.method!=='POST')return json({},404);
 if(path==='status'){
  const box=await db.read('binding');
  return json({pairing:await db.read('pairing'),bound:!!box,start:box?(await unseal(db.key,'binding',box)).start:null,boundAt:await db.read('boundAt'),welcome:await db.read('welcome'),authenticated:await db.read('authenticated'),pong:await db.read('pong'),today:await db.read('send:'+wcDay()),ready:!!await wcReport(db,wcDay()).catch(()=>null),picFail:await db.read('picture-failed'),time:Date.now()});
 }
 if(path==='disable'){
  await db.sql("DELETE FROM wc_live WHERE k='binding' OR k LIKE 'q:%' OR k LIKE 'a:%'").run();
  await db.save('stopped',Date.now());return json({bound:false});
 }
 if(path==='probe'){
  try{const ws=await wcOpen();ws.close(1000,'check');return json({upgrade:101,authenticated:false})}
  catch(e){return json({stage:e.wcStage||'network',code:e.wcCode})}
 }
 if(path==='check'){
  const test=crypto.randomUUID(),result=await unseal(db.key,'test',await seal(db.key,'test',test));
  const d=await wcReport(db,wcDay());
  if(!d)return json({crypto:result===test,ready:false});
  const png=d.png;
  let md5=null;if(png)try{md5=(await wcMd5(png)).length===32}catch{}
  return json({crypto:result===test,ready:true,counts:d.counts,links:d.links,pages:d.pages.map(t=>enc(t).length),png:png?.length||0,md5,digest:d.digest});
 }
 if(['listen','daily','reply'].includes(path)){
  try{return json(await wcPump(db,path,path==='reply'?await req.json():{}))}
  catch(e){return json({state:'fault',phase:['auth','upgrade','offline','ack','links','content','score','overflow'].includes(e.message)?e.message:'service',wait:12})}
 }
 return json({},404);
}
