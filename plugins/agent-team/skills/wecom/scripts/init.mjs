import {mkdirSync,mkdtempSync,copyFileSync,existsSync,rmSync,realpathSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {join,resolve,dirname,sep} from 'node:path';
import {execFileSync} from 'node:child_process';
const root=realpathSync(fileURLToPath(new URL('..',import.meta.url)));
if(process.argv.length!==3)throw Error('请指定项目内的新目录。用法 node scripts/init.mjs 目标目录');
const dest=resolve(process.argv[2]);
const base=realpathSync(dirname(dest));
if(base===root||base.startsWith(root+sep))throw Error('请在技能目录外的业务项目中初始化');
if(existsSync(dest))throw Error('目标已存在，未覆盖。请核对已有服务及发送记录。');
for(const script of ['preview.mjs','test-production.mjs']){
 execFileSync(process.execPath,[join(root,'scripts',script)],{stdio:'inherit'});
}
const tmp=mkdtempSync(join(base,'.wecom-'));
try{
 for(const f of ['assets/production/wecom.mjs','assets/production/schema.sql','references/production.md','references/schedules.md','assets/runtime/sample.json']){
  copyFileSync(join(root,f),join(tmp,f.split('/').pop()));
 }
 // Reserve an empty target without replacing an existing workspace.
 mkdirSync(dest,{mode:0o700});
 for(const f of ['wecom.mjs','schema.sql','production.md','schedules.md','sample.json']){
  copyFileSync(join(tmp,f),join(dest,f),1);
 }
 console.log('已生成企微模块和日程模板。未联网、未部署、未设置凭据、未发送。');
}finally{rmSync(tmp,{recursive:true,force:true})}
