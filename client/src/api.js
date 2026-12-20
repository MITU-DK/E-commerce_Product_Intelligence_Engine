const base = (import.meta.env.VITE_API_URL ?? 'http://localhost:5000').replace(/\/+$/, '');

export async function request(path, { json, form, signal } = {}) {
  const response = await fetch(`${base}/api/${path}`, {
    method: json || form ? 'POST' : 'GET',
    headers: { 'X-Facet': '1', ...(json ? { 'Content-Type': 'application/json' } : {}) },
    body: form ?? JSON.stringify(json),
    signal,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const message =
      typeof data?.error === 'string' ? data.error : 'Could not complete the request. Please retry.';
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return data;
}
