import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
export const digest=x=>createHash('sha256').update(x).digest('hex');
const invalid=()=>{throw Error('请核对期次、机器人名、标题、条目、原链和消息字节数')};
function plain(s,max){
 if(typeof s!=='string'||!s.trim()||s.length>max||/[\x00-\x09\x0b-\x1f<>[\]\x60]|https?:\/\//i.test(s))invalid();
 return s.trim();
}
export function prepare(raw,png){
 const doc=JSON.parse(raw),bot=plain(doc.bot,60),title=plain(doc.title,120),issue=doc.issue;
 if(!/^[a-z0-9][a-z0-9._-]{0,79}$/i.test(issue)||typeof issue!=='string'||/[\n\r]/.test(bot+title))invalid();
 if(!Array.isArray(doc.parts)||!doc.parts.length||doc.parts.length>6)invalid();
 if(png&&(!Buffer.isBuffer(png)||png.length<32||png.length>512*1024||png.subarray(0,8).toString('hex')!=='89504e470d0a1a0a'))throw Error('需要 512 KiB 以内的 PNG');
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
   if(Buffer.byteLength(part)>4000)invalid();
   return part;
 });
 const hashes=[...(png?[digest(png)]:[]),...parts.map(digest)];
 return {bot,title,issue,parts,items,links,png,hashes,hash:digest(JSON.stringify({bot,issue,hashes}))};
}
export const load=(file,image)=>prepare(readFileSync(file,'utf8'),image?readFileSync(image):undefined);
export function answer(s,q,last){
 const key=q.trim().normalize('NFKC').match(/^([A-Za-z][A-Za-z0-9_-]{0,31})(?:\s*(?:原链|详情|原文))?[?？。]?$/)?.[1]||
   (/^(原链|原文|详情)[呢?？。]*$/.test(q.trim())?last:undefined);
 if(!key||!Object.hasOwn(s.items,key||''))return {kind:'help',text:'请发完整条目编号，例如「'+Object.keys(s.items)[0]+' 原链」。'};
 return {kind:'lookup',text:s.items[key].text,context:key};
}
