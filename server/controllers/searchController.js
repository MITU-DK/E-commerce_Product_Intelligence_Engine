import { exposure } from '../accounts.js';
import { forward } from '../aiClient.js';

function queryHandler(path) {
  return (req, res) => {
    const { query, top_k, rerank } = req.body ?? {};
    if (typeof query !== 'string' || !query.trim()) {
      return res.status(400).json({ error: 'Query is required.' });
    }
    const json = { query: query.trim() };
    if (path !== 'query/parse') json.top_k = top_k ?? 5;
    if (path === 'search') json.selection = req.body.selection;
    if (path === 'search/debug') {
      json.rerank = rerank;
      json.lambdamart = req.body.lambdamart;
    }
    if (path === 'search' && req.user && process.env.SEARCH_EXPERIMENT === 'true') {
      json.variant = req.user.bucket;
      return forward(res, path, { json, map: (data) => exposure(req.user, data) });
    }
    return forward(res, path, { json });
  };
}

export const searchProducts = queryHandler('search');
export const debugSearch = queryHandler('search/debug');
export const parseQuery = queryHandler('query/parse');

export function searchStats(_req, res) {
  res.set('Cache-Control', 'no-store');
  return forward(res, 'search/stats', { method: 'GET', timeout: 4000 });
}

export function recommendations(req, res) {
  return forward(res, 'recommendations', { json: req.body ?? {} });
}

export function overview(req, res) {
  res.set('Cache-Control', 'no-store');
  const params = new URLSearchParams({ category: req.query.category ?? '', offset: req.query.offset ?? 0 });
  return forward(res, 'catalog/overview?' + params, { method: 'GET' });
}
