// Per-pairing state only. Never interpret a reconnect as proof of a replay.
import {createHash} from 'node:crypto';
const hash=s=>createHash('sha256').update(s).digest('hex');
const fmt=t=>new Date(t+28800000).toISOString().slice(11,19);
export const canonical=s=>s.normalize('NFKC').replace(/\s+/gu,' ').trim();
export function recovery({now=Date.now,log,windowMs=5*60000}){
  let gap,serial=0;
  const eligible=()=>gap?.end!=null && now()-gap.end<windowMs;
  const fingerprint=t=>hash(canonical(t));
  return {
    lost(){
      if(gap && gap.end==null)return;
      gap={n:++serial,start:now(),end:null,items:new Map()};
      log('gap_open',{gap:serial});
    },
    online(){
      if(!gap||gap.end!=null)return;
      gap.end=now();
      log('gap_closed',{gap:gap.n,duration:gap.end-gap.start});
      return gap.n;
    },
    current:n=>eligible()&&gap.n===n,
    reminder(n){
      if(!eligible()||gap.n!==n)return;
      return '连接已恢复。北京时间 '+fmt(gap.start)+' 至 '+fmt(gap.end)+' 期间可能有消息未收到。若有未答的问题，请引用原消息回复「补收」。若引用没有带上原文，请发「补收 原问题」。';
    },
    // Only a direct, already-authorized request may select a quoted question.
    resolve(body,source='callback'){
      let t=canonical(body.text.content);
      const manual=/^补收(?: |$)/u.test(t);
      if(manual){
        if(!eligible())return {hint:'当前没有可补收的断线记录，请直接发送完整问题。'};
        const q=body.quote;
        t=t==='补收'?(q?.msgtype==='text'&&typeof q.text?.content==='string'?canonical(q.text.content):''):t.slice(3).trim();
        if(!t||t.length>500||/^(?:补收|配对|结束测试|断线演练)/.test(t))return {hint:'未取得可用的引用文字，请发「补收 条目编号」这样的完整问题。'};
        source=q?.msgtype==='text'&&canonical(body.text.content)==='补收'?'quote':'manual';
      }
      if(!eligible())return {t,source};
      const time=Number(body.create_time);
      const created=time<1e12?time*1000:time;
      const dated=Number.isFinite(created)&&created>0;
      if(source==='callback'&&dated&&created+999>=gap.start&&created<gap.end)source='replay_candidate';
      const key=fingerprint(t),prev=gap.items.get(key);
      // WeCom quotes don't carry a reliable original ID. Restrict text matching
      // to this gap and avoid swallowing later deliberate live repeats.
      if(prev && (source!=='callback'||(prev!=='callback'&&(!dated||created<gap.end)))){
        log('overlap',{gap:gap.n,source});
        return {duplicate:true};
      }
      gap.items.set(key,source);
      return {t,source};
    }
  };
}

