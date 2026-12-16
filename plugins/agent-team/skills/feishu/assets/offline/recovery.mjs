// Offline reference only. All inputs are normalized fixtures, times are epoch ms.
// One instance per binding. A real deployment needs durable, encrypted storage,
// atomic claims, authenticated history and real receipt reconciliation.
export function inbox({app, chat, user, start, retention, overlap}) {
  if (![app, chat, user].every(Boolean) || ![start,retention,overlap].every(Number.isSafeInteger)
      || retention <= 0 || overlap < 0 || overlap > retention) throw Error('binding or window')
  const questions = new Map(), answered = new Set(), claims = new Map()
  let cursor = start
  const mine = m => m.chat === chat && m.type === 'p2p' && !m.deleted && !!m.id
  function accept(m, floor, end) {
    if (!mine(m) || !Number.isSafeInteger(m.at) || m.at < floor || m.at > end) return
    if (m.from === 'app' && m.sender === app && m.parent) {
      answered.add(m.parent)
      claims.delete(m.parent)
    } else if (m.from === 'user' && m.sender === user && m.kind === 'text' &&
               !answered.has(m.id) && !questions.has(m.id)) {
      questions.set(m.id, {id:m.id, at:m.at, seq:questions.size, period:m.period})
    }
  }
  function scan(pages, end) {
    const floor = Math.max(start, end-retention, cursor-overlap)
    if (!Number.isSafeInteger(end) || end < cursor || !Array.isArray(pages) || !pages.length) throw Error('window')
    // Validate the full batch before exposing any question to a worker.
    for (const [i,page] of pages.entries()) {
      if (page?.more !== (i < pages.length-1) || !Array.isArray(page.items) ||
          !page.items.every(m => m && typeof m === 'object')) throw Error('partial')
    }
    for (const page of pages) for (const m of page.items) accept(m,floor,end)
    cursor=end
  }
  const earliest = () => [...questions.values()].filter(q=>!answered.has(q.id))
    .sort((a,b)=>a.at-b.at || a.seq-b.seq)[0]
  const uncertain = () => [...claims.values()].includes(null)
  function claim(worker, reports) {
    if (!worker) throw Error('worker')
    if (uncertain()) return null
    const q=earliest()
    if (!q || claims.has(q.id)) return null
    const selected=reports.filter(r=>r.app===app && r.chat===chat && r.confirmed &&
      r.created<=q.at && (!q.period || r.period===q.period))
      .sort((a,b)=>b.created-a.created)[0]
    if (!selected?.snapshot) return {blocked:'missing snapshot'}
    claims.set(q.id,worker)
    return {id:q.id,period:selected.period,snapshot:selected.snapshot}
  }
  function beforeSend(worker,id,latest) {
    for(const m of latest) if (mine(m) && m.from==='app' && m.sender===app && m.parent===id) {
      answered.add(id)
      claims.delete(id)
    }
    if (!worker || answered.has(id) || !claims.has(id) || claims.get(id)!==worker) return false
    if (uncertain() || earliest()?.id !== id) {
      claims.delete(id)
      return false
    }
    // An ambiguous send stays blocked pending reconciliation.
    claims.set(id,null)
    return true
  }
  return {
    scan,claim,beforeSend,checkpoint:()=>cursor,
    live:(m,end)=>accept(m,Math.max(start,end-retention),end),
  }
}

export function renewal({original,checked,current,matching}) {
  if(!Number.isSafeInteger(original) || !Number.isSafeInteger(checked) || checked<=original) return 'too early'
  if(!matching || !Number.isSafeInteger(current)) return 'unknown'
  return current>checked ? 'extended' : 'expired'
}
