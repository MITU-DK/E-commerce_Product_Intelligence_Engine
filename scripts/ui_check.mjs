// Drive the running demo in headless Chrome over the DevTools Protocol, with no dependencies beyond Node 22+.
// Usage: node scripts/ui_check.mjs [http://127.0.0.1:8080]   (CHROME=/path/to/chrome to override the binary)
// Fails on any wrong result, uncaught exception, console error or Content-Security-Policy violation.
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import assert from 'node:assert/strict';

const base = (process.argv[2] || 'http://127.0.0.1:8080').replace(/\/+$/, '');
const port = 9300 + Math.floor(Math.random() * 500);
const profile = mkdtempSync(join(tmpdir(), 'facet-ui-'));
const chrome = spawn(
  process.env.CHROME || 'google-chrome',
  ['--headless=new', '--no-sandbox', '--disable-gpu', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, 'about:blank'],
  { stdio: 'ignore' },
);
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const problems = [];

async function connect() {
  for (let i = 0; i < 80; i++) {
    try {
      const page = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === 'page');
      if (page) return new WebSocket(page.webSocketDebuggerUrl);
    } catch { /* Chrome is still starting */ }
    await sleep(250);
  }
  throw new Error('Chrome did not start. Set CHROME to a Chrome or Chromium binary.');
}

const ws = await connect();
await new Promise((resolve) => (ws.onopen = resolve));
let counter = 0;
const waiting = new Map();
ws.onmessage = ({ data }) => {
  const message = JSON.parse(data);
  if (message.id) waiting.get(message.id)?.(message);
  if (message.method === 'Runtime.exceptionThrown') problems.push('exception: ' + message.params.exceptionDetails.text);
  if (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error')
    problems.push('console.error: ' + message.params.args.map((a) => a.value ?? a.description).join(' '));
  if (message.method === 'Log.entryAdded' && message.params.entry.level === 'error')
    problems.push('log: ' + message.params.entry.text.slice(0, 160));
};
const send = (method, params = {}) =>
  new Promise((resolve) => {
    const id = ++counter;
    waiting.set(id, resolve);
    ws.send(JSON.stringify({ id, method, params }));
  });
const run = async (expression) => (await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })).result.result.value;
const until = async (check, label) => {
  for (let i = 0; i < 80; i++) {
    const value = await check();
    if (value) return value;
    await sleep(250);
  }
  throw new Error('Timed out waiting for ' + label);
};
const clickText = (text, selector = 'button') =>
  run(`(() => { const e = [...document.querySelectorAll(${JSON.stringify(selector)})].find((x) => x.innerText.includes(${JSON.stringify(text)}) && !x.disabled); if (e) e.click(); return !!e; })()`);
const go = async (path) => { await send('Page.navigate', { url: base + path }); await sleep(400); };
const counts = () => run(`[...document.querySelectorAll('.counts div')].map((d) => d.innerText.replace('\\n', ' ')).join(' | ')`);
const steps = [];
const step = async (name, body) => { await body(); steps.push(name); console.log('ok  ' + name); };

try {
  await send('Runtime.enable');
  await send('Log.enable');
  await send('Page.enable');

  await step('catalog lists offers', async () => {
    await go('/');
    const n = await until(() => run(`document.querySelectorAll('article.listing').length`), 'catalog cards');
    assert.ok(n >= 1);
  });

  await step('search returns budget-filtered laptops', async () => {
    await run(`document.querySelector('input[aria-label="Search products"]').focus()`);
    await send('Input.insertText', { text: 'laptop under 50000' });
    await clickText('Search', 'button[type="submit"]');
    const titles = await until(
      () => run(`(() => { const a = [...document.querySelectorAll('article.listing')]; return a.length && a.some((x) => x.innerText.includes('₹')) ? a.map((x) => x.innerText) : null; })()`),
      'search results',
    );
    for (const text of titles) {
      const price = Number((text.match(/₹\s*([\d,]+)/) || [])[1]?.replace(/,/g, ''));
      assert.ok(price > 0 && price < 50000, 'result above budget: ' + text.slice(0, 60));
    }
  });

  await step('two products compare side by side', async () => {
    for (let i = 0; i < 2; i++) await until(() => clickText('Compare', 'button.pick'), 'compare button');
    // Selections live in memory, so move through the app's own navigation instead of reloading.
    assert.ok(await clickText('Compare', 'nav a'));
    const columns = await until(() => run(`document.querySelectorAll('table thead th').length`), 'comparison table');
    assert.ok(columns >= 3, 'expected a label column and two products');
  });

  await step('decision lab applies, undoes, saves and resets', async () => {
    await go('/decide');
    await until(async () => (await counts()).includes('Offers'), 'decision counts');
    const initial = await counts();
    assert.match(initial, /0 Exact fits/);
    assert.ok(await until(() => clickText('Price ≤ ₹56,990'), 'relaxation'));
    await until(async () => (await counts()).includes('1 Exact fits'), 'relaxed answer');
    assert.ok(await clickText('Undo'));
    await until(async () => (await counts()) === initial, 'undo');
    assert.ok(await clickText('Save as A'));
    await until(() => run(`!!document.querySelector('.scenarios')`), 'scenario comparison');
    assert.ok(await clickText('Reset'));
    await until(() => run(`[...document.querySelectorAll('button')].find((b) => b.innerText.trim() === 'Undo').disabled`), 'reset');
  });

  await step('analytics and debugger pages load', async () => {
    await go('/analytics');
    await until(() => run(`document.body.innerText.includes('Searches')`), 'analytics');
    await go('/debug');
    await until(() => run(`document.body.innerText.toLowerCase().includes('debugger')`), 'debugger');
  });
} catch (error) {
  problems.push(String(error.message || error));
} finally {
  chrome.kill();
  rmSync(profile, { recursive: true, force: true });
}
if (problems.length) {
  console.error('\nUI check failed:\n - ' + [...new Set(problems)].join('\n - '));
  process.exit(1);
}
console.log(`\nUI check passed: ${steps.length} flows, no console errors or CSP violations.`);
process.exit(0);
