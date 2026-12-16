import {randomUUID} from 'node:crypto';
import {WSClient} from '@wecom/aibot-node-sdk';
import {recovery,canonical} from './recovery.mjs';
import {digest,answer} from './report.mjs';
export function pilot({botId,code,client,log,s,now=Date.now,
  drill=false,drillMs=35000,readGap, grace=4000, onEnd=()=>{}, ai}) {
  const seen=new Set(), expiry=now()+300000;
  const gaps=recovery({now,log});
  let restart,epoch=0,notice,online=false,lastAnchor,gapAnchor,closing=false;
  let owner,context,interrupted=false,active=true,delivered=false,chain=Promise.resolve();
  const run=fn=>chain=chain.then(async()=>{if(active)await fn()}).catch(e=>{
    log('unknown',{code:Number(e?.errcode)||'unknown'});active=false;onEnd();
  });
  async function ack(promise,kind,body) {
    const a=await promise;
    if(a?.errcode!==0||!a.headers?.req_id) throw Error('missing receipt');
    log('ack',{kind,req:digest(a.headers.req_id),body:digest(body),errcode:a.errcode});
  }
  const push=(kind,text)=>ack(client.sendMessage(owner,{msgtype:'markdown',markdown:{content:text}}),kind,text);
  async function respond(b,frame,via='callback'){
    // An unreadable history question must still allow an explicit quote later.
    if(via==='history' && answer(s,canonical(b.text.content),undefined).kind==='help')return false;
    const item=gaps.resolve(b,via);
    if(item.duplicate)return false;
    const {t,source}=item;
    const recovered=source&&source!=='callback';
    if(ai && !item.hint && via==='callback' && source==='callback' && !closing){
      log('inbound',{msg:digest(b.msgid),kind:'ai',source});
      const start=now(),generation=epoch;
      let r;
      try{r=await ai.ask(t)}
      catch{
        if(!active||!online||closing||generation!==epoch)return false;
        log('model_failed',{});
        r={kind:'failed',text:'本次分析未完成，已有问答仍保留。请稍后重试原问题。'};
      }
      if(!active||!online||closing||generation!==epoch)return false;
      await push(r.kind,r.text);
      r.commit?.();
      lastAnchor=digest(b.text.content.trim());
      log('ai_result',{kind:r.kind,engine:r.engine||'local',refs:r.refs||[],ms:now()-start});
      return true;
    }
    let a=item.hint?{kind:'hint',text:item.hint}:answer(s,t,recovered?undefined:context);
    if((interrupted||recovered)&&a.kind==='help'){
      a={kind:'clarify',text:'刚才连接中断，期间的问题可能没有收到。请重新告诉我完整条目编号。'};
    }
    if(via==='history'&&a.kind==='clarify')return false;
    log('inbound',{msg:digest(b.msgid),kind:a.kind,source:source||'hint'});
    if(recovered)a.text='【补答】'+a.text;
    if(frame)await ack(client.replyStream(frame,randomUUID(),a.text,true),a.kind,a.text);
    else await push(a.kind,a.text);
    lastAnchor=digest(b.text.content.trim());
    if(!recovered||!context)context=a.context;
    if(a.context)interrupted=false;
    return true;
  }
  function resume(){
    online=true;
    return run(()=>{
      const n=gaps.online();
      if(!n||!owner||!delivered||!online)return;
      clearTimeout(notice);
      notice=setTimeout(()=>run(async()=>{
        if(!gaps.current(n)||!online)return;
        if(readGap){
          let rows;
          try{rows=await readGap({anchor:gapAnchor,bot:s.bot,n})}catch{log('history_unavailable',{})}
          if(!active||!online||!gaps.current(n))return;
          if(rows)log('history_read',{count:rows.length,gap:n});
          let answered=0;
          for(const [i,t] of (rows||[]).slice(0,5).entries()){
            if(!active||!online||!gaps.current(n))return;
            if(typeof t!=='string'||!t.trim()||t.length>500||/^(补收|配对|结束测试)/.test(canonical(t)))continue;
            if(await respond({msgid:'history-'+n+'-'+i,text:{content:t}},null,'history'))answered++;
          }
          if(rows?.length&&answered===rows.length)return;
        }
        if(!active||!online||!gaps.current(n))return;
        const text=gaps.reminder(n);
        if(text)await push('gap_notice',text);
      }),grace);
    });
  }
  function receive(frame){
    const incoming=frame?.body;
    if(ai&&owner&&frame?.headers?.req_id&&incoming?.aibotid===botId&&incoming.chattype==='single'&&!incoming.chatid&&
      incoming.from?.userid===owner&&incoming.msgid&&!seen.has(incoming.msgid)&&incoming.msgtype==='text'&&
      typeof incoming.text?.content==='string'&&incoming.text.content.trim()==='结束测试'){
      closing=true;ai.reset();
    }
    return run(async()=>{
      const b=frame?.body,id=b?.from?.userid,t=b?.text?.content;
      if(!online||!frame?.headers?.req_id||b?.aibotid!==botId||b.chattype!=='single'||b.chatid||!id||id===botId||b.msgtype!=='text'||typeof t!=='string'||!b.msgid||seen.has(b.msgid))return;
      if(owner ? owner!==id : (now()>expiry||t.trim()!==code))return;
      seen.add(b.msgid);
      if(!owner){
        owner=id;
        lastAnchor=digest(t.trim());
        log('paired',{snapshot:s.hash});
        delivered=true;
        await push('welcome',s.title+' · '+(ai?'AI 只读分析':'按编号查询')+'已就绪。可发「'+Object.keys(s.items)[0]+' 原链」。发「结束测试」退出。');
        return;
      }
      if(t.trim()==='结束测试'){
        try{await push('stop','本轮私聊已结束。')}finally{active=false;onEnd()}
        return;
      }
      if(closing)return;
      if(t.trim()===code)return;
      if(t.length>500||seen.size>14){
        await push('limit',t.length>500?'请把问题缩短到 500 字以内。':'本轮已达测试上限，请发「结束测试」。');return;
      }
      if(!delivered)return;
      if(drill&&t.trim()==='断线演练'){
        drill=false;
        const id=Object.keys(s.items).at(-1);
        await push('drill','本次机器人连接将断开 35 秒。请等 5 秒，在接下来 25 秒内只发一次「'+id+' 原链」，等待恢复。');
        if(!active||!online)return;
        log('reconnect_trial',{duration:drillMs});
        client.disconnect();
        restart=setTimeout(()=>{if(active)client.connect()},drillMs);
        return;
      }
      await respond(b,frame);
    });
  }
  return {receive,resume,interrupt(){epoch++;online=false;ai?.reset();clearTimeout(notice);return run(()=>{
    if(owner){context=undefined;interrupted=true;log('context_reset',{});gapAnchor=lastAnchor;gaps.lost()}
  })},stop(){active=false;clearTimeout(restart);ai?.reset();clearTimeout(notice)},idle:()=>chain};
}
export function connect(config,code,log,options={}){
  const noop=()=>{};
  const client=new WSClient({...config,logger:{debug:noop,info:noop,warn:noop,error:noop},maxAuthFailureAttempts:1,maxReconnectAttempts:4,wsOptions:{handshakeTimeout:10000}});
  const p=(options.driver??pilot)({botId:config.botId,code,client,log,...options});
  for(const event of ['connected','authenticated','reconnecting','disconnected'])client.on(event,()=>log(event,{}));
  client.on('disconnected',p.interrupt);
  client.on('authenticated',p.resume);
  client.on('error',e=>log('error',{code:e.message.match(/code: (-?\d+)/)?.[1]||'network'}));
  client.on('message.text',p.receive);
  client.connect();
  return {client,stop:()=>{p.stop();client.disconnect()}};
}
