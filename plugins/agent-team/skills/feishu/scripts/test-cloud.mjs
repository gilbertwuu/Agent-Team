// Run in a separate Node process with a simulated clock and in-memory database.
import { makeFixture } from '../assets/offline/worker.mjs'
import { DatabaseSync } from 'node:sqlite'
import { readFileSync } from 'node:fs'
import { strict as assert } from 'node:assert'
import { randomBytes, createCipheriv } from 'node:crypto'
const db = new DatabaseSync(':memory:')
db.exec(readFileSync(new URL('../assets/offline/schema.sql', import.meta.url), 'utf8'))
const key = randomBytes(32),
  iv = randomBytes(12),
  c = createCipheriv('aes-256-gcm', key, iv)
const box = Buffer.concat([
  iv,
  c.update(JSON.stringify(['test', 'app', 'u', 'c'])),
  c.final(),
  c.getAuthTag(),
]).toString('base64')
const env = {
  DAY_KEY: key.toString('base64'),
  DB: {
    prepare(q) {
      const st = db.prepare(q)
      let a = []
      return {
        bind(...v) {
          a = v
          return this
        },
        run() {
          return { meta: st.run(...a) }
        },
        first() {
          return st.get(...a)
        },
        all() {
          return { results: Object.freeze(st.all(...a)) }
        },
      }
    },
  },
}
const call = async (path, data = {}, user = false) =>
  await (
    await worker.request(
      new Request('https://example.invalid' + path, {
        method: 'POST',
        headers: user ? { 'oai-authenticated-user-id': 'test' } : {},
        body: JSON.stringify(data),
      }),
      env,
      !user,
    )
  ).json()
const rpc = async (method, params) => (await call('/mcp', { id: 1, method, params }, true)).result
globalThis.fetch = () => {
  throw Error('Network disabled')
}
const schedule = {
  start: '2028-02-01T22:50:00+08:00',
  goal: '2028-02-02T08:00:00+08:00',
  period: 'sample-morning',
}
const worker = makeFixture(simulate, schedule)
const { slot, deliveryId, verifiedTime } = worker
const delayed = makeFixture(simulate, { ...schedule, goal: '2028-02-02T08:05:00+08:00' })
assert.equal(delayed.deliveryId, deliveryId)
assert.equal(delayed.slot('sending'), slot('sending'))
assert.notEqual(makeFixture(simulate, { ...schedule, period: 'another' }).deliveryId, deliveryId)
assert.throws(() => verifiedTime({ data: { chat_id: 'c', message_id: 'x' } }, 'c'))
assert.throws(() =>
  verifiedTime({ data: { chat_id: 'other', message_id: 'x', create_time: 1 } }, 'c'),
)
assert.throws(() => makeFixture(simulate, { ...schedule, goal: '2028-02-03T08:00:00+08:00' }))
const { START, END, GOAL, dispatch, exactlyMine, compose } = worker
let time = START - 20000,
  tickets = 0,
  tokens = 0,
  sends = 0,
  messages = 0,
  replies = 0
Date.now = () => time
const saved = setTimeout
global.setTimeout = (cb, m) => {
  time += m
  return saved(cb, 0)
}
async function simulate(url, opts) {
  assert.ok(new URL(url).hostname.endsWith('.invalid'))
  if (url.endsWith('/internal'))
    return Response.json({ code: 0, tenant_access_token: 'T' + ++tokens, expire: 3600 })
  if (url.endsWith('/bot/v3/info'))
    return Response.json({ code: 0, bot: { app_name: '示例机器人' } })
  if (url.endsWith('/endpoint'))
    return Response.json({
      code: 0,
      data: { URL: 'wss://ws.feishu.invalid/test?service_id=' + ++tickets },
    })
  if (opts.headers.Upgrade) {
    let fn
    return {
      webSocket: {
        readyState: 1,
        accept() {},
        addEventListener(k, f) {
          if (k === 'message') fn = f
        },
        send(b) {
          b[b.indexOf(105)] = 111
          fn({ data: b })
        },
        close() {
          this.readyState = 3
        },
      },
    }
  }
  const data = JSON.parse(opts.body)
  if (data.challenge) return Response.json(data)
  if (data.eventId) {
    messages++
    return Response.json({})
  }
  if (url.endsWith('/reply')) replies++
  else {
    assert.match(url, /im\/v1\/messages/)
    assert.equal(time, GOAL)
    assert.equal(data.uuid, deliveryId)
    sends++
  }
  return Response.json({
    code: 0,
    data: { message_id: 'x', chat_id: 'c', create_time: String(time) },
  })
}
const run = (q, ...a) => ({ meta: db.prepare(q).run(...a) })
const get = (k) =>
  JSON.parse(db.prepare('SELECT val FROM daytest WHERE slot=?').get(k)?.val ?? 'null')
assert.equal((await worker.request(new Request('https://example.invalid/audit'), env)).status, 401)
assert.equal(
  (
    await worker.request(
      new Request('https://example.invalid/mcp', {
        headers: { 'oai-authenticated-user-id': 'other' },
      }),
      env,
    )
  ).status,
  403,
)
assert.equal((await call('/listen')).next, 'listen')
assert.ok((await call('/seal', { box, evening: { rows: [] } })).verified)
const sub = await rpc('events/subscribe', {
  name: 'xh.day_question',
  arguments: {},
  delivery: {
    mode: 'webhook',
    url: 'https://events.invalid/test',
    secret: 'whsec_' + btoa('x'.repeat(32)),
  },
})
assert.ok(sub.id)
assert.equal((await call('/audit')).subscriptionUntil, END)
assert.ok((await call('/finish')).wait > 0)
assert.ok((await call('/arm')).armed)
assert.equal((await call('/listen')).wait, 20)
time = START
assert.equal((await call('/check')).verified, true)
for (let i = 0; i < 3; i++) assert.equal((await call('/listen')).next, 'listen')
assert.equal(tickets, 3)
assert.equal((await call('/audit')).gaps.sessions, 3)
for (let i = 0; i < 3; i++) {
  const ev = {
    header: { event_id: 'e' + i, event_type: 'im.message.receive_v1', app_id: 'app' },
    event: {
      sender: { sender_type: 'user', sender_id: { open_id: 'u' } },
      message: {
        chat_id: 'c',
        chat_type: 'p2p',
        message_id: 'om_' + i,
        message_type: 'text',
        create_time: time,
        content: JSON.stringify({ text: '问题' + i }),
      },
    },
  }
  const cfg = { TRIAL_SECRET: 'test', TRIAL_CHAT: 'c', TRIAL_APP: 'app', TRIAL_UID: 'u' }
  for (const k of ['TRIAL_CHAT', 'TRIAL_APP', 'TRIAL_UID'])
    assert.equal(exactlyMine(ev, { ...cfg, [k]: 'other' }), null)
  for (const change of [
    { chat_type: 'group' },
    { create_time: time - 240001 },
    { message_type: 'image' },
  ])
    assert.equal(
      exactlyMine(
        { ...ev, event: { ...ev.event, message: { ...ev.event.message, ...change } } },
        cfg,
      ),
      null,
    )
  for (let j = 0; j < 2; j++)
    await dispatch(cfg, { get, run, trace: () => {} }, exactlyMine(ev, cfg))
}
assert.equal(messages, 3)
const history = JSON.parse(
  (await rpc('tools/call', { name: 'xh_feishu_snapshot' })).content[0].text,
).history
assert.deepEqual(history.map(m => m.question), ['问题0', '问题1', '问题2'])
for (const item of history) assert.equal(Date.parse(get('q:' + item.ref).received), time)
assert.equal(
  (
    await rpc('tools/call', {
      name: 'xh_feishu_answer',
      arguments: { ref: history[0].ref, answer: 'https://other.invalid/' },
    })
  ).isError,
  true,
)
for (const { ref } of history)
  for (let n = 0; n < 2; n++)
    await rpc('tools/call', { name: 'xh_feishu_answer', arguments: { ref, answer: 'mock' } })
assert.equal(replies, 3)
assert.equal(GOAL, Date.parse('2028-02-02T08:00:00+08:00'))
const last = { at: '2028-02-01T15:01:40Z', rows: [], missing: [], unchecked: 0, added: [] }
const put = (k, v) =>
  run("INSERT INTO daytest(slot,val,at_time) VALUES(?,?,'now')", k, JSON.stringify(v))
put('sent', { items: 8, created: Date.parse('2028-02-01T23:05:00+08:00') })
for (const k of ['prepared', 'edited', 'brief']) put(k, last)
put('sending', true)
const snapshot = async () =>
  JSON.parse((await rpc('tools/call', { name: 'xh_feishu_snapshot' })).content[0].text)
assert.equal((await snapshot()).at, last.at)
assert.equal((await call('/audit')).sent, null)
assert.equal((await call('/audit')).nightSent.items, 8)
time = Date.parse('2028-02-01T23:28:00+08:00')
assert.equal((await call('/run')).next, 'prepare')
assert.equal(sends, 0)
time = GOAL - 450000
const id = String(BigInt(time - 1288834975657) * 4194304n)
const post = {
  published: new Date(time - 1000).toISOString(),
  id,
  u: 'sample',
  url: 'https://source.invalid/sample/status/' + id,
  nums: [1, 1, 1, 1],
}
const data = {
  at: new Date(time).toISOString(),
  posts: { [id]: post },
  rawMissing: [],
  coverage: {},
  rows: [],
  added: [],
  missing: [],
  unchecked: 0,
}
run(
  "INSERT INTO daytest(slot,val,at_time) VALUES(?,?,'now')",
  slot('prepared'),
  JSON.stringify(data),
)
const g = { ids: [id], title: '测试', summary: '模拟' }
assert.throws(() => compose(data, [g, g]))
assert.ok((await call('/compose', { groups: [g] })).saved)
let result = await call('/run')
assert.equal(result.next, 'run')
time += result.wait * 1000
await Promise.all([call('/run'), call('/run')])
assert.equal(sends, 1)
assert.equal((await snapshot()).at, data.at)
assert.equal(get('sent').items, 8)
assert.equal(get(slot('sent')).items, 1)
const receipt = (await call('/audit')).sent
assert.equal(receipt.items, 1)
assert.equal(receipt.created, GOAL)
assert.equal(receipt.matched, true)
assert.equal((await snapshot()).rows[0].total, 4)
assert.equal((await snapshot()).rows[0].metrics['回复'], 1)
await call('/listen')
assert.equal(sends, 1)
await call('/run')
assert.equal(sends, 1)
// Fault injection only in :memory:. Do not remove records or unlock real deliveries.
run('DELETE FROM daytest WHERE slot=?', slot('sent'))
assert.ok((await call('/run')).done)
assert.equal(sends, 1)
run('DELETE FROM daytest WHERE slot=?', slot('sending'))
time = GOAL + 1801000
assert.ok((await call('/run')).done)
await call('/listen')
assert.equal(sends, 1)
time = END
assert.ok((await call('/listen')).done)
assert.equal((await call('/audit')).sealed, false)
assert.equal(get('subscription'), null)
assert.ok((await call('/finish')).closed)
assert.equal(get('sealed'), null)
assert.equal((await call('/audit')).subscriptionUntil, null)
assert.equal((await call('/audit')).keyConfigured, true)
env.DAY_KEY = 'DISABLED'
assert.equal((await call('/audit')).keyConfigured, false)
delete env.DAY_KEY
assert.equal((await call('/audit')).keyConfigured, false)
assert.ok((await call('/run')).done)
assert.equal(db.prepare("SELECT COUNT(*) AS n FROM daytest WHERE slot LIKE 'q:%'").get().n, 0)
assert.equal(sends, 1)
assert.equal(replies, 3)
console.log('OK', { sends, tickets, messages, replies })
