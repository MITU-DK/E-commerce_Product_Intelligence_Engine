import { context, propagation } from '@opentelemetry/api';
// The gateway owns transport errors. FastAPI owns catalog and search validation.
export async function forward(
  res,
  path,
  { json, form, method = 'POST', timeout = 90000, map = (data) => data } = {},
) {
  const base = (process.env.AI_SERVICE_URL || 'http://localhost:8000').replace(/\/+$/, '');
  const signal = AbortSignal.timeout(timeout);
  try {
    const headers = json ? { 'Content-Type': 'application/json' } : {};
    if (res.locals.requestId) headers['X-Request-Id'] = res.locals.requestId;
    propagation.inject(context.active(), headers);
    const response = await fetch(`${base}/${path}`, {
      method,
      signal,
      headers,
      body: form ?? JSON.stringify(json),
    });
    const data = await response.json().catch(() => null);
    signal.throwIfAborted();
    if (!response.ok) {
      const detail = data?.detail;
      const error =
        response.status >= 500
          ? 'Search service could not complete the request.'
          : typeof detail === 'string'
            ? detail
            : 'Check the request fields and try again.';
      return res.status(response.status).json({ error });
    }
    if (!data || typeof data !== 'object' || Array.isArray(data)) {
      return res.status(502).json({ error: 'Invalid response from the search service.' });
    }
    return res.json(await map(data));
  } catch {
    if (signal.aborted) return res.status(504).json({ error: 'Search service timed out.' });
    return res.status(503).json({ error: 'Search service unavailable.' });
  }
}
