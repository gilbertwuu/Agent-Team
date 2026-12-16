// Offline reference only. All service calls go to the injected simulator.
// No deployment entry point, environment reads or live data source.
// Keep service authentication outside the handler. A missing user header never grants service access.
export function makeFixture(transport, { start, goal, period }) {
  const fetch = transport
  const users = ['sample']
  const collect = async () => {
    throw Error('No live source in the offline example')
  }
  const now = () => new Date(Date.now()).toISOString(),
    json = (v, status = 200) =>
      Response.json(v, { status, headers: { 'Cache-Control': 'no-store' } })
  const schema = (properties) => ({
    type: 'object',
    properties,
    required: Object.keys(properties),
    additionalProperties: false,
  })
  const tools = []
  async function handle(req, env, ctx) {
    const db = env.DB,
      path = new URL(req.url).pathname
    const stmt = (sql, ...args) => (args.length ? db.prepare(sql).bind(...args) : db.prepare(sql))
    const run = (...a) => stmt(...a).run(),
      get = async (k) =>
        JSON.parse(
          (await stmt('SELECT val FROM daytest WHERE slot=?', slot(k)).first())?.val ?? 'null',
        )
    const insert = async (k, v) =>
      (
        await run(
          'INSERT OR IGNORE INTO daytest(slot,val,at_time) VALUES(?,?,?)',
          slot(k),
          JSON.stringify(v),
          now(),
        )
      ).meta.changes
    const trace = (k) =>
      run(
        'INSERT INTO daylog(kind,at_time) VALUES(?,?) ON CONFLICT(kind) DO UPDATE SET at_time=excluded.at_time,n=n+1',
        ['prepared', 'delivered', 'auth_verified'].includes(k) ? 'morning_' + k : k,
        now(),
      )
    const user = req.headers.get('oai-authenticated-user-id')

    const night = async (k) =>
      JSON.parse((await stmt('SELECT val FROM daytest WHERE slot=?', k).first())?.val ?? 'null')
    const op = { get, run, stmt, trace, insert, night }

    if (!user && ctx !== service) return json({ error: 'unauthorized' }, 401)
    if (user && user !== 'test') return json({ error: 'forbidden' }, 403)

    if (path === '/audit' && !user) return json(await audit(op, env))
    if (!user && req.method === 'POST') {
      if ((path === '/finish' && Date.now() >= END) || path === '/abort') {
        await expire(op)
        return json(await audit(op, env))
      }
      if (path === '/finish') return json({ wait: Math.ceil((END - Date.now()) / 1000) })
      if (Date.now() >= END) {
        await expire(op)
        return json({ done: true })
      }
      if (await get('closed')) return json({ done: true })
      if (path === '/seal') {
        const v = await req.json()
        const cfg = await unlock(env, v.box)
        const ticket = await auth(cfg)
        if (!(await identity(ticket))) return json({ verified: false })
        await insert('sealed', v.box)
        await insert('evening', v.evening)
        return json({ verified: true, expires: ticket.ttl })
      }
      if (path === '/check') {
        const ticket = await auth(await unlock(env, await get('sealed')))
        return json({ verified: await identity(ticket), expires: ticket.ttl })
      }
      if (path === '/dry') {
        const d = await collect()
        return json({
          at: d.at,
          profiles: d.coverage,
          reviewable: Object.keys(d.posts).length,
          rows: d.rows.length,
          gaps: d.missing.length,
          contentLength: digest(d).length,
        })
      }
      if (path === '/arm' && (await get('subscription'))?.expires >= END && (await get('sealed'))) {
        await insert('armed', true)
        return json({ armed: true })
      }
      if (!(await get('armed'))) return json({ wait: 8, next: 'listen' })
      if (path === '/listen') {
        if (Date.now() < START)
          return json({ wait: Math.ceil((START - Date.now()) / 1000), next: 'listen' })
        return json(await listen(await unlock(env, await get('sealed')), op))
      }
      if (!['/prepare', '/compose', '/run'].includes(path)) return json({}, 404)
      if (Date.now() < GOAL - 720000)
        return json({ wait: Math.ceil((GOAL - 720000 - Date.now()) / 1000), next: 'prepare' })
      if (Date.now() > GOAL + 1800000 || (await get('sent')))
        return json({ done: true, sent: await get('sent') })
      if (path === '/prepare') {
        const d = await prepare(op)
        return json({
          at: d.at,
          posts: Object.values(d.posts).map(({ id, u, body, quote }) => ({
            id,
            u,
            body: body.slice(0, 800),
            quote: quote?.slice(0, 300),
          })),
        })
      }
      if (path === '/compose') {
        if (await get('sending')) return json({ done: true })
        const d = await prepare(op)
        try {
          const board = compose(d, (await req.json()).groups)
          digest(board)
          await insert('edited', board)
          return json({ saved: true, topics: board.rows.length })
        } catch {
          return json({ saved: false })
        }
      }
      return json(await deliver(await unlock(env, await get('sealed')), op))
    }
    if (path !== '/mcp' || req.method !== 'POST') return json({}, 404)
    const { id, method, params: p = {} } = await req.json()
    const ok = (result) =>
      json({ jsonrpc: '2.0', id, result: { resultType: 'complete', ...result } })
    const err = (code, message, reason) =>
      json({
        jsonrpc: '2.0',
        id,
        error: { code, message, ...(reason ? { data: { reason } } : {}) },
      })
    if (method === 'server/discover' || method === 'initialize')
      return ok({
        supportedVersions: ['2026-07-28'],
        protocolVersion: p.protocolVersion || '2025-03-26',
        capabilities: { tools: {}, events: {} },
        serverInfo: { name: 'xh-day', version: '1.0.0' },
      })
    if (method?.startsWith('notifications/')) return new Response(null, { status: 202 })
    if (method === 'ping') return ok({})
    if (method === 'tools/list') return ok({ tools: tools })
    if (method === 'events/list') return ok({ events: [catalog] })
    if (!user) return err(-32602, 'Sign in required')
    const owner = await hash(user),
      subscribed = await get('subscription')

    const bound = await get('owner')
    if ((bound && owner !== bound) || (await get('closed'))) return err(-32602, 'Access denied')
    if (method === 'events/subscribe' || method === 'events/unsubscribe') {
      if (
        p.name !== event ||
        Object.keys(p.arguments || {}).length ||
        p.delivery?.mode !== 'webhook'
      )
        return err(-32602, 'Invalid event')
      const { url, secret } = p.delivery
      const sub = 'sub_' + (await hash(JSON.stringify([owner, url, event, {}]))).slice(0, 28)
      if (method === 'events/unsubscribe') {
        if (subscribed?.sub === sub) await run("DELETE FROM daytest WHERE slot='subscription'")
        await trace('unsubscribe')
        return ok({})
      }
      if (
        (await get('closed')) ||
        !trialEnabled(env) ||
        (subscribed && subscribed.sub !== sub && subscribed.expires > Date.now())
      )
        return err(-32602, 'Unavailable')
      try {
        const challenge = crypto.randomUUID() + crypto.randomUUID()
        const resp = await post(url, secret, sub, { type: 'verification', challenge }, trace)
        if (!resp.ok) throw Error()
        const echo = (await resp.json()).challenge
        if (typeof echo !== 'string' || echo.length !== challenge.length) throw Error()
        let diff = 0
        for (let i = 0; i < challenge.length; i++)
          diff |= challenge.charCodeAt(i) ^ echo.charCodeAt(i)
        if (diff) throw Error()
      } catch {
        await trace('challenge_failed')
        return err(-32015, 'CallbackEndpointError', 'challenge_failed')
      }
      const expires = Math.min(
        END,
        Date.now() + Math.min(90000000, p.ttlMs > 0 ? p.ttlMs : 90000000),
      )

      await insert('owner', owner)
      if ((await get('owner')) !== owner) return err(-32602, 'Access denied')
      await run(
        "INSERT OR REPLACE INTO daytest(slot,val,at_time) VALUES('subscription',?,?)",
        JSON.stringify({ sub, owner, url, secret, expires }),
        now(),
      )
      await trace('subscribed')
      return ok({
        id: sub,
        refreshBefore: new Date(expires).toISOString(),
        cursor: null,
        truncated: false,
      })
    }

    if (method === 'tools/call' && ['xh_feishu_answer', 'xh_feishu_snapshot'].includes(p.name)) {
      const respond = (value, bad = false) =>
        ok({ content: [{ type: 'text', text: JSON.stringify(value) }], isError: bad })

      if (Date.now() < START || Date.now() >= END) return respond('Closed', true)
      if (
        subscribed?.owner !== owner ||
        !trialEnabled(env) ||
        subscribed.expires < Date.now() ||
        (await get('closed')) ||
        !(await get('armed'))
      )
        return respond('Not active', true)

      const report = (await get('sent'))
        ? await get('brief')
        : (await night('sent'))
          ? await night('brief')
          : await get('evening')
      if (!report) return respond('No bulletin', true)
      if (p.name === 'xh_feishu_snapshot') {
        const history = (
          await stmt(
            `SELECT json_extract(val,'$.question') AS question,json_extract(val,'$.ref') AS ref
             FROM (SELECT val, at_time, id FROM daytest WHERE slot LIKE 'q:%'
                   ORDER BY at_time DESC, id DESC LIMIT 10)
             ORDER BY at_time ASC, id ASC`,
          ).all()
        ).results
        return respond({ ...namedSnapshot(report), history })
      }
      const { ref, answer } = p.arguments || {}
      if (
        !/^Q[0-9a-f]{12}$/.test(ref) ||
        typeof answer !== 'string' ||
        !answer.trim() ||
        answer.length > 1200
      )
        return respond('Invalid answer', true)
      const q = await get('q:' + ref)
      if (!q || Date.now() - Date.parse(q.received) > 900000 || (await get('answer:' + ref)))
        return respond('Invalid reference or already sent', true)
      const urls = report.rows.slice(0, 8).flatMap((r) => r.posts.map((t) => t.url))
      if ((answer.match(/https?:\/\/[^\s)）。，]+/g) || []).some((x) => !urls.includes(x)))
        return respond('Only source links permitted', true)
      if (!(await insert('attempt:' + ref, now()))) return respond('Duplicate', true)
      try {
        env = await auth(await unlock(env, await get('sealed')))
        if (!trialEnabled(env) || (await get('closed'))) return respond('Closed', true)
        const result = await fei(env, 'im/v1/messages/' + q.mid + '/reply', {
          msg_type: 'text',
          content: JSON.stringify({ text: '' + answer.trim() }),
          uuid: 'rr-' + ref,
        })
        if (result.data?.chat_id !== env.TRIAL_CHAT || !result.data?.message_id) throw Error()
        await insert('answer:' + ref, {
          received: q.received,
          at: now(),
          hash: (await hash(result.data.message_id)).slice(0, 14),
          matched: true,
          chars: answer.length,
        })
        await trace('replied')
        return respond({ sent: true })
      } catch (e) {
        await trace(/^api_\d+$/.test(e.message) ? e.message : 'reply_failed')
        return respond('Reply failed', true)
      }
    }
    return err(-32601, 'Unsupported method')
  }
  function namedSnapshot(report) {
    const labels = ['点赞', '转发', '回复', '引用']
    const annotate = (z) => ({
      ...z,
      metrics: Object.fromEntries(labels.map((k, i) => [k, z.nums[i]])),
    })
    return {
      at: report.at,
      order: labels,
      rows: report.rows.slice(0, 8).map((r) => ({ ...annotate(r), posts: r.posts.map(annotate) })),
    }
  }
  async function fei(env, path, body) {
    const r = await fetch('https://open.feishu.invalid/open-apis/' + path, {
      method: body ? 'POST' : 'GET',
      redirect: 'manual',
      headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + env.TRIAL_ACCESS },
      body: body ? JSON.stringify(body) : undefined,
    })
    const v = await r.json()
    if (v.code !== 0) throw Error('api_' + Number(v.code))
    return v
  }
  const event = 'xh.day_question'
  const catalog = {
    name: event,
    description: '已绑定的本人原私聊发来的限时榜单问题。仅读取本轮题目。',
    delivery: ['webhook'],
    inputSchema: schema({}),
    payloadSchema: schema({ ref: { type: 'string' }, question: { type: 'string' } }),
  }
  tools.push(
    {
      name: 'xh_feishu_snapshot',
      description: '仅查询本次飞书云端测试已送达榜单和本轮私聊问题。',
      inputSchema: schema({}),
      annotations: { readOnlyHint: true, openWorldHint: false },
    },
    {
      name: 'xh_feishu_answer',
      description: '直接在本人同一飞书私聊回复指定榜单问题，仅一条文本回答，不支持其他收件人。',
      inputSchema: schema({ ref: { type: 'string' }, answer: { type: 'string' } }),
      annotations: {
        readOnlyHint: false,
        destructiveHint: false,
        openWorldHint: true,
        idempotentHint: true,
      },
    },
  )

  const enc = (s) => new TextEncoder().encode(s)
  async function hash(s) {
    return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', enc(s))), (b) =>
      b.toString(16).padStart(2, '0'),
    ).join('')
  }
  function allowed(url) {
    const u = new URL(url)
    if (
      u.protocol !== 'https:' ||
      u.port ||
      u.username ||
      u.password ||
      u.hash ||
      !/(^|\.)(events\.invalid)$/.test(u.hostname)
    )
      throw Error('invalid_host')
    return u.href
  }
  function key(s) {
    if (!/^whsec_[A-Za-z0-9+/=_-]+$/.test(s)) throw Error('invalid_secret')
    const bytes = Uint8Array.from(atob(s.slice(6).replaceAll('-', '+').replaceAll('_', '/')), (c) =>
      c.charCodeAt(0),
    )
    if (bytes.length < 24 || bytes.length > 64) throw Error('invalid_secret')
    return crypto.subtle.importKey('raw', bytes, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'])
  }
  async function post(url, signing, sub, payload, trace) {
    const dest = allowed(url)
    const id = payload.eventId || 'verify_' + crypto.randomUUID(),
      t = String(Math.floor(Date.now() / 1000)),
      body = JSON.stringify(payload)
    const sig = await crypto.subtle.sign('HMAC', await key(signing), enc(id + '.' + t + '.' + body))
    await trace('signed')
    const response = await fetch(dest, {
      method: 'POST',
      body,
      redirect: 'manual',
      headers: {
        'Content-Type': 'application/json',
        'webhook-id': id,
        'webhook-timestamp': t,
        'webhook-signature': 'v1,' + btoa(String.fromCharCode(...new Uint8Array(sig))),
        'X-MCP-Subscription-Id': sub,
      },
    })
    return response
  }

  function trialEnabled(env) {
    return !!((env.DAY_KEY || env.TRIAL_SECRET) && Date.now() < END)
  }
  function exactlyMine(ev, env) {
    const { header: h, event: e } = ev || {},
      m = e?.message
    if (
      !trialEnabled(env) ||
      h?.app_id !== env.TRIAL_APP ||
      !h.event_id ||
      h.event_type !== 'im.message.receive_v1' ||
      e?.sender?.sender_type !== 'user' ||
      e.sender.sender_id?.open_id !== env.TRIAL_UID ||
      m?.chat_type !== 'p2p' ||
      m.chat_id !== env.TRIAL_CHAT ||
      m.message_type !== 'text' ||
      !/^om_[\w-]+$/.test(m.message_id) ||
      !(Math.abs(Date.now() - Number(m.create_time)) < 240000)
    )
      return null
    const s = JSON.parse(m.content).text.trim()

    if (!s || s.length > 2000 || Number(m.create_time) < START || Date.now() < START) return null
    return { id: h.event_id, mid: m.message_id, question: s }
  }

  async function dispatch(env, op, q) {
    const { get, run, insert, trace, stmt } = op
    if (!trialEnabled(env) || !(await get('armed')) || (await get('closed'))) return
    const info = await get('subscription')
    if (!info || info.expires < Date.now()) {
      await trace('subscription_gap')
      return
    }
    const ref = 'Q' + (await hash(q.mid)).slice(0, 12)
    const eid = 'evt_' + (await hash(q.id)).slice(0, 32)
    const val = { mid: q.mid, question: q.question, ref, eid, received: now() }
    const saved = await run(
      "INSERT OR IGNORE INTO daytest(slot,val,at_time) SELECT ?,?,? WHERE NOT EXISTS(SELECT 1 FROM daytest WHERE slot LIKE 'q:%' AND json_extract(val,'$.eid')=?)",
      'q:' + ref,
      JSON.stringify(val),
      now(),
      eid,
    )
    if (!saved.meta.changes) return
    await trace('incoming')
    const msg = {
      eventId: eid,
      name: event,
      timestamp: now(),
      data: { ref, question: q.question },
      cursor: null,
    }
    try {
      const response = await post(info.url, info.secret, info.sub, msg, trace)
      await trace('event_http_' + response.status)
    } catch {
      await trace('event_failed')
    }
  }
  // Feishu SDK wire format. Strings and bytes are length delimited; never coerce 64-bit IDs to Number.
  function vnum(n) {
    n = BigInt(n)
    const a = []
    while (n > 127n) {
      a.push(Number(n & 127n) | 128)
      n >>= 7n
    }
    a.push(Number(n))
    return a
  }
  const field = (i, n) => [i * 8, ...vnum(n)],
    chunk = (i, b) => [i * 8 + 2, ...vnum(b.length), ...b],
    header = (k, v) => chunk(5, [...chunk(1, enc(k)), ...chunk(2, enc(v))])
  function unpack(b) {
    let offset = 0
    const fields = []
    const read = () => {
      let n = 0n
      for (let i = 0; i < 10 && offset < b.length; i++) {
        const c = b[offset++]
        n |= BigInt(c & 127) << BigInt(7 * i)
        if (c < 128) return n
      }
      throw Error('varint')
    }
    while (offset < b.length) {
      const pos = offset,
        tag = Number(read()),
        i = tag >> 3,
        type = tag & 7
      let val
      if (type === 0) val = read()
      else if (type === 2) {
        const len = Number(read())
        if (len > b.length - offset) throw Error('length')
        val = b.slice(offset, offset + len)
        offset += len
      } else throw Error('type')
      fields.push({ i, val, raw: b.slice(pos, offset) })
    }
    return fields
  }
  const utf = (b) => new TextDecoder().decode(b)
  function frame(bytes) {
    const fields = unpack(bytes),
      get = (k) => fields.find((x) => x.i === k)?.val,
      h = {}
    for (const a of fields.filter((o) => o.i === 5)) {
      const pair = unpack(a.val)
      h[utf(pair.find((x) => x.i === 1).val)] = utf(pair.find((x) => x.i === 2).val)
    }
    return {
      h,
      method: Number(get(4)),
      payload: get(8),
      ack: () =>
        new Uint8Array([
          ...fields.filter((t) => t.i !== 8).flatMap((t) => Array.from(t.raw)),
          ...header('biz_rt', '1'),
          ...chunk(8, enc('{"code":200}')),
        ]),
    }
  }
  const ping = (s) =>
    new Uint8Array([
      ...field(1, 0),
      ...field(2, 0),
      ...field(3, s),
      ...field(4, 0),
      ...header('type', 'ping'),
    ])
  async function socket(env, trace, handleEvent) {
    const url = new URL(env.TRIAL_SOCKET)
    if (url.protocol !== 'wss:' || !url.hostname.endsWith('.feishu.invalid') || url.port)
      throw Error('domain')
    const service = url.searchParams.get('service_id')
    const res = await fetch('https://' + url.host + url.pathname + url.search, {
      headers: { Upgrade: 'websocket' },
      redirect: 'manual',
    })
    if (!res.webSocket) {
      await trace('ws_http_' + res.status)
      throw Error('handshake')
    }
    const ws = res.webSocket
    ws.binaryType = 'arraybuffer'
    ws.accept()
    let pong = false
    const parts = new Map()
    ws.addEventListener('message', async (msg) => {
      try {
        const p = frame(
          new Uint8Array(msg.data instanceof Blob ? await msg.data.arrayBuffer() : msg.data),
        )
        if (p.method === 0) {
          if (p.h.type === 'pong') {
            pong = true
            await trace('pong')
          }
          return
        }
        if (p.method !== 1 || p.h.type !== 'event') return
        let payload = p.payload
        if (+p.h.sum > 1) {
          if (+p.h.sum > 32 || parts.size > 15) return
          const bucket = parts.get(p.h.message_id) || new Map()
          parts.set(p.h.message_id, bucket)
          bucket.set(+p.h.seq, payload)
          if (bucket.size !== +p.h.sum) return
          payload = new Uint8Array(
            [...bucket.entries()].sort((a, b) => a[0] - b[0]).flatMap((x) => Array.from(x[1])),
          )
          parts.delete(p.h.message_id)
        }
        const q = exactlyMine(JSON.parse(utf(payload)), env)
        ws.send(p.ack())
        if (q) await handleEvent(q)
      } catch {
        await trace('receive_failed')
      }
    })
    ws.addEventListener('close', () => trace('ws_close'))
    ws.addEventListener('error', () => trace('ws_error'))
    ws.send(ping(service))
    const timer = setInterval(() => {
      if (ws.readyState === 1) ws.send(ping(service))
    }, 30000)
    return {
      ok: () => pong && ws.readyState === 1,
      close: () => {
        clearInterval(timer)
        try {
          ws.close(1000, 'done')
        } catch {}
      },
    }
  }
  const stamp = (id) => Number(BigInt(id) >> 22n) + 1288834974657
  const padDate = (s) =>
    new Date(Date.parse(s) + 28800000).toISOString().slice(5, 16).replace('T', ' ')
  const format = (n) => n.toLocaleString('en-US')
  function digest(d) {
    const rows = d.rows.slice(0, 8)

    if (Date.now() - Date.parse(d.at) > 2600000) throw Error('empty')
    const links = new Set()
    const skip = d.added.length + d.missing.length + d.unchecked
    const covered = Object.values(d.coverage).filter((z) => z.seen > 0).length
    const body = [
      [
        {
          tag: 'text',
          text:
            '北京时间 ' +
            padDate(new Date(Date.parse(d.at) - 86400000).toISOString()) +
            ' 至 ' +
            padDate(d.at) +
            '。样本账号中有 ' +
            covered +
            ' 个主页读到公开帖，公开页可能漏帖。' +
            (skip ? '另有 ' + skip + ' 条候选未核实或未完成分组，不计入排名。' : '') +
            (d.edited ? '' : '仅列可复核且已确认分组的话题。') +
            (rows.length ? '按点赞、转发、回复、引用合计排名。' : '暂无可核实话题，不用旧榜补位。'),
        },
      ],
    ]
    let last = Infinity
    for (const [i, r] of rows.entries()) {
      if (
        r.total > last ||
        r.total !== r.posts.reduce((s, t) => s + t.nums.reduce((v, n) => v + n, 0), 0)
      )
        throw Error('score')
      last = r.total
      const line = [
        {
          tag: 'text',
          text:
            [...new Set(r.posts.map((t) => '@' + t.u))].join('、') +
            '　' +
            r.nums.map((n, k) => ['赞', '转发', '回复', '引用'][k] + ' ' + format(n)).join('  ') +
            '  ',
        },
      ]
      for (const t of r.posts) {
        if (
          links.has(t.id) ||
          !users.includes(t.u) ||
          t.url !== 'https://source.invalid/' + t.u + '/status/' + t.id ||
          stamp(t.id) >= Date.parse(d.at) ||
          stamp(t.id) < Date.parse(d.at) - 86400000
        )
          throw Error('post')
        links.add(t.id)
        line.push({ tag: 'a', text: '原帖 ' + padDate(t.published) + '  ', href: t.url })
      }
      body.push(
        [{ tag: 'text', text: i + 1 + '. ' + r.title + ' ｜ ' + format(r.total), style: ['bold'] }],
        [{ tag: 'text', text: r.summary }],
        line,
      )
    }

    body.push([{ tag: 'text', text: '测试期间可直接在这里追问榜单内容。' }])
    const content = JSON.stringify({
      zh_cn: { title: '【08:00 云端晨报】离线样例 · ' + padDate(d.at), content: body },
    })
    if (enc(content).length > 28000) throw Error('score')
    return content
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms))
  async function obtain(env, ws) {
    if (!trialEnabled(env)) throw Error('expired')
    const res = await fetch(
      'https://open.feishu.invalid/' +
        (ws ? 'callback/ws/endpoint' : 'open-apis/auth/v3/tenant_access_token/internal'),
      {
        method: 'POST',
        redirect: 'manual',
        headers: { 'Content-Type': 'application/json', locale: 'zh' },
        body: JSON.stringify(
          ws
            ? { AppID: env.TRIAL_APP, AppSecret: env.TRIAL_SECRET }
            : { app_id: env.TRIAL_APP, app_secret: env.TRIAL_SECRET },
        ),
      },
    )
    if (!res.ok) throw Error('auth_http_' + res.status)
    const b = await res.json()
    if (b.code !== 0) throw Error('auth_code_' + Number(b.code))
    if (ws) {
      if (!b.data?.URL) throw Error('no_url')
      return b.data.URL
    }
    if (!b.tenant_access_token || !(b.expire > 30)) throw Error('no_token')
    return { ...env, TRIAL_ACCESS: b.tenant_access_token, ttl: b.expire }
  }
  const auth = (e) => obtain(e, false)
  async function identity(e) {
    return (await fei(e, 'bot/v3/info')).bot?.app_name === '示例机器人'
  }
  const safe = (e) =>
    /^(auth_http_\d+|auth_code_\d+|api_\d+|expired|no_token|no_url|identity|domain|handshake|no_pong|empty|score|post|receipt|timeout)$/.test(
      e.message,
    )
      ? e.message
      : 'failed'
  // Use a separate database for each trial. The period stays fixed when rescheduling.
  const START = Date.parse(start),
    END = START + 86400000,
    GOAL = Date.parse(goal)
  if (
    !Number.isFinite(START) ||
    !Number.isFinite(GOAL) ||
    GOAL < START ||
    GOAL >= END ||
    typeof period !== 'string' ||
    !/^[A-Za-z0-9_-]{1,36}$/.test(period)
  )
    throw Error('invalid trial')
  const deliveryId = 'day-' + period
  const bulletinKeys = new Set(['prepared', 'edited', 'sending', 'brief', 'sent'])
  const slot = (k) => (bulletinKeys.has(k) ? period + ':' + k : k)
  function verifiedTime(result, chat) {
    const created = Number(result.data?.create_time)
    if (
      result.data?.chat_id !== chat ||
      !result.data.message_id ||
      !Number.isSafeInteger(created) ||
      created <= 0
    )
      throw Error('receipt')
    return created
  }
  const un64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0))
  async function unlock(env, box) {
    if (!env.DAY_KEY || !box || Date.now() >= END) throw Error('expired')
    const key = await crypto.subtle.importKey('raw', un64(env.DAY_KEY), 'AES-GCM', false, [
      'decrypt',
    ])
    const all = un64(box)
    const [TRIAL_SECRET, TRIAL_APP, TRIAL_UID, TRIAL_CHAT] = JSON.parse(
      utf(
        new Uint8Array(
          await crypto.subtle.decrypt(
            { name: 'AES-GCM', iv: all.slice(0, 12) },
            key,
            all.slice(12),
          ),
        ),
      ),
    )
    return { DB: env.DB, TRIAL_SECRET, TRIAL_APP, TRIAL_UID, TRIAL_CHAT, TRIAL_END: END }
  }
  async function audit(op, env) {
    const { get, stmt } = op
    const stats = (await stmt('SELECT kind,n,at_time FROM daylog ORDER BY at_time').all()).results
    const gaps = await stmt(
      'WITH s AS (SELECT opened,closed,lag(coalesce(closed,opened)) OVER (ORDER BY opened) AS prev FROM sessions) SELECT count(*) AS sessions, min(opened) AS firstMs,max(coalesce(closed,opened)) AS lastMs,max(opened-prev) AS longestGapMs,sum(case when opened-prev>60000 then 1 else 0 end) AS gapsOverMinute FROM s',
    ).first()
    const a = await get('subscription')
    return {
      start: START,
      end: END,
      goal: GOAL,
      active:
        Date.now() >= START && Date.now() < END && !!(await get('armed')) && !(await get('closed')),
      keyConfigured: !!env.DAY_KEY && env.DAY_KEY !== 'DISABLED',
      sealed: !!(await get('sealed')),
      closed: !!(await get('closed')),
      subscriptionUntil: a?.expires || null,
      sent: await get('sent'),
      attempted: !!(await get('sending')),
      nightSent: await op.night('sent'),
      nightCheck: await verifyNight(op),
      stats,
      gaps,
    }
  }
  async function verifyNight(op) {
    const d = await op.night('brief')
    if (!d?.rows) return null
    const ids = new Set(),
      end = Date.parse(d.at)
    let valid = Number.isFinite(end),
      links = 0
    for (const [i, row] of d.rows.entries()) {
      const sums = [0, 0, 0, 0]
      for (const p of row.posts) {
        const when = stamp(p.id)
        if (
          ids.has(p.id) ||
          when >= end ||
          when < end - 86400000 ||
          !users.includes(p.u) ||
          p.url !== 'https://source.invalid/' + p.u + '/status/' + p.id ||
          p.nums.length !== 4 ||
          !p.nums.every((n) => Number.isSafeInteger(n) && n >= 0)
        )
          valid = false
        ids.add(p.id)
        if (i < 8) links++
        p.nums.forEach((n, j) => {
          sums[j] += n
        })
      }
      if (
        row.total !== sums.reduce((a, b) => a + b, 0) ||
        row.nums.some((n, j) => n !== sums[j]) ||
        (i && row.total > d.rows[i - 1].total)
      )
        valid = false
    }
    return {
      at: d.at,
      valid,
      posts: ids.size,
      topics: d.rows.length,
      links,
      missing: d.missing.length + d.unchecked + d.added.length,
    }
  }
  async function expire(op) {
    await op.insert('closed', true)
    await op.run(
      "DELETE FROM daytest WHERE slot NOT IN ('closed','sent','sending','brief',?,?,?)",
      slot('sent'),
      slot('sending'),
      slot('brief'),
    )
  }

  function compose(d, gs) {
    if (!Array.isArray(gs)) throw Error('groups')
    const ids = new Set(),
      titles = new Set(),
      rows = []
    for (const g of gs) {
      if (!Array.isArray(g?.ids) || !g.ids.length) throw Error('ids')
      for (const [key, n] of [
        ['title', 60],
        ['summary', 220],
      ]) {
        if (
          typeof g[key] !== 'string' ||
          !g[key].trim() ||
          g[key].length > n ||
          /[\x00-\x1f]|https?:|@all|<at\b|绝无遗漏|确定没发/i.test(g[key])
        )
          throw Error('text')
      }
      if (titles.has(g.title)) throw Error('duplicate')
      titles.add(g.title)
      const posts = g.ids.map((i) => {
        if (typeof i !== 'string' || !/^\d{16,20}$/.test(i) || ids.has(i) || !d.posts[i])
          throw Error('post')
        ids.add(i)
        return d.posts[i]
      })
      const nums = [0, 1, 2, 3].map((k) => posts.reduce((s, t) => s + t.nums[k], 0))
      rows.push({
        title: g.title,
        summary: g.summary,
        ids: g.ids,
        posts,
        nums,
        total: nums.reduce((x, y) => x + y),
        latest: Math.max(...g.ids.map(stamp)),
      })
    }
    if (ids.size !== Object.keys(d.posts).length) throw Error('coverage')
    rows.sort((a, b) => b.total - a.total || b.latest - a.latest)
    return { ...d, rows, edited: true, added: [], missing: d.rawMissing }
  }
  async function prepare(op) {
    let d = await op.get('prepared')
    if (!d) {
      const fresh = await collect()
      await op.insert('prepared', fresh)
      d = await op.get('prepared')
      await op.trace('prepared')
    }
    return d
  }
  async function deliver(env, op) {
    const { get, trace, insert } = op,
      goal = GOAL
    if (
      !trialEnabled(env) ||
      (await get('closed')) ||
      Date.now() < goal - 720000 ||
      Date.now() >= goal + 1800000
    )
      return { done: true, reason: 'off' }
    if ((await get('sent')) || (await get('sending')))
      return { done: true, sent: await get('sent') }
    try {
      const d = await prepare(op)
      if (goal - Date.now() > 36000)
        return { next: 'run', wait: Math.max(1, Math.floor((goal - Date.now() - 25000) / 1000)) }
      const ticket = await auth(env)
      if (!(await identity(ticket))) throw Error('identity')
      if (goal - Date.now() > 6000) await wait(goal - Date.now() - 6000)
      if ((await get('closed')) || (await get('sending'))) return { done: true }
      const data = (await get('edited')) || d
      const content = digest(data)
      const renewed = await auth(env)
      if (!(await identity(renewed))) throw Error('identity')
      await trace('auth_verified')
      if (!(await insert('sending', true))) return { done: true }
      await insert('brief', { ...data, posts: undefined })
      while (Date.now() < goal) await wait(goal - Date.now())
      if (!trialEnabled(env) || Date.now() > goal + 1800000 || (await get('closed')))
        return { done: true, reason: 'late' }
      const started = Date.now()
      const result = await fei(renewed, 'im/v1/messages?receive_id_type=open_id', {
        receive_id: env.TRIAL_UID,
        msg_type: 'post',
        content,
        uuid: deliveryId,
      })
      const ack = Date.now()
      const created = verifiedTime(result, env.TRIAL_CHAT)
      const sent = {
        started,
        ack,
        created,
        matched: true,
        items: data.rows.slice(0, 8).length,
        edited: !!data.edited,
      }
      await insert('sent', sent)
      await trace('delivered')
      return { done: true, sent }
    } catch (e) {
      const code = safe(e)
      await trace(code)
      return { done: !!(await get('sending')), next: 'run', wait: 8, reason: code }
    }
  }
  async function listen(env, op) {
    const { get, run, trace, insert } = op,
      begin = Date.now(),
      end = Math.min(begin + 51000, END)
    if (begin >= END || (await get('closed'))) return { done: true }
    const busy = await run(
      "INSERT INTO daytest(slot,val,at_time) VALUES('lease',?,?) ON CONFLICT(slot) DO UPDATE SET val=excluded.val,at_time=excluded.at_time WHERE CAST(daytest.val AS INTEGER)<?",
      String(begin + 22000),
      now(),
      begin,
    )
    if (!busy.meta.changes) return { next: 'listen', wait: 6 }
    let ws,
      attempts = 0,
      opened = 0,
      backup = false
    const pending = new Set()
    function hold(job) {
      const j = job.catch(() => trace('dispatch_error'))
      pending.add(j)
      return j.finally(() => pending.delete(j))
    }
    const connect = async () => {
      const url = await obtain(env, true)
      ws = await socket({ ...env, TRIAL_SOCKET: url }, trace, (q) => hold(dispatch(env, op, q)))
      for (let i = 0; i < 25 && !ws.ok(); i++) await wait(200)
      if (!ws.ok()) throw Error('no_pong')
      opened = Date.now()
      await run('INSERT INTO sessions(opened,closed) VALUES(?,NULL)', opened)
      await trace('online')
    }
    const close = async () => {
      ws?.close()
      if (opened) await run('UPDATE sessions SET closed=? WHERE opened=?', Date.now(), opened)
      opened = 0
    }
    try {
      await trace('listener_request')
      while (Date.now() < end && trialEnabled(env) && !(await get('closed'))) {
        await run("UPDATE daytest SET val=? WHERE slot='lease'", String(Date.now() + 22000))
        if (!ws?.ok()) {
          if (++attempts > 3) break
          await close()
          await connect()
        }
        const diff = GOAL - Date.now()
        if (!backup && diff <= 30000 && diff > -1800000 && !(await get('sending'))) {
          backup = true
          hold(deliver(env, op))
        }
        if (diff < 90000 && diff > 30000 && !(await get('prepared'))) hold(prepare(op))
        await wait(Math.min(4800, Math.max(0, end - Date.now())))
      }
    } catch (e) {
      await trace('retry_' + safe(e))
    } finally {
      await close()
      await Promise.allSettled([...pending])
      await run("DELETE FROM daytest WHERE slot='lease'")
      await trace('listener_return')
    }
    if (Date.now() >= END) {
      await expire(op)
      return { done: true }
    }
    return { next: 'listen', wait: 0 }
  }

  const service = Symbol()
  return {
    START,
    END,
    GOAL,
    dispatch,
    deliveryId,
    verifiedTime,
    slot,
    exactlyMine,
    compose,
    request: (req, env, isService = false) => handle(req, env, isService ? service : null),
  }
}
