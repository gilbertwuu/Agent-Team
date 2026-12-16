import {createServer} from 'node:http';
import {randomBytes} from 'node:crypto';
import {appendFileSync,mkdirSync,writeFileSync,existsSync} from 'node:fs';
import {connect} from './channel.mjs';
import {load,digest} from './report.mjs';
import {readMac} from './mac-history.mjs';
import {analyst} from './intelligence.mjs';
import {scheduled} from './scheduled.mjs';
import {resolve,join} from 'node:path';
process.umask(0o077);
const [mode,manifest,expected,...flags]=process.argv.slice(2);
const drill=flags.includes("--drill");
const delivery=mode==='deliver',mac=flags.includes('--mac'),useAI=flags.includes('--ai');
if(!['deliver','chat'].includes(mode)||!manifest||!expected||
   flags.some(x=>!['--image','--mac','--ai','--drill'].includes(x))||
   (delivery&&(mac||useAI||drill))||((mac||drill)&&useAI))throw Error('请核对模式和参数');
const data=load(manifest,flags.includes('--image')?resolve('preview.png'):undefined);
if(data.hash!==expected)throw Error('内容与预览摘要不一致，请先预览同一份输入');
const dir=resolve('.wecom-state');
mkdirSync(dir,{recursive:true,mode:0o700});
const lock=join(dir,digest(data.issue)+'.lock');
if(delivery&&existsSync(lock))throw Error('同一期已尝试发送，请先核对回执');
function claim(target){
 writeFileSync(lock,JSON.stringify({target,hash:data.hash}),{flag:'wx',mode:0o600});
}
const file=join(dir,'trial-'+Date.now()+'-'+randomBytes(5).toString('hex')+'.jsonl');
function log(event,info={}){
 const row={at:new Date().toISOString(),event,...info};
 appendFileSync(file,JSON.stringify(row)+'\n',{mode:0o600});
 console.log(event,info.kind||info.code||'');
}
const path='/'+randomBytes(18).toString('hex');
const prepareMs=60*60000;
const expires=new Date(Date.now()+prepareMs).toLocaleTimeString('zh-CN',{timeZone:'Asia/Shanghai',hour12:false});
let origin,channel,deadline,paired=false,ending=false;
const pin='配对'+randomBytes(6).toString('hex');
function stop(){if(ending)return;ending=true;channel?.stop();log('stop');process.exit(0)}
process.on('SIGINT',stop);process.on('SIGTERM',stop);
process.on('uncaughtException',()=>{log('fatal');stop()});
deadline=setTimeout(()=>{log('page_expired');stop()},prepareMs);
const server=createServer(async(req,res)=>{
 res.setHeader('Cache-Control','no-store');
 res.setHeader('Referrer-Policy','same-origin');
 res.setHeader('X-Content-Type-Options','nosniff');
 res.setHeader('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");
 res.setHeader('Content-Type','text/html; charset=utf-8');
 const deny=()=>{console.log('local validation',req.method,req.headers.origin===origin,req.headers['content-type']==='application/x-www-form-urlencoded');res.writeHead(403);res.end('未接入')};
 if(req.headers.host!==origin.slice(7))return deny();
 if(req.url!==path)return deny();
 if(channel){
   res.end('<meta charset=utf-8><p>本次连接已提交，请返回指定机器人私聊。请勿重复提交。</p>');return;
 }
 if(req.method==='GET'){
  res.end(`<!doctype html><meta charset=utf-8><title>企微限时配对</title>
  <style>body{max-width:30em;margin:10vh auto;padding:2rem;font:17px/1.6 system-ui;color:#243339}input,button{display:block;box-sizing:border-box;width:100%;margin:12px 0 20px;padding:12px;font:inherit}button{border:none;background:#13624c;color:white;border-radius:8px}</style>
  <h2>企业微信 · 本人私聊</h2><p>本机连接「${data.bot.replaceAll("&","&amp;")}」，限时 20 分钟，发「结束测试」可退出。仅向本人机器人私聊发配对码。凭据随进程退出释放。</p>
  <p>${delivery?'约 1 至 2 分钟后单次投递，保持电脑开机。':useAI?'只读分析，当前 ChatGPT 账号将处理报告、问题和最近三轮上下文。':mac?'断线时只读指定机器人已打开的 Mac 私聊。':'按编号查报告和原链。'}</p>
  ${drill?'<p>本人配对后，单发「断线演练」可让本次机器人连接断开 35 秒。</p>':''}
  <p>入口有效至北京时间 ${expires}，提交后请在 5 分钟内配对。请勿向聊天发送密钥。</p>
  <form method=post autocomplete=off><label>Bot ID<input name=b type=password required autocomplete=new-password></label><label>Secret<input name=s type=password required autocomplete=new-password></label><button>连接本次试验</button></form>`);return;
 }
 if(req.method!=='POST'||req.headers.origin!==origin||req.headers['content-type']!=='application/x-www-form-urlencoded')return deny();
 let form='';for await(const chunk of req){form+=chunk;if(form.length>1600)return deny()}
 const params=new URLSearchParams(form),botId=params.get('b')?.trim(),secret=params.get('s')?.trim();
 if(channel||!/^aib[\w-]{8,120}$/.test(botId)||!secret||secret.length<12||secret.length>300||/\s|\*/.test(secret))return deny();
 clearTimeout(deadline);
 deadline=setTimeout(stop,20*60000);
 channel=connect({botId,secret},pin,(event,info)=>{
   log(event,info);
   if(event==='paired')paired=true;
 },{s:data,drill,driver:delivery?scheduled:undefined,claim,onEnd:stop,readGap:mac?readMac:undefined,ai:useAI?analyst(data):undefined});
 setTimeout(()=>{if(!paired)stop()},305000);
 res.end('<meta charset=utf-8><title>本人私聊配对</title><p>请等待 5 秒，再到本人「'+data.bot.replaceAll("&","&amp;")+'」企微机器人私聊中发送以下整行配对码（5 分钟内有效）。发送后按机器人提示操作。</p><strong>'+pin+'</strong>');
});
server.listen(0,'127.0.0.1',()=>{
  origin='http://127.0.0.1:'+server.address().port;
  console.log(origin+path);
  console.log('配对入口有效至北京时间',expires);
});
