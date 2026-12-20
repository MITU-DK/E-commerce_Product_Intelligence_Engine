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
  const response = await post('embed-catalog', JSON.stringify({ revision }));
  assert.equal(response.status, 409);
  assert.deepEqual(await response.json(), { error: 'Catalog changed.' });
  for (const [path, body] of [['embed-catalog', '{}'], ['search', '{'], ['compare', '{}']]) {
    const invalid = await post(path, body);
    assert.equal(invalid.status, 400);
    assert.equal(typeof (await invalid.json()).error, 'string');
  }
  assert.deepEqual(calls, [['/embed', { revision }]]);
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
