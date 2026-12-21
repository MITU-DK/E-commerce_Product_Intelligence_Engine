import { Router } from 'express';
import { randomUUID, randomInt, scrypt, timingSafeEqual } from 'node:crypto';
import { promisify } from 'node:util';
import { rateLimit } from 'express-rate-limit';
import { db } from './db.js';
import { experimentEnabled, wrap } from './http.js';
import { digest, secret } from './session.js';

const derive = promisify(scrypt);
const SCRYPT = { N: 32768, r: 8, p: 3, maxmem: 67108864 };
const USERNAME = /^[-a-z0-9_]{3,32}$/i;
const SESSION_MS = 604800000;

const credentialsLimit = rateLimit({
  windowMs: 600000,
  limit: 15,
  message: { error: 'Too many attempts. Try again in ten minutes.' },
});

function validCredentials({ username, password } = {}) {
  return (
    typeof username === 'string' &&
    USERNAME.test(username) &&
    typeof password === 'string' &&
    password.length >= 12 &&
    password.length <= 128
  );
}

// Register or log in. Both derive a key even for unknown users so response time does not reveal accounts.
const authenticate = wrap(async (req, res) => {
  if (!validCredentials(req.body))
    return res.status(400).json({
      error:
        'Choose a 3–32 character username (letters, digits, - or _) and a 12–128 character password.',
    });
  const { username, password } = req.body;
  const name = username.toLowerCase();
  const register = req.path === '/register';
  let user = (await db.query('SELECT * FROM shoppers WHERE username=$1', [name])).rows[0];
  const salt = user?.salt ?? secret();
  const key = await derive(password, salt, 64, SCRYPT);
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
    maxAge: SESSION_MS,
  });
  res.json({ ok: true });
});

export const signIn = [credentialsLimit, authenticate];

export const profile = wrap(async (req, res) => {
  if (!req.user) return res.json({ user: null, saved: [], experiment: experimentEnabled() });
  const saved = (
    await db.query('SELECT product FROM saved WHERE shopper=$1 ORDER BY created DESC', [req.user.id])
  ).rows;
  res.json({
    user: { experiment: experimentEnabled(), username: req.user.username, admin: req.user.admin },
    saved: saved.map((r) => r.product),
  });
});

export const logout = wrap(async (req, res) => {
  await db.query('DELETE FROM sessions WHERE digest=$1', [req.sid]);
  res.clearCookie('facet').json({ ok: true });
});
