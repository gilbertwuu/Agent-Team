// Reference model for a single trusted coordinator. Use synthetic data only.
// Both handles in the demo share one local DB. Never share an SQLite file
// over a network or expose the database to an untrusted worker.
import { DatabaseSync } from 'node:sqlite'

export function openLedger(file, binding) {
  if (!binding) throw Error('Missing binding')
  const db = new DatabaseSync(file)
  db.exec(`PRAGMA busy_timeout=1000;
    CREATE TABLE IF NOT EXISTS inbox(
      binding TEXT NOT NULL, mid TEXT NOT NULL, stamp INTEGER NOT NULL,
      state TEXT NOT NULL DEFAULT 'pending', owner TEXT, generation INTEGER DEFAULT 0,
      deadline INTEGER, PRIMARY KEY(binding,mid));
    CREATE TABLE IF NOT EXISTS checkpoints(binding TEXT PRIMARY KEY, stamp INTEGER NOT NULL);`)
  function atomic(fn) {
    db.exec('BEGIN IMMEDIATE')
    try {
      const result = fn()
      db.exec('COMMIT')
      return result
    } catch (e) { db.exec('ROLLBACK'); throw e }
  }
  const sql = s => db.prepare(s)
  const cursor = () => sql('SELECT stamp FROM checkpoints WHERE binding=?').get(binding)?.stamp ?? 0
  const one = mid => sql('SELECT * FROM inbox WHERE binding=? AND mid=?').get(binding,mid)
  // Already verified by the calling adapter. A confirmed reply may precede its question.
  function store(item) {
    const {mid, stamp, kind} = item
    if (!mid || item.binding !== binding || !Number.isSafeInteger(stamp)) throw Error('invalid input')
    if (kind === 'receipt') {
      sql(`INSERT INTO inbox(binding,mid,stamp,state) VALUES(?,?,?,'sent')
         ON CONFLICT(binding,mid) DO UPDATE SET state='sent',owner=NULL,deadline=NULL`).run(binding,mid,stamp)
    } else if (kind === 'question') {
      sql('INSERT OR IGNORE INTO inbox(binding,mid,stamp) VALUES(?,?,?)').run(binding,mid,stamp)
    } else throw Error('unknown record')
  }
  function commitScan(pages,end) {
    atomic(() => {
      if (!Number.isSafeInteger(end) || !pages.length || end < cursor()) throw Error('invalid scan')
      pages.forEach(({items,more},i) => {
        for (const m of items) {
          if (m.stamp > end) throw Error('beyond scan')
          store(m)
        }
        if (more !== (i < pages.length - 1)) throw Error('missing page')
      })
      sql('INSERT OR REPLACE INTO checkpoints(binding,stamp) VALUES(?,?)').run(binding,end)
    })
  }
  function claim(owner,now,ttl) {
    if (!owner || !Number.isSafeInteger(now) || !Number.isSafeInteger(ttl) || ttl<=0) throw Error('invalid lease')
    return atomic(() => {
      if (sql("SELECT 1 FROM inbox WHERE binding=? AND state='uncertain'").get(binding)) return null
      const q=sql(`SELECT * FROM inbox WHERE binding=? AND state!='sent'
        ORDER BY stamp,rowid LIMIT 1`).get(binding)
      if (!q || q.state==='uncertain' || (q.state==='claimed' && q.deadline>now)) return null
      const generation=q.generation+1
      sql(`UPDATE inbox SET owner=?,generation=?,deadline=?,state='claimed'
        WHERE binding=? AND mid=?`).run(owner,generation,now+ttl,binding,q.mid)
      return {binding,mid:q.mid,owner,generation}
    })
  }
  function beforeSend(ticket,now) {
    if (!ticket || binding!==ticket.binding || !Number.isSafeInteger(now)) return false
    // Commit BEFORE simulated network I/O. Timeout does not release an uncertain send.
    return sql(`UPDATE inbox SET state='uncertain',deadline=NULL
      WHERE binding=? AND mid=? AND state='claimed' AND owner=? AND generation=? AND deadline>?
      AND NOT EXISTS(SELECT 1 FROM inbox e WHERE e.binding=? AND e.state!='sent' AND (e.state='uncertain' OR e.stamp<inbox.stamp))`)
      .run(binding,ticket.mid,ticket.owner,ticket.generation,now,binding).changes===1
  }
  return {cursor,one,commitScan,store,claim,beforeSend,close:()=>db.close()}
}
