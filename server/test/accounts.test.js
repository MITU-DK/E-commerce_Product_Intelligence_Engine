// Needs a disposable PostgreSQL database in TEST_ACCOUNTS_URL. Skipped when it is absent.
import test, { after } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { randomBytes } from 'node:crypto';

const url = process.env.TEST_ACCOUNTS_URL;
const options = { skip: url ? false : 'TEST_ACCOUNTS_URL is not set' };
const PASSWORD = 'correct horse battery';
let client = 0;
// The pool is a process-wide singleton, so close it once after every test has run.
after(async () => {
  if (url) await (await import('../accounts.js')).db?.end();
});

async function listen(t, handler) {
  const server = createServer(handler).listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => server.close());
  return 'http://127.0.0.1:' + server.address().port;
}

async function boot(t) {
  process.env.ACCOUNTS_URL = url;
  const forwarded = [];
  process.env.AI_SERVICE_URL = await listen(t, async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    forwarded.push([req.method, req.url, body ? JSON.parse(body) : null]);
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ ok: true, results: [] }));
  });
  const { app } = await import('../app.js');
  const { initialize, db } = await import('../accounts.js');
  await initialize();
  const base = await listen(t, app);
  // Each client gets its own address so the sign-in rate limit never couples tests.
  const session = () => {
    const ip = `10.1.${Math.floor(++client / 250)}.${client % 250}`;
    let cookie = '';
    const call = async (method, path, body, headers = {}) => {
      const response = await fetch(base + '/api/' + path, {
        method,
        headers: {
          'Content-Type': 'application/json', 'X-Facet': '1', 'X-Forwarded-For': ip,
          ...(cookie && { Cookie: cookie }), ...headers,
        },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const set = response.headers.get('set-cookie');
      if (set) cookie = set.split(';')[0];
      return response;
    };
    return { call, raw: () => cookie };
  };
  const register = async (name = 'user' + randomBytes(5).toString('hex')) => {
    const s = session();
    const response = await s.call('POST', 'account/register', { username: name, password: PASSWORD });
    assert.equal(response.status, 200);
    return { ...s, name };
  };
  return { base, db, forwarded, session, register };
}

test('registration validates input, sets a hardened cookie and rejects duplicates', options, async (t) => {
  const { session } = await boot(t);
  const a = session();
  for (const body of [
    { username: 'ab', password: PASSWORD }, { username: 'bad name!', password: PASSWORD },
    { username: 'validname', password: 'short' }, { username: 'validname', password: 'x'.repeat(129) },
    { username: 7, password: PASSWORD }, {},
  ]) assert.equal((await a.call('POST', 'account/register', body)).status, 400);
  const name = 'case' + randomBytes(4).toString('hex');
  const ok = await a.call('POST', 'account/register', { username: name, password: PASSWORD });
  assert.equal(ok.status, 200);
  const cookie = ok.headers.get('set-cookie');
  assert.match(cookie, /HttpOnly/i);
  assert.match(cookie, /SameSite=Strict/i);
  assert.doesNotMatch(cookie, /Secure/i);
  const duplicate = await session().call('POST', 'account/register', {
    username: name.toUpperCase(), password: PASSWORD,
  });
  assert.equal(duplicate.status, 409);
});

test('login rejects wrong passwords and unknown users with the same message', options, async (t) => {
  const { session, register } = await boot(t);
  const user = await register();
  const wrong = await session().call('POST', 'account/login', { username: user.name, password: PASSWORD + 'x' });
  const unknown = await session().call('POST', 'account/login', { username: 'nobody' + randomBytes(4).toString('hex'), password: PASSWORD });
  assert.equal(wrong.status, 401);
  assert.equal(unknown.status, 401);
  assert.deepEqual(await wrong.json(), await unknown.json());
  const good = session();
  assert.equal((await good.call('POST', 'account/login', { username: user.name.toUpperCase(), password: PASSWORD })).status, 200);
  const me = await (await good.call('GET', 'account')).json();
  assert.equal(me.user.username, user.name.toLowerCase());
  assert.equal(me.user.admin, false);
});

test('mutating requests need the application header and sessions end at logout', options, async (t) => {
  const { register, session } = await boot(t);
  const user = await register();
  const noHeader = await user.call('POST', 'account/save', { product: 'x', save: true }, { 'X-Facet': '' });
  assert.equal(noHeader.status, 403);
  assert.equal((await session().call('GET', 'account')).status, 200);
  assert.deepEqual((await (await session().call('GET', 'account')).json()).user, null);
  const stale = user.raw();
  assert.equal((await user.call('POST', 'account/logout')).status, 200);
  const after = session();
  const response = await after.call('GET', 'account', undefined, { Cookie: stale });
  assert.equal((await response.json()).user, null);
});

test('wishlist is per shopper, validates ids and forwards saved products', options, async (t) => {
  const { register, session, forwarded } = await boot(t);
  const one = await register();
  const two = await register();
  const product = '123e4567-e89b-42d3-a456-426614174000';
  assert.equal((await session().call('POST', 'account/save', { product, save: true })).status, 401);
  assert.equal((await one.call('POST', 'account/save', { product: 'not-a-uuid', save: true })).status, 400);
  assert.equal((await one.call('POST', 'account/save', { product, save: 'yes' })).status, 400);
  assert.equal((await one.call('POST', 'account/save', { product, save: true })).status, 200);
  assert.equal((await one.call('POST', 'account/save', { product, save: true })).status, 200);
  assert.deepEqual((await (await one.call('GET', 'account')).json()).saved, [product]);
  assert.deepEqual((await (await two.call('GET', 'account')).json()).saved, []);
  await one.call('GET', 'account/list');
  assert.deepEqual(forwarded.at(-1), ['POST', '/products', { ids: [product] }]);
  assert.equal((await one.call('POST', 'account/save', { product, save: false })).status, 200);
  assert.deepEqual((await (await one.call('GET', 'account')).json()).saved, []);
});

test('catalog administration is restricted to administrators', options, async (t) => {
  const { register, session, db, forwarded } = await boot(t);
  const user = await register();
  const guest = session();
  for (const [method, path, body] of [
    ['POST', 'embed-catalog', { revision: '0'.repeat(64) }], ['GET', 'jobs'], ['POST', 'jobs', {}],
  ]) {
    assert.equal((await guest.call(method, path, body)).status, 403);
    assert.equal((await user.call(method, path, body)).status, 403);
  }
  assert.equal(forwarded.length, 0);
  await db.query('UPDATE shoppers SET admin=true WHERE username=$1', [user.name.toLowerCase()]);
  const allowed = await user.call('GET', 'jobs');
  assert.equal(allowed.status, 200);
  assert.equal(forwarded.at(-1)[0], 'GET');
  assert.match(forwarded.at(-1)[1], /^\/jobs\??$/);
});

test('repeated sign-in attempts are rate limited', options, async (t) => {
  const { session } = await boot(t);
  const attacker = session();
  const statuses = [];
  for (let i = 0; i < 17; i++) {
    statuses.push((await attacker.call('POST', 'account/login', { username: 'ghost' + i, password: PASSWORD })).status);
  }
  assert.equal(statuses.filter((s) => s === 401).length, 15);
  assert.deepEqual(statuses.slice(15), [429, 429]);
});
