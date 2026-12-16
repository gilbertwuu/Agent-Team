// Isolated decision model. No network, real authorization, scheduling or persistent storage.
export function inspect(s) {
  if(!s.private || !s.authorized || s.operatorStop || s.taskId!==s.expectedId || !s.expectedId)
    return 'stop'
  if(s.paused) {
    if(s.provenOldTrialError && s.canResume && s.noNewerChanges && !s.retried)return 'resume-once-and-verify'
    return 'escalate'
  }
  if(!s.heartbeat || !s.scanOK || !s.primaryRecent || s.backlog) {
    if(!s.retried)return 'recover-and-check'
    if(!s.heartbeat || !s.scanOK || s.backlog || s.previousGap)return 'escalate'
    if(s.subscription)return 'temporary-only'
  }
  return s.subscription?'healthy':'escalate'
}
export function notice(s,decision) {
  if(decision!=='escalate')return 'silent'
  if(!s.noticeAuthorized || !s.available)return 'record-for-owner'
  if(s.receipt)return 'suppress'
  if(s.attempted)return 'reconcile-first'
  return 'claim-before-send'
}
