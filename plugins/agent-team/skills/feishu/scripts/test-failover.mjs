// Two independent connections, one authoritative local ledger. No network.
import assert from 'node:assert/strict'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {openLedger} from '../assets/offline/ledger.mjs'
const dir=mkdtempSync(join(tmpdir(),'feishu-demo-'))
const handles=new Set()
function open(binding='demo') {
  const h=openLedger(join(dir,'inbox.sqlite'),binding)
  handles.add(h)
  return h
}
const close=h=>{h.close();handles.delete(h)}
const record=(mid,stamp,kind='question',binding='demo')=>({binding,mid,stamp,kind})
try {
  let cloud=open(), local=open()
  const other=open('other')
  const q=record('one',10), q2=record('two',20)
  const first={more:true,items:[q2,q]}
  assert.throws(()=>cloud.commitScan([first],25),/missing page/)
  assert.equal(local.cursor(),0)
  assert.equal(local.one('two'),undefined)
  cloud.store(q)
  cloud.commitScan([first,{more:false,items:[q]}],25)
  assert.equal(local.cursor(),25)
  assert.equal(other.one('one'),undefined)
  assert.throws(()=>other.store(q),/invalid input/)
  const stale=cloud.claim('cloud',30,10)
  assert.equal(stale.mid,'one')
  assert.equal(local.claim('laptop',31,10),null)
  close(cloud)
  const winner=local.claim('laptop',41,10)
  assert.equal(winner.mid,'one')
  cloud=open()
  assert.equal(cloud.cursor(),25)
  assert.equal(cloud.beforeSend(stale,42),false)
  assert.equal(other.beforeSend(winner,42),false)
  assert.ok(local.beforeSend(winner,42))
  close(local) // Simulate losing the response after a send.
  local=open()
  assert.equal(local.one('one').state,'uncertain')
  assert.equal(cloud.claim('cloud',600,10),null)
  assert.equal(local.beforeSend(winner,601),false)
  local.commitScan([{more:false,items:[record('one',500,'receipt'),q]}],602)
  assert.equal(cloud.one('one').state,'sent')
  const next=cloud.claim('cloud',603,30)
  assert.equal(next.mid,'two')
  // A late bot reply is visible before this worker finishes inference.
  local.store(record('two',604,'receipt'))
  assert.equal(cloud.beforeSend(next,605),false)
  assert.equal(local.claim('laptop',606,10),null)
  const third=record('three',700)
  local.store(third)
  const lease=local.claim('laptop',701,10)
  assert.equal(local.beforeSend(lease,711),false)
  const newer=local.claim('laptop',712,10)
  assert.equal(local.beforeSend(lease,713),false)
  assert.ok(local.beforeSend(newer,714))
  // An older question discovered later cannot bypass an unresolved send.
  local.store(record('earlier',650))
  assert.equal(cloud.claim('cloud',750,10),null)
  cloud.store(record('three',751,'receipt'))
  assert.equal(local.claim('laptop',752,10).mid,'earlier')
  console.log('PASS cursor rollback, restart, concurrent claims, lease expiry, late receipt, uncertain send, binding isolation')
} finally {
  for(const h of handles) h.close()
  rmSync(dir,{recursive:true,force:true})
}
