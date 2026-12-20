import { Router } from 'express';
import { parseCookie } from 'cookie';
import pg from 'pg';
import { randomBytes, randomUUID, randomInt, scrypt, timingSafeEqual, createHash } from 'node:crypto';
import { promisify } from 'node:util';
import { rateLimit } from 'express-rate-limit';
import { forward } from './aiClient.js';

export const db = process.env.ACCOUNTS_URL
  ? new pg.Pool({
      connectionString: process.env.ACCOUNTS_URL,
      connectionTimeoutMillis: 3000,
      statement_timeout: 5000,
    })
  : null;
db?.on('error', () => console.warn('Idle database connection lost'));
export async function initialize() {
  if (!db) return;
  await db?.query(`
    CREATE TABLE IF NOT EXISTS shoppers (
      id uuid PRIMARY KEY, username text UNIQUE NOT NULL, salt text NOT NULL, password_hash bytea NOT NULL,
      admin boolean NOT NULL DEFAULT false, bucket text NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
      digest text PRIMARY KEY, shopper uuid REFERENCES shoppers ON DELETE CASCADE, expires timestamptz NOT NULL
    );
    CREATE TABLE IF NOT EXISTS saved (
      shopper uuid REFERENCES shoppers ON DELETE CASCADE, product uuid NOT NULL, created timestamptz DEFAULT now(),
      PRIMARY KEY(shopper,product)
    );
    CREATE TABLE IF NOT EXISTS impressions (
      id uuid PRIMARY KEY, shopper uuid REFERENCES shoppers ON DELETE CASCADE, bucket text NOT NULL,
      products uuid[] NOT NULL, clicked uuid, created timestamptz DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS impression_time ON impressions(created);
    CREATE INDEX IF NOT EXISTS impression_user ON impressions(shopper,created);
    DELETE FROM impressions WHERE created < now()-interval '30 days';
  `);
}
const derive = promisify(scrypt);
const secret = () => randomBytes(32).toString('hex');
const digest = (token) => createHash('sha256').update(token).digest('hex');
const wrap = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);
export const session = wrap(async (req, res, next) => {
  const token = parseCookie(req.headers.cookie || '').facet;
  if (db && token) {
    req.sid = digest(token);
    req.user = (
      await db.query(
        `SELECT id,username,admin,bucket FROM sessions JOIN shoppers ON id=shopper
      WHERE digest=$1 AND expires>now()`,
        [req.sid],
      )
    ).rows[0];
  }
  next();
});
export function admin(req, res, next) {
  if (!req.user?.admin)
    return res.status(403).json({ error: 'A catalog administrator account is required.' });
  next();
}
export const accounts = Router();
const credentialsLimit = rateLimit({
  windowMs: 600000,
  limit: 15,
  message: { error: 'Too many attempts. Try again in ten minutes.' },
});
accounts.use((req, res, next) => {
  res.set('Cache-Control', 'no-store');
  if (!db) return res.status(503).json({ error: 'Accounts are disabled. Start the Compose stack.' });
  next();
});
accounts.post(
  ['/login', '/register'],
  credentialsLimit,
  wrap(async (req, res) => {
    const { username, password } = req.body ?? {};
    if (
      typeof username !== 'string' ||
      !/^[-a-z0-9_]{3,32}$/i.test(username) ||
      typeof password !== 'string' ||
      password.length < 12 ||
      password.length > 128
    )
      return res
        .status(400)
        .json({
          error:
            'Choose a 3–32 character username (letters, digits, - or _) and a 12–128 character password.',
        });
    const name = username.toLowerCase();
    const register = req.path === '/register';
    let user = (await db.query('SELECT * FROM shoppers WHERE username=$1', [name])).rows[0];
    const salt = user?.salt ?? secret();
    const key = await derive(password, salt, 64, { N: 32768, r: 8, p: 3, maxmem: 67108864 });
    if (register) {
      user = (
        await db.query(
          `INSERT INTO shoppers(id,username,salt,password_hash,bucket)
      VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING RETURNING id`,
          [randomUUID(), name, salt, key, randomInt(2) ? 'adaptive' : 'hybrid'],
        )
      ).rows[0];
      if (!user) return res.status(409).json({ error: 'Username unavailable.' });
    } else if (!user || !timingSafeEqual(key, user.password_hash)) {
      return res.status(401).json({ error: 'Invalid username or password.' });
    }
    const token = secret();
    await db.query('DELETE FROM sessions WHERE digest=$1 OR expires<=now()', [req.sid]);
    await db.query("INSERT INTO sessions VALUES($1,$2,now()+interval '7 days')", [digest(token), user.id]);
    res.cookie('facet', token, {
      httpOnly: true,
      sameSite: 'strict',
      secure: process.env.COOKIE_SECURE === 'true',
      maxAge: 604800000,
    });
    res.json({ ok: true });
  }),
);
accounts.get(
  '/',
  wrap(async (req, res) => {
    if (!req.user)
      return res.json({ user: null, saved: [], experiment: process.env.SEARCH_EXPERIMENT === 'true' });
    const ids = (
      await db.query('SELECT product FROM saved WHERE shopper=$1 ORDER BY created DESC', [req.user.id])
    ).rows;
    res.json({
      user: {
        experiment: process.env.SEARCH_EXPERIMENT === 'true',
        username: req.user.username,
        admin: req.user.admin,
      },
      saved: ids.map((r) => r.product),
    });
  }),
);
accounts.use((req, res, next) => (req.user ? next() : res.status(401).json({ error: 'Sign in first.' })));
accounts.post(
  '/logout',
  wrap(async (req, res) => {
    await db.query('DELETE FROM sessions WHERE digest=$1', [req.sid]);
    res.clearCookie('facet').json({ ok: true });
  }),
);
accounts.post(
  '/save',
  wrap(async (req, res) => {
    const { product, save } = req.body ?? {};
    if (!validId(product) || typeof save !== 'boolean')
      return res.status(400).json({ error: 'Invalid product.' });
    await db.query(
      save
        ? 'INSERT INTO saved(shopper,product) VALUES($1,$2) ON CONFLICT DO NOTHING'
        : 'DELETE FROM saved WHERE shopper=$1 AND product=$2',
      [req.user.id, product],
    );
    res.json({ ok: true });
  }),
);
function validId(value) {
  return typeof value === 'string' && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(value);
}
accounts.get(
  '/list',
  wrap(async (req, res) => {
    const ids = (
      await db.query('SELECT product FROM saved WHERE shopper=$1 ORDER BY created DESC LIMIT 100', [
        req.user.id,
      ])
    ).rows;
    return forward(res, 'products', { json: { ids: ids.map((r) => r.product) } });
  }),
);
export async function exposure(user, data) {
  if (!user || process.env.SEARCH_EXPERIMENT !== 'true') return data;
  const impression = randomUUID();
  await db.query('INSERT INTO impressions(id,shopper,bucket,products) VALUES($1,$2,$3,$4)', [
    impression,
    user.id,
    user.bucket,
    data.results.map((p) => p.product_id),
  ]);
  return { ...data, impression };
}
accounts.post(
  '/open',
  wrap(async (req, res) => {
    const { impression, product } = req.body ?? {};
    if (!validId(impression) || !validId(product))
      return res.status(400).json({ error: 'Invalid selection.' });
    await db.query(
      `UPDATE impressions SET clicked=$1 WHERE shopper=$2 AND id=$3 AND clicked IS NULL
    AND $1=ANY(products) AND created>now()-interval '1 hour'`,
      [product, req.user.id, impression],
    );
    res.json({ ok: true });
  }),
);
accounts.get(
  '/experiment',
  admin,
  wrap(async (req, res) => {
    const report =
      await db.query(`SELECT bucket,count(*)::int searches,count(DISTINCT shopper)::int participants,
    count(clicked)::int clicks FROM impressions WHERE created>now()-interval '30 days' GROUP BY bucket`);
    res.json({ enabled: process.env.SEARCH_EXPERIMENT === 'true', rows: report.rows });
  }),
);
