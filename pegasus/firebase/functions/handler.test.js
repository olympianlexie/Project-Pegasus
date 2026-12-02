'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const os = require('os');
const path = require('path');
const zlib = require('zlib');
const { makeHandler } = require('./handler');

const dataPath = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'pg-')), 'd.json');
fs.writeFileSync(dataPath, JSON.stringify({ naps: { id: ['ABC001 LP1 NP1'] } }));

const tokens = {
  good: { email: 'Someone@Example.COM', email_verified: true },
  other: { email: 'someone@gmail.com', email_verified: true },
  unverified: { email: 'someone@example.com', email_verified: false },
  lookalike: { email: 'someone@notexample.com', email_verified: true },
};
const handler = makeHandler({
  verifyIdToken: async (t) => {
    if (t === 'crash') throw new TypeError('admin.auth is not a function');
    if (t === 'old') throw Object.assign(new Error('expired'), { code: 'auth/id-token-expired' });
    if (!tokens[t]) throw Object.assign(new Error('bad token'), { code: 'auth/argument-error' });
    return tokens[t];
  },
  allowedDomain: 'example.com', dataPath,
});

function call(headers = {}, method = 'GET') {
  return new Promise((resolve) => {
    const res = { headers: {}, code: 0,
      set(k, v) { this.headers[k.toLowerCase()] = v; return this; },
      status(c) { this.code = c; return this; },
      json(o) { resolve({ code: this.code, headers: this.headers, body: o }); return this; },
      send(b) { resolve({ code: this.code, headers: this.headers, body: b }); return this; } };
    const h = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
    handler({ method, get: (k) => h[k.toLowerCase()] }, res);
  });
}

test('no token -> 401', async () => assert.strictEqual((await call()).code, 401));
test('invalid token -> 401', async () => assert.strictEqual((await call({ Authorization: 'Bearer nope' })).code, 401));
test('other domain -> 403', async () => assert.strictEqual((await call({ Authorization: 'Bearer other' })).code, 403));
test('look-alike domain -> 403', async () => assert.strictEqual((await call({ Authorization: 'Bearer lookalike' })).code, 403));
test('unverified email -> 403', async () => assert.strictEqual((await call({ Authorization: 'Bearer unverified' })).code, 403));
test('POST -> 405', async () => assert.strictEqual((await call({ Authorization: 'Bearer good' }, 'POST')).code, 405));
test('company account gets the data, never cached publicly', async () => {
  const r = await call({ Authorization: 'Bearer good' });
  assert.strictEqual(r.code, 200);
  assert.strictEqual(r.headers['cache-control'], 'private, no-store');
  assert.deepStrictEqual(JSON.parse(r.body), { naps: { id: ['ABC001 LP1 NP1'] } });
});
test('gzip when accepted', async () => {
  const r = await call({ Authorization: 'Bearer good', 'Accept-Encoding': 'gzip, br' });
  assert.strictEqual(r.headers['content-encoding'], 'gzip');
  assert.strictEqual(JSON.parse(zlib.gunzipSync(r.body)).naps.id[0], 'ABC001 LP1 NP1');
});
test('expired token -> 401 asking to sign in again', async () => {
  const r = await call({ Authorization: 'Bearer old' });
  assert.strictEqual(r.code, 401);
  assert.match(r.body.error, /expired/);
});
test('server fault -> 500, not reported as an expired sign-in', async () => {
  const r = await call({ Authorization: 'Bearer crash' });
  assert.strictEqual(r.code, 500);
  assert.doesNotMatch(r.body.error, /expired/);
});
