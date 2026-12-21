import { db } from './db.js';
import { validId, wrap } from './http.js';
import { forward } from '../aiClient.js';

export const save = wrap(async (req, res) => {
  const { product, save: wanted } = req.body ?? {};
  if (!validId(product) || typeof wanted !== 'boolean')
    return res.status(400).json({ error: 'Invalid product.' });
  await db.query(
    wanted
      ? 'INSERT INTO saved(shopper,product) VALUES($1,$2) ON CONFLICT DO NOTHING'
      : 'DELETE FROM saved WHERE shopper=$1 AND product=$2',
    [req.user.id, product],
  );
  res.json({ ok: true });
});

export const list = wrap(async (req, res) => {
  const ids = (
    await db.query('SELECT product FROM saved WHERE shopper=$1 ORDER BY created DESC LIMIT 100', [req.user.id])
  ).rows;
  return forward(res, 'products', { json: { ids: ids.map((r) => r.product) } });
});
