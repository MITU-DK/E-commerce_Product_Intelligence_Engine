// Express 4 does not catch rejected promises, so every async handler goes through wrap.
export const wrap = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

const UUID = /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i;
export const validId = (value) => typeof value === 'string' && UUID.test(value);

export const experimentEnabled = () => process.env.SEARCH_EXPERIMENT === 'true';
