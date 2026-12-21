import { randomUUID } from 'node:crypto';
import { db } from './db.js';
import { experimentEnabled, validId, wrap } from './http.js';

// Record which products a signed-in shopper saw, so the first opened result can be attributed later.
export async function exposure(user, data) {
  if (!user || !experimentEnabled()) return data;
  const impression = randomUUID();
  await db.query('INSERT INTO impressions(id,shopper,bucket,products) VALUES($1,$2,$3,$4)', [
    impression,
    user.id,
    user.bucket,
    data.results.map((p) => p.product_id),
  ]);
  return { ...data, impression };
}

export const open = wrap(async (req, res) => {
  const { impression, product } = req.body ?? {};
  if (!validId(impression) || !validId(product))
    return res.status(400).json({ error: 'Invalid selection.' });
  await db.query(
    `UPDATE impressions SET clicked=$1 WHERE shopper=$2 AND id=$3 AND clicked IS NULL
    AND $1=ANY(products) AND created>now()-interval '1 hour'`,
    [product, req.user.id, impression],
  );
  res.json({ ok: true });
});

export const report = wrap(async (req, res) => {
  const rows = await db.query(`SELECT bucket,count(*)::int searches,count(DISTINCT shopper)::int participants,
    count(clicked)::int clicks FROM impressions WHERE created>now()-interval '30 days' GROUP BY bucket`);
  res.json({ enabled: experimentEnabled(), rows: rows.rows });
});
