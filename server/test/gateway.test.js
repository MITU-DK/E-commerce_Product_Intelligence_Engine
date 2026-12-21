import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { app } from '../app.js';

async function listen(t, handler) {
  const server = createServer(handler).listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => server.close());
  return 'http://127.0.0.1:' + server.address().port;
}

test('gateway preserves revision conflicts and rejects malformed input locally', async t => {
  const calls = [];
  process.env.AI_SERVICE_URL = await listen(t, async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    calls.push([req.url, JSON.parse(body)]);
    res.writeHead(409, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ detail: 'Catalog changed.' }));
  });
  const url = await listen(t, app);
  const post = (path, body) => fetch(url + '/api/' + path, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body,
  });
  const revision = '0'.repeat(64);
  const response = await post('decisions', JSON.stringify({ revision }));
  assert.equal(response.status, 409);
  assert.deepEqual(await response.json(), { error: 'Catalog changed.' });
  for (const [path, body] of [['search', '{'], ['compare', '{}']]) {
    const invalid = await post(path, body);
    assert.equal(invalid.status, 400);
    assert.equal(typeof (await invalid.json()).error, 'string');
  }
  assert.deepEqual(calls, [['/decisions', { revision }]]);
});

test('non-JSON service failures return a safe JSON error', async t => {
  process.env.AI_SERVICE_URL = await listen(t, (_, res) => {
    res.writeHead(500);
    res.end('private service details');
  });
  const url = await listen(t, app);
  const response = await fetch(url + '/api/search/stats');
  assert.equal(response.status, 500);
  assert.doesNotMatch((await response.json()).error, /private/);
});

test('every response carries a request ID that reaches the search service', async t => {
  const seen = [];
  process.env.AI_SERVICE_URL = await listen(t, (req, res) => {
    seen.push(req.headers['x-request-id']);
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end('{}');
  });
  const url = await listen(t, app);
  const supplied = 'client-id-12345';
  const echoed = await fetch(url + '/api/search/stats', { headers: { 'X-Request-Id': supplied } });
  assert.equal(echoed.headers.get('x-request-id'), supplied);
  const generated = await fetch(url + '/api/search/stats', { headers: { 'X-Request-Id': 'bad id!' } });
  assert.match(generated.headers.get('x-request-id'), /^[0-9a-f-]{36}$/);
  assert.deepEqual(seen, [supplied, generated.headers.get('x-request-id')]);
});

test('readiness is the search service answer, not the gateway alone', async t => {
  process.env.AI_SERVICE_URL = await listen(t, (req, res) => {
    res.writeHead(503, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ detail: 'No catalog is published yet.' }));
  });
  const url = await listen(t, app);
  assert.equal((await fetch(url + '/health')).status, 200);
  const ready = await fetch(url + '/ready');
  assert.equal(ready.status, 503);
  assert.equal((await ready.json()).error, 'Search service could not complete the request.');
});

test('expensive endpoints are rate limited per client', async t => {
  process.env.AI_SERVICE_URL = await listen(t, (req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end('{"summary":{}}');
  });
  const url = await listen(t, app);
  const statuses = [];
  for (let i = 0; i < 32; i++) {
    const response = await fetch(url + '/api/compare', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ products: [{}, {}] }),
    });
    statuses.push(response.status);
  }
  // The limit is 30 a minute and earlier tests in this file already spent a request or two of it.
  assert.ok(statuses.slice(0, 25).every((s) => s === 200));
  assert.deepEqual(statuses.slice(-2), [429, 429]);
  assert.ok(statuses.filter((s) => s === 200).length >= 27);
});
