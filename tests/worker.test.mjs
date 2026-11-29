// Tests for the sync Worker (worker/worker.js), run with: node --test tests/
// The Worker runs here against an in-memory stand-in for Cloudflare KV; push services are faked, so nothing leaves this machine.
import test from 'node:test';
import assert from 'node:assert/strict';
import worker, { encryptPush, evening } from '../worker/worker.js';

function kv() {
  const m = new Map();
  return {
    m,
    async get(k, t) { const v = m.get(k); return v === undefined ? null : t === 'json' ? JSON.parse(v) : v },
    async put(k, v) { m.set(k, v) },
    async delete(k) { m.delete(k) },
    async list({ prefix }) { return { keys: [...m.keys()].filter(k => k.startsWith(prefix)).map(name => ({ name })), list_complete: true } },
  };
}
const env = (dev = false) => ({ KV: kv(), ...(dev ? { ASSETS: { fetch: () => new Response('app') } } : {}) });
const ctx = () => { const w = []; return { waitUntil: p => w.push(p), done: () => Promise.all(w) } };
const call = async (e, method, path, body, headers = {}) => {
  const c = ctx(), r = await worker.fetch(new Request('https://yak-sync.test' + path, { method, body, headers }), e, c);
  await c.done();
  return { status: r.status, json: r.headers.get('Content-Type')?.includes('json') ? await r.json() : await r.text() };
};
const hex = n => [...crypto.getRandomValues(new Uint8Array(n))].map(x => x.toString(16).padStart(2, '0')).join('');
const b64u = a => Buffer.from(a).toString('base64url');

// A real browser-style push subscription (P-256 key + auth secret), so encryption can be checked end to end
async function phone(host = 'web.push.apple.com') {
  const kp = await crypto.subtle.generateKey({ name: 'ECDH', namedCurve: 'P-256' }, true, ['deriveBits']);
  const pub = new Uint8Array(await crypto.subtle.exportKey('raw', kp.publicKey)), auth = crypto.getRandomValues(new Uint8Array(16));
  return { kp, sub: { endpoint: `https://${host}/push/${hex(20)}`, keys: { p256dh: b64u(pub), auth: b64u(auth) } } };
}
// What the phone does on receipt (RFC 8291), written separately from the Worker so the two check each other
async function decrypt(ph, body) {
  const hmac = async (k, d) => new Uint8Array(await crypto.subtle.sign('HMAC', await crypto.subtle.importKey('raw', k, { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']), d));
  const cat = (...a) => Buffer.concat(a.map(x => Buffer.from(x))), enc = s => new TextEncoder().encode(s);
  const salt = body.slice(0, 16), idlen = body[20], asPub = body.slice(21, 21 + idlen), ct = body.slice(21 + idlen);
  const ua = Buffer.from(ph.sub.keys.p256dh, 'base64url'), auth = Buffer.from(ph.sub.keys.auth, 'base64url');
  const asKey = await crypto.subtle.importKey('raw', asPub, { name: 'ECDH', namedCurve: 'P-256' }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: 'ECDH', public: asKey }, ph.kp.privateKey, 256));
  const ikm = await hmac(await hmac(auth, shared), cat(enc('WebPush: info\0'), ua, asPub, [1]));
  const prk = await hmac(salt, ikm);
  const cek = (await hmac(prk, cat(enc('Content-Encoding: aes128gcm\0'), [1]))).slice(0, 16);
  const nonce = (await hmac(prk, cat(enc('Content-Encoding: nonce\0'), [1]))).slice(0, 12);
  const pt = new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: nonce }, await crypto.subtle.importKey('raw', cek, 'AES-GCM', false, ['decrypt']), ct));
  assert.equal(pt[pt.length - 1], 2, 'last record delimiter');
  return new TextDecoder().decode(pt.slice(0, -1));
}
// Fake push services: record what was sent, answer with a chosen status
function fakePush(status = 201) {
  const sent = [], real = globalThis.fetch;
  globalThis.fetch = async (url, o) => { sent.push({ url: String(url), headers: o.headers, body: new Uint8Array(o.body) }); return new Response(null, { status }) };
  return { sent, restore: () => { globalThis.fetch = real } };
}

/* ---------- household postbox ---------- */
test('ping', async () => {
  assert.deepEqual((await call(env(), 'GET', '/ping')).json, { ok: true, app: 'yak-sync' });
});

test('first write claims a household; the same token can update, another is refused', async () => {
  const e = env(), id = hex(16), tok = hex(32), auth = t => ({ Authorization: 'Bearer ' + t });
  assert.equal((await call(e, 'PUT', '/h/' + id, 'abc_DEF-1', auth(tok))).status, 200);
  assert.equal((await call(e, 'PUT', '/h/' + id, 'second', auth(tok))).status, 200);
  assert.equal((await call(e, 'PUT', '/h/' + id, 'hijack', auth(hex(32)))).status, 403);
  const g = await call(e, 'GET', '/h/' + id);
  assert.equal(g.json.d, 'second');
});

test('only a hash of the write token is stored', async () => {
  const e = env(), id = hex(16), tok = hex(32);
  await call(e, 'PUT', '/h/' + id, 'x', { Authorization: 'Bearer ' + tok });
  const raw = e.KV.m.get('h:' + id);
  assert.ok(!raw.includes(tok));
});

test('bad writes are refused', async () => {
  const e = env(), id = hex(16), auth = { Authorization: 'Bearer ' + hex(32) };
  assert.equal((await call(e, 'PUT', '/h/' + id, 'x')).status, 401, 'no token');
  assert.equal((await call(e, 'PUT', '/h/' + id, 'not base64url!', auth)).status, 400, 'not encrypted-looking');
  assert.equal((await call(e, 'PUT', '/h/' + id, 'a'.repeat(200001), auth)).status, 400, 'too big');
  assert.equal((await call(e, 'GET', '/h/nothex')).status, 404, 'bad id');
  assert.equal((await call(e, 'GET', '/h/' + hex(16))).status, 404, 'no household');
});

test('the live Worker does not serve anything else; the dev Worker serves the test app', async () => {
  assert.equal((await call(env(), 'GET', '/index.html')).status, 404);
  assert.equal((await call(env(true), 'GET', '/index.html')).json, 'app');
});

/* ---------- bill reminders ---------- */
test('reminder sign-up only accepts real push services', async () => {
  const e = env(), ok = await phone(), bad = await phone('evil.example.com');
  assert.equal((await call(e, 'POST', '/p', JSON.stringify({ sub: bad.sub, at: [] }))).status, 400);
  const r = await call(e, 'POST', '/p', JSON.stringify({ sub: ok.sub, at: [['2026-11-20', 'due'], ['nope', 'due'], ['2026-11-21', 'evil']] }));
  assert.equal(r.status, 200);
  assert.equal(r.json.n, 1, 'bad dates and kinds are dropped');
});

test('a reminder nudge is encrypted so only the phone can read it, and says only the kind', async () => {
  const ph = await phone(), body = await encryptPush(ph.sub.keys.p256dh, ph.sub.keys.auth, JSON.stringify({ k: ['due'], d: '2026-11-20' }));
  assert.deepEqual(JSON.parse(await decrypt(ph, body)), { k: ['due'], d: '2026-11-20' });
});

test('Test notifications: needs reminders on, sends a "test" nudge, then one a minute on live', async () => {
  const e = env(), ph = await phone(), push = fakePush();
  try {
    assert.equal((await call(e, 'POST', '/p/test', JSON.stringify({ sub: ph.sub, k: 'test' }))).status, 404, 'reminders off');
    await call(e, 'POST', '/p', JSON.stringify({ sub: ph.sub, at: [] }));
    const r = await call(e, 'POST', '/p/test', JSON.stringify({ sub: ph.sub, k: 'test' }));
    assert.equal(r.status, 200); assert.equal(r.json.ok, true);
    assert.deepEqual(JSON.parse(await decrypt(ph, push.sent[0].body)), { k: ['test'], test: true });
    assert.match(push.sent[0].headers.Authorization, /^vapid t=.+, k=[A-Za-z0-9_-]{87}$/);
    assert.equal((await call(e, 'POST', '/p/test', JSON.stringify({ sub: ph.sub, k: 'test' }))).status, 429, 'second test within a minute');
  } finally { push.restore() }
});

test('live only sends the plain test kinds; dev can send every kind', async () => {
  for (const [dev, want] of [[false, 'hello'], [true, 'chg']]) {
    const e = env(dev), ph = await phone(), push = fakePush();
    try {
      await call(e, 'POST', '/p', JSON.stringify({ sub: ph.sub, at: [] }));
      await call(e, 'POST', '/p/test', JSON.stringify({ sub: ph.sub, k: 'chg' }));
      assert.deepEqual(JSON.parse(await decrypt(ph, push.sent[0].body)).k, [want]);
    } finally { push.restore() }
  }
});

test('a phone the push service says is gone is removed', async () => {
  const e = env(), ph = await phone(), push = fakePush(410);
  try {
    await call(e, 'POST', '/p', JSON.stringify({ sub: ph.sub, at: [] }));
    await call(e, 'POST', '/p/test', JSON.stringify({ sub: ph.sub, k: 'test' }));
    assert.equal([...e.KV.m.keys()].filter(k => k.startsWith('p:')).length, 0);
  } finally { push.restore() }
});

test('housemates with reminders on are nudged when the manager changes the house bills', async () => {
  const e = env(), hh = hex(16), tok = hex(32), mate = await phone(), push = fakePush();
  try {
    await call(e, 'PUT', '/h/' + hh, 'v1', { Authorization: 'Bearer ' + tok });
    await call(e, 'POST', '/p', JSON.stringify({ sub: mate.sub, at: [], hh }));
    await call(e, 'PUT', '/h/' + hh, 'v1', { Authorization: 'Bearer ' + tok });
    assert.equal(push.sent.length, 0, 'no change, no nudge');
    await call(e, 'PUT', '/h/' + hh, 'v2', { Authorization: 'Bearer ' + tok });
    assert.equal(push.sent.length, 1);
    assert.deepEqual(JSON.parse(await decrypt(mate, push.sent[0].body)).k, ['chg']);
  } finally { push.restore() }
});

test('the evening run sends only at 7pm UK time, only to phones with something due', async () => {
  const e = env(), a = await phone(), b = await phone(), push = fakePush();
  const RealDate = Date;
  try {
    const today = '2026-11-19';
    await call(e, 'POST', '/p', JSON.stringify({ sub: a.sub, at: [[today, 'due'], [today, 'dd']] }));
    await call(e, 'POST', '/p', JSON.stringify({ sub: b.sub, at: [['2026-11-25', 'due']] }));
    // 7pm in winter (GMT)
    globalThis.Date = class extends RealDate { constructor(...x) { super(...(x.length ? x : [RealDate.parse('2026-11-19T19:00:00Z')])) } static now() { return RealDate.parse('2026-11-19T19:00:00Z') } };
    let r = await evening(e);
    assert.equal(r.sent, 1);
    assert.deepEqual(JSON.parse(await decrypt(a, push.sent[0].body)).k.sort(), ['dd', 'due']);
    globalThis.Date = class extends RealDate { constructor(...x) { super(...(x.length ? x : [RealDate.parse('2026-11-19T18:00:00Z')])) } static now() { return RealDate.parse('2026-11-19T18:00:00Z') } };
    r = await evening(e);
    assert.equal(r.skipped, true, '6pm UK in winter does nothing');
  } finally { globalThis.Date = RealDate; push.restore() }
});
