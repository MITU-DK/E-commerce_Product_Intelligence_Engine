import { parseCookie } from 'cookie';
import { randomBytes, createHash } from 'node:crypto';
import { db } from './db.js';
import { wrap } from './http.js';

export const secret = () => randomBytes(32).toString('hex');
export const digest = (token) => createHash('sha256').update(token).digest('hex');

// Attach req.user when the cookie names a live session. Anonymous requests continue untouched.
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

export const requireUser = (req, res, next) =>
  req.user ? next() : res.status(401).json({ error: 'Sign in first.' });
