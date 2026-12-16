import {execFile} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const reader=fileURLToPath(new URL('./wecom-reader.swift',import.meta.url));
export function readMac({anchor,bot,check=false}){
  return new Promise((resolve,reject)=>{
    if(!/^[0-9a-f]{64}$/.test(anchor))return reject(Error('missing anchor'));
    const child=execFile('/usr/bin/swift',[reader],{timeout:7000,maxBuffer:24576},(err,out)=>{
      if(err)return reject(Error('history unavailable'));
      if(check)return resolve(out.trim());
      try{
        const rows=JSON.parse(out);
        if(!Array.isArray(rows)||rows.length>5||rows.some(t=>typeof t!=='string'||t.length>500))throw Error();
        resolve(rows);
      }catch{reject(Error('unrecognized history'))}
    });
    child.stdin.on('error',()=>reject(Error('reader closed')));
    child.stdin.end(JSON.stringify({anchor,bot,check}));
  });
}
