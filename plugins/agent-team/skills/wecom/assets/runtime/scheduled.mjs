import {randomUUID} from 'node:crypto';

import {digest as hash} from './report.mjs';
const shanghai=ms=>new Date(ms+28800000).toISOString().slice(11,19);
export const nextMinute=t=>Math.ceil((t+61000)/60000)*60000;
export function scheduled({client,botId,code,log,onEnd=()=>{},now=Date.now,arm=setTimeout,disarm=clearTimeout,
  claim,s:data}){
  const expiry=now()+300000;
  const kinds=[...(data.png?['image']:[]),...data.parts.map((_,i)=>'part'+(i+1))];
  let active=true,owner,ready=false,sending=false,media,target,timer;
  const stop=()=>{active=false;disarm(timer);media=undefined;owner=undefined};
  function end(event,info={}){
    if(!active)return;
    log(event,info);stop();onEnd();
  }
  function ack(res,kind,body){
    if(res?.errcode!==0||!res.headers?.req_id)throw Error('no_ack');
    log('ack',{kind,req:hash(res.headers.req_id),errcode:0,body});
  }
  async function deliver(){
    if(!active||sending)return;
    if(now()<target){timer=arm(deliver,target-now());return}
    if(now()-target>15000||!ready||(data.png&&!media))return end('missed');
    sending=true;
    try{claim(target)}catch{return end('blocked')}
    log('trigger',{target,lateMs:now()-target});
    for(let i=0;i<kinds.length;i++){
      if(!active)return;
      if(!ready||now()>target+45000)return end('partial',{confirmed:i});
      const kind=kinds[i];
      log('attempt',{kind,body:data.hashes[i]});
      try{
        const response=kind==='image'?await client.sendMediaMessage(owner,'image',media):
          await client.sendMessage(owner,{msgtype:'markdown',markdown:{content:data.parts[i-Number(!!data.png)]}});
        ack(response,kind,data.hashes[i]);
      }catch(e){return end('unknown',{kind,confirmed:i,code:Number(e?.errcode)||'unconfirmed'})}
    }
    end('complete',{confirmed:kinds.length});
  }
  async function receive(frame){
    const b=frame?.body,user=b?.from?.userid;
    if(!active||!ready||!frame?.headers?.req_id||!b?.msgid||b.aibotid!==botId||b.chattype!=='single'||b.chatid||
      !user||user===botId||b.msgtype!=='text'||typeof b.text?.content!=='string')return;
    const text=b.text.content.trim();
    if(owner){
      if(user===owner&&text==='结束测试')end('cancelled');
      return;
    }
    if(text!==code||now()>expiry)return;
    owner=user;
    target=nextMinute(now());
    log('paired',{target,snapshot:data.hash,links:data.links.length});
    const note='已配对。北京时间 '+shanghai(target)+' 将试投「'+data.title+'」，共 '+kinds.length+' 条。请保持 Mac 开机联网。发送「结束测试」可取消，投递完自动退出。';
    try{
      ack(await client.replyStream(frame,randomUUID(),note,true),'schedule',hash(note));
      if(!active)return;
      if(data.png){
        const result=await client.uploadMedia(data.png,{type:'image',filename:'preview.png'});
        if(!active)return;
        if(!result?.media_id||result.type!=='image')throw Error('image');
        media=result.media_id;
      }
      log('prepared',{target,bytes:data.png?.length||0,hashes:data.hashes});
      timer=arm(deliver,Math.max(0,target-now()));
    }catch(e){end('prepare_failed',{code:Number(e?.errcode)||'unconfirmed'})}
  }
  return {receive,resume(){ready=true},interrupt(){ready=false},stop};
}
