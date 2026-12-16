import {execFile} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const model=fileURLToPath(new URL('./model.py',import.meta.url));
const invoke=(input,signal)=>new Promise((ok,fail)=>{
  const child=execFile('python3',['-I','-B',model],{timeout:110000,maxBuffer:32768,signal},(e,out)=>{
    if(e)return fail(Error('model unavailable'));
    try{ok(JSON.parse(out))}catch{fail(Error('invalid result'))}
  });
  child.stdin.on('error',()=>fail(Error('model input failed')));
  child.stdin.end(JSON.stringify(input));
});
export function analyst(s,call=invoke){
  const items=s.items;
  const data=Object.fromEntries(Object.entries(items).map(([id,r])=>[id,[r.title,...r.body.map(t=>t.replace(/\[([^\]]*)\]\(https:[^)]+\)/g,'$1'))]]));
  let history=[],rev=0,controller;
  return {
    reset(){history=[];rev++;controller?.abort()},
    async ask(raw){
      const q=raw.trim().normalize('NFKC');
      if(!q||q.length>500||/配对|密码|密钥|token|secret|api[ _-]?key|aib[\w-]{8,}|\b1\d{10}\b/i.test(q))
        return {kind:'decline',text:'请只发报告问题，勿发送密码、配对码或个人信息。'};
      if(/发给|转发给|发到|发送到|推送到|定时|设闹钟|删除文件|执行命令|读取文件/.test(q))
        return {kind:'decline',text:'本次只做报告分析和整理，可以在本私聊起草内容，不能对外发送或设置定时。'};
      controller=new AbortController();
      const epoch=rev;
      const r=await call({快照期次:s.issue,标题:s.title,报告:data,本轮前文:history,问题:q},controller.signal);
      if(rev!==epoch)throw Error('session ended');
      if(!r||!['analysis','brief','clarify','decline'].includes(r.kind)||typeof r.text!=='string'||!r.text.trim()||r.text.length>750||
         /https?:|www\.|@|[<>\[\]`]|\b[\w-]+\.(com|net|org|cn|io|ai)\b/i.test(r.text)||
         !Array.isArray(r.refs)||r.refs.length>4||r.refs.some(k=>typeof k!=='string'||!Object.hasOwn(items,k))||
         (!r.refs.length&&['analysis','brief'].includes(r.kind)))throw Error('invalid answer');
      const refs=[...new Set(r.refs)];
      const links=refs.flatMap(k=>items[k].urls.map((url,i)=>'['+k+(items[k].urls.length>1?' · '+(i+1):'')+']('+url+')'));
      const text=r.text.trim()+(links.length?'\n\n原链  '+links.join('  '):'');
      if(Buffer.byteLength(text)>3900)throw Error('answer too large');
      const engine=['model','snapshot','notice'].includes(r.engine)?r.engine:'unknown';
      return {kind:r.kind,text,refs,engine,commit(){
        if(epoch===rev&&engine!=='notice'&&['analysis','brief'].includes(r.kind))history=[...history,{问题:q,答复:r.text,引用:refs}].slice(-3);
      }};
    }
  };
}
