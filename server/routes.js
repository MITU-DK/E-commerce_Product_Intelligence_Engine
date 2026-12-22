// Gateway routes. Each handler validates cheaply, then forwards to the search service, which owns the rules.
import { Router } from 'express';
import { rateLimit } from 'express-rate-limit';
import multer from 'multer';
import { exposure } from './accounts.js';
import { forward } from './aiClient.js';

const MB = 1024 * 1024;
const catalogUpload = multer({ storage: multer.memoryStorage(), limits: { files: 1, fields: 0, fileSize: 50 * MB } });
const imageUpload = multer({ limits: { fileSize: 5 * MB, files: 1, fields: 0 } });

// Per client address and minute. Set a variable to 0 to disable (load tests do).
const perMinute = (name, fallback) => {
  const limit = Number(process.env[name] ?? fallback);
  return limit > 0
    ? rateLimit({ windowMs: 60000, limit, message: { error: 'Too many requests. Slow down and retry shortly.' } })
    : (_req, _res, next) => next();
};
const searchLimit = perMinute('RATE_LIMIT_SEARCH', 300);
const heavyLimit = perMinute('RATE_LIMIT_HEAVY', 30);

const get = (res, path, params = {}, options = {}) => {
  const query = new URLSearchParams(params).toString();
  return forward(res, query ? `${path}?${query}` : path, { method: 'GET', ...options });
};

function search(path) {
  return (req, res) => {
    const { query, top_k, rerank, lambdamart, selection } = req.body ?? {};
    if (typeof query !== 'string' || !query.trim()) return res.status(400).json({ error: 'Query is required.' });
    const json = { query: query.trim(), top_k: top_k ?? 5 };
    if (path === 'search') json.selection = selection;
    if (path === 'search/debug') Object.assign(json, { rerank, lambdamart });
    if (path === 'search' && req.user && process.env.SEARCH_EXPERIMENT === 'true') {
      json.variant = req.user.bucket;
      return forward(res, path, { json, map: (data) => exposure(req.user, data) });
    }
    return forward(res, path, { json });
  };
}

function upload(req, res) {
  if (!req.file) return res.status(400).json({ error: 'Select a catalog file.' });
  const form = new FormData();
  form.append('file', new Blob([req.file.buffer], { type: req.file.mimetype }), req.file.originalname);
  return forward(res, 'ingest', { form, map: (data) => ({ ...data, total: data.count, message: 'Catalog staged.' }) });
}

function compare(req, res) {
  const products = req.body?.products;
  if (!Array.isArray(products) || products.length < 2 || products.length > 3)
    return res.status(400).json({ error: 'Select two or three products.' });
  return forward(res, 'compare', { json: { products } });
}

function agent(req, res) {
  const { messages, shown } = req.body ?? {};
  if (!Array.isArray(messages) || !messages.length || messages.length > 20)
    return res.status(400).json({ error: 'Send between 1 and 20 messages.' });
  return forward(res, 'agent', { json: { messages, shown: shown ?? [] }, timeout: 60000 });
}

function visual(req, res) {
  if (!req.file) return res.status(400).json({ error: 'Select an image.' });
  const form = new FormData();
  form.append('file', new Blob([req.file.buffer]), 'upload');
  return forward(res, 'visual', { form });
}

export const routes = Router();
routes.get('/catalog/overview', (req, res) => {
  res.set('Cache-Control', 'no-store');
  return get(res, 'catalog/overview', { category: req.query.category ?? '', offset: req.query.offset ?? 0 });
});
routes.get('/suggest', (req, res) => get(res, 'suggest', { q: req.query.q ?? '' }));
routes.get('/reviews', (req, res) => get(res, 'reviews', { product: req.query.product, version: req.query.version }));
routes.get('/search/stats', (_req, res) => {
  res.set('Cache-Control', 'no-store');
  return get(res, 'search/stats', {}, { timeout: 4000 });
});
routes.post('/search', searchLimit, search('search'));
routes.post('/search/debug', heavyLimit, search('search/debug'));
routes.post('/recommendations', searchLimit, (req, res) => forward(res, 'recommendations', { json: req.body ?? {} }));
routes.post('/decisions', searchLimit, (req, res) => forward(res, 'decisions', { json: req.body ?? {} }));
routes.post('/compare', heavyLimit, compare);
routes.post('/agent', heavyLimit, agent);
routes.post('/visual', heavyLimit, imageUpload.single('file'), visual);

// Administrator routes (app.js applies the role check).
routes.post('/upload-catalog', catalogUpload.single('file'), upload);
routes.post('/jobs', (req, res) => forward(res.status(202), 'jobs', { json: req.body }));
routes.get('/jobs', (req, res) => get(res, 'jobs', req.query.job_id ? { job_id: req.query.job_id } : {}));
